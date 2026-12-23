import hashlib
import io
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

import build
from installer import build_installer as installer


class InstallerTest(unittest.TestCase):
    def test_label_keeps_offsets(self):
        original = b"before\x14\x14RollerCoaster Tycoon\0after"
        result = build.label_resources(original)
        self.assertEqual(len(original), len(result))
        self.assertIn(b"\x0c\x0cRCT4 Offline\0", result)
        self.assertTrue(result.endswith(b"after"))
        for invalid in (b"", original * 2, result):
            with self.assertRaises(ValueError):
                build.label_resources(invalid)

    def test_unknown_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            build.remove_billing(bytes(64))
        with self.assertRaises(ValueError):
            build.prefer_null_audio(bytes(64))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "stock.apk"
            path.write_bytes(b"unsupported")
            with self.assertRaisesRegex(ValueError, "Unsupported offline base"):
                installer.make_delta(path, path, io.BytesIO())

    def test_equal_length_record_encodes_byte_differences(self):
        buf = io.BytesIO()
        installer.record(buf, "test", b"\xff\x01\x08", b"\x02\x00\x08")
        self.assertEqual(buf.getvalue(),
                         struct.pack(">H4sI32sIiii", 4, b"test", 3,
                                     hashlib.sha256(b"\x02\x00\x08").digest(), 1, 3, 0, 0)
                         + b"\x03\xff\x00")

    def test_unexpected_files_cannot_be_published(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "installer.apk"
            with zipfile.ZipFile(path, "w") as z:
                for entry in ("classes.dex", "AndroidManifest.xml", "assets/changes.bin",
                              "assets/NOTICE.txt", "assets/extra.apk"):
                    z.writestr(entry, b"synthetic")
            with self.assertRaisesRegex(ValueError, "Unexpected installer contents"):
                installer.check_public_apk(path)
        for key in ("assets/extra.obb", "res/audio.ogg", "lib/armeabi/other.so"):
            with self.assertRaisesRegex(ValueError, "Unexpected change"):
                installer.verify_change(key, b"a", b"b")

    def test_exact_audio_and_economy_settings(self):
        installer.verify_change(installer.AUDIO, b"", installer.SILENT)
        installer.verify_change(installer.VARIANT, b"unlimited", b"standard")
        with self.assertRaises(ValueError):
            installer.verify_change(installer.VARIANT, b"unlimited", b"wrong")
