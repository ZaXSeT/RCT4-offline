"""Exercise the Android patch reader on a JVM with synthetic archives."""
import gzip
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zipfile


PATCHER = Path(__file__).resolve().parents[1] / "installer/src/Patcher.java"
HARNESS = """
import dev.zaxset.rct4offline.installer.Patcher;
import java.io.*;

public final class RunPatch {
    public static void main(String[] args) throws IOException {
        try (InputStream in = new FileInputStream(args[1])) {
            Patcher.apply(new File(args[0]), in, new File(args[2]));
        }
    }
}
"""


def record(name, result, controls=None):
    encoded = name.encode("ascii")
    if controls is None:
        controls = [(b"", result, 0)]
    return (struct.pack(">H", len(encoded)) + encoded
            + struct.pack(">i32si", len(result), hashlib.sha256(result).digest(), len(controls))
            + b"".join(struct.pack(">iii", len(diff), len(literal), seek) + diff + literal
                       for diff, literal, seek in controls))


def delta(*records):
    return b"RCTP1001" + struct.pack(">i", len(records)) + b"".join(records)


@unittest.skipUnless(shutil.which("java") and shutil.which("javac"), "JDK required")
class PatcherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        harness = cls.folder / "RunPatch.java"
        harness.write_text(HARNESS, encoding="ascii")
        subprocess.run(["javac", "--release", "8", "-d", cls.folder, PATCHER, harness],
                       check=True)

    def setUp(self):
        self.base = self.folder / "base.apk"
        self.patch = self.folder / "delta.gz"
        self.output = self.folder / "unsigned.apk"
        self.output.unlink(missing_ok=True)
        with zipfile.ZipFile(self.base, "w") as archive:
            archive.writestr("META-INF/OLD.SF", b"old signature")
            archive.writestr("classes.dex", b"\xff\x00\x10\x80", zipfile.ZIP_DEFLATED)
            archive.writestr("resources.arsc", b"old resource")
            archive.writestr("assets/plain.txt", b"keep me", zipfile.ZIP_DEFLATED)
            for name in ("a", "ab", "abc", "abcd", "caf\u00e9"):
                archive.writestr("assets/" + name, b"unchanged")

    def run_patch(self, payload, success=True):
        self.patch.write_bytes(gzip.compress(payload))
        result = subprocess.run(["java", "-Xmx24m", "-cp", self.folder, "RunPatch",
                                 self.base, self.patch, self.output], capture_output=True, text=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("IOException", result.stderr)
            self.assertFalse(self.output.exists())

    def test_diff_wrap_seek_alignment_and_unchanged_entries(self):
        controls = [(b"\x01\xff", b"!", -3), (b"\x42\x04\x07\x02\x80\xaa", b"", -4),
                    (b"\x03", b"END", 0)]
        expected = b"\x00\xff!\x42\x03\x07\x12\x00\xaa\x03END"
        self.run_patch(delta(record("classes.dex", expected, controls),
                             record("resources.arsc", b"updated"),
                             record("assets/park-audio.conf", b"quiet")))
        with zipfile.ZipFile(self.output) as archive, self.output.open("rb") as raw:
            self.assertIsNone(archive.testzip())
            self.assertNotIn("META-INF/OLD.SF", archive.namelist())
            self.assertEqual(archive.read("classes.dex"), expected)
            self.assertEqual(archive.read("resources.arsc"), b"updated")
            self.assertEqual(archive.read("assets/park-audio.conf"), b"quiet")
            self.assertEqual(archive.read("assets/plain.txt"), b"keep me")
            self.assertEqual(archive.read("assets/caf\u00e9"), b"unchanged")
            for entry in archive.infolist():
                if entry.filename in ("classes.dex", "assets/plain.txt"):
                    self.assertEqual(entry.compress_type, zipfile.ZIP_DEFLATED)
                else:
                    self.assertEqual(entry.compress_type, zipfile.ZIP_STORED)
                    raw.seek(entry.header_offset + 26)
                    name_size, extra_size = struct.unpack("<HH", raw.read(4))
                    self.assertEqual((raw.tell() + name_size + extra_size) % 4, 0, entry.filename)

    def test_stream_unchanged_data_larger_than_heap(self):
        with zipfile.ZipFile(self.base, "a", compression=zipfile.ZIP_DEFLATED) as archive:
            with archive.open("assets/large", "w") as large:
                for _ in range(448):
                    large.write(bytes(65536))
        self.run_patch(delta())
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.getinfo("assets/large").file_size, 28 * 1024 * 1024)
            self.assertIsNone(archive.testzip())

    def test_bad_patches_leave_no_output(self):
        valid = record("classes.dex", b"updated")
        too_large = valid.replace(struct.pack(">i", 7), struct.pack(">i", 21 * 1024 * 1024), 1)
        cases = {
            "bad magic": b"INVALID!" + delta()[8:],
            "duplicate": delta(valid, valid),
            "unrecognized new file": delta(record("assets/unexpected", b"?")),
            "signature": delta(record("META-INF/OLD.SF", b"?")),
            "wrong digest": delta(valid[:-1] + b"!"),
            "extra data": delta(valid) + b"!",
            "oversized output": delta(too_large),
            "overrun": delta(record("classes.dex", b"X", [(b"ab", b"", 0)])),
            "short output": delta(record("classes.dex", b"X", [])),
        }
        for name, payload in cases.items():
            with self.subTest(name):
                self.run_patch(payload, success=False)
