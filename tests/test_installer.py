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
    def test_offer_removal_is_mandatory_and_scoped(self):
        name = installer.store.OFFERS
        self.assertIn(name, installer.CORE)
        data = b'[{"id":"example"}]'
        installer.verify_change(name, data, b"[]")
        installer.verify_change(name, b"[]", b"[]")
        with self.assertRaises(ValueError):
            installer.verify_change(name, data, data)
        with self.assertRaises(ValueError):
            installer.verify_change(name, b"{}", b"[]")
        self.assertEqual(installer.store.patch_asset("other.json", data), data)

    def test_label_keeps_offsets(self):
        original = b"before\x14\x14RollerCoaster Tycoon\0after"
        result = build.label_resources(original)
        self.assertEqual(len(original), len(result))
        self.assertIn(b"\x0c\x0cRCT4 Offline\0", result)
        self.assertTrue(result.endswith(b"after"))
        for invalid in (b"", original * 2, result):
            with self.assertRaises(ValueError):
                build.label_resources(invalid)

    def test_both_zip_overloads_close_after_extraction(self):
        sample = """.method public unzip(Ljava/lang/String;Ljava/io/File;%s)V
    .locals 7
    :try_start_0
    new-instance v3, Ljava/util/zip/ZipFile;
    invoke-direct {v3, p1}, Ljava/util/zip/ZipFile;-><init>(Ljava/lang/String;)V
    :exit
    return-void
.end method
"""
        readers = sample % "" + sample % "Z"
        patched = build.close_extracted_archives(readers)
        self.assertEqual(patched.count("->closeArchive("), 2)
        for method in patched.split(".end method")[:2]:
            self.assertLess(method.index("const/4 v7"), method.index(":try_start_0"))
            self.assertLess(method.index("-><init>"), method.index("move-object v7, v3"))
            self.assertLess(method.index(":exit"), method.index("->closeArchive"))
            self.assertLess(method.index("->closeArchive"), method.index("return-void"))
        for invalid in (sample % "Z", patched, readers.replace("v3", "v7"),
                        readers.replace(":exit", ":exit\n    return-void")):
            with self.assertRaises(ValueError):
                build.close_extracted_archives(invalid)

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
        installer.verify_change(installer.AUDIO, b"", b"# park-music-v1\n")
        with self.assertRaises(ValueError):
            installer.verify_change(installer.AUDIO, b"", b"[general]\ndrivers = null\n")
        installer.verify_change(installer.VARIANT, b"unlimited", b"standard")
        with self.assertRaises(ValueError):
            installer.verify_change(installer.VARIANT, b"unlimited", b"wrong")
