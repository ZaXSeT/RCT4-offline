"""Test startup recovery with disposable files, without any game assets."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = """
package com.atari.mobile.rct4m;
import java.io.File;
public class RecoverTest {
    public static void main(String[] args) throws Exception {
        System.out.println(TextureCache.recover(new File(args[0])));
    }
}
"""


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK required")
class TextureCacheTest(unittest.TestCase):
    def test_restore_only_partial_and_missing_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "Bundle/Tycoon/Textures/buildings"
            hostel = folder / "hostel"
            hostel.mkdir(parents=True)
            (hostel / "spritesheet1.png").write_bytes(b"prefix")
            (hostel / "spritesheet.png").write_bytes(b"new")
            (root / "park.json").write_bytes(b"save")
            with ZipFile(folder / "hostel.zip", "w") as archive:
                archive.writestr("hostel/spritesheet1.png", b"prefix-complete")
                archive.writestr("hostel/spritesheet.png", b"old and different")
                archive.writestr("hostel/../../../../park.json", b"unrelated")
                archive.writestr("hostel/code.dex", b"unexpected")
                archive.writestr("gift_shop/gift.json", b"wrong pack")
            with ZipFile(folder / "road_1.zip", "w") as archive:
                archive.writestr("road_1/road_1_0.json", b"{}")
            (folder / "gift_shop.zip").write_bytes(b"interrupted")
            harness = root / "RecoverTest.java"
            harness.write_text(HARNESS)
            subprocess.run(["javac", "--release", "8", "-d", tmp,
                            ROOT / "src/TextureCache.java", harness], check=True)
            command = ["java", "-cp", tmp, "com.atari.mobile.rct4m.RecoverTest", tmp]
            # File.renameTo cannot overwrite an existing target on Windows.
            # Android uses POSIX semantics. Both must preserve data on failure.
            windows = os.name == "nt"
            self.assertEqual(subprocess.check_output(command).strip(), b"1" if windows else b"2")
            self.assertEqual(subprocess.check_output(command).strip(), b"0")
            self.assertEqual((hostel / "spritesheet1.png").read_bytes(),
                             b"prefix" if windows else b"prefix-complete")
            self.assertEqual((hostel / "spritesheet.png").read_bytes(), b"new")
            self.assertEqual((folder / "road_1/road_1_0.json").read_bytes(), b"{}")
            self.assertFalse((folder / "gift_shop/gift.json").exists())
            self.assertFalse((hostel / "code.dex").exists())
            self.assertEqual((root / "park.json").read_bytes(), b"save")
            self.assertFalse(list(folder.rglob("*.tmp")))
