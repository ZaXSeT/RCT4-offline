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
        File root = new File(args[0]);
        if (args.length == 1) {
            System.out.println(TextureCache.recover(root));
            return;
        }
        int prepared = TextureCache.prepare(root, (textures, filename) -> {
            if (!textures.getName().equals("Textures")) throw new AssertionError();
            if (filename.equals("ice_cream_stand_high.zip")) throw new java.io.IOException();
            if (filename.equals("road_1_high.zip")) throw new AssertionError("Existing ZIP requested");
            return java.nio.file.Files.readAllBytes(new File(root, filename).toPath());
        });
        System.out.println(prepared + "/" + TextureCache.available(root));
    }
}
"""


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK required")
class TextureCacheTest(unittest.TestCase):
    def test_preview_numbered_atlases_require_matching_metadata_and_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "Bundle/Tycoon/Textures/buildings"
            (folder / "buildings_0_v16").mkdir(parents=True)
            # Exercise the same pack selection as a preview with synthetic names.
            source = (ROOT / "src/TextureCache.java").read_text(encoding="utf-8")
            source = source.replace("String[] PACKS = STARTERS;",
                                    'String[] PACKS = {"ride", "missing", "empty", "hostel"};')
            cache = root / "TextureCache.java"
            cache.write_text(source, encoding="utf-8")
            for key in ("ride", "missing", "empty", "hostel"):
                with ZipFile(root / (key + "_high.zip"), "w") as archive:
                    archive.writestr(key + "/" + key + ".json", b"descriptor")
                    for index in (2, 3):
                        stem = key + "/spritesheet" + str(index)
                        archive.writestr(stem + ".json", f"atlas-{index}".encode())
                        if key == "missing" and index == 3:
                            continue
                        archive.writestr(stem + ".png", b"" if key == "empty" else b"image")
            harness = root / "RecoverTest.java"
            harness.write_text(HARNESS)
            subprocess.run(["javac", "--release", "8", "-d", tmp, cache, harness], check=True)
            command = ["java", "-cp", tmp, "com.atari.mobile.rct4m.RecoverTest", tmp, "prepare"]
            self.assertEqual(subprocess.check_output(command).strip(), b"7/0")
            self.assertEqual(subprocess.check_output(command).strip(), b"0/0")
            self.assertEqual([p.name for p in folder.glob("*.zip")], ["ride.zip"])
            self.assertEqual((folder / "ride/spritesheet3.png").read_bytes(), b"image")
            self.assertFalse((folder / "ride/spritesheet.png").exists())
            self.assertEqual((folder / "ride/spritesheet.json").read_bytes(), b"atlas-2")
            self.assertEqual((folder / "ride/spritesheet1.json").read_bytes(), b"atlas-3")
            (folder / "ride/spritesheet.json").write_bytes(b"custom")
            self.assertEqual(subprocess.check_output(command).strip(), b"0/0")
            self.assertEqual((folder / "ride/spritesheet.json").read_bytes(), b"custom")

    def test_broken_image_does_not_publish_an_atlas_before_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "Bundle/Tycoon/Textures/buildings"
            folder.mkdir(parents=True)
            pack = folder / "hostel.zip"
            with ZipFile(pack, "w") as archive:
                archive.writestr("hostel/spritesheet.json", b"atlas")
                archive.writestr("hostel/hostel.json", b"definition")
                archive.writestr("hostel/spritesheet.png", b"primary")
                archive.writestr("hostel/spritesheet1.png", b"secondary")
            valid = pack.read_bytes()
            # Leave lengths intact and make only the secondary image fail CRC.
            pack.write_bytes(valid.replace(b"secondary", b"bad-image"))
            with ZipFile(folder / "gift_shop.zip", "w") as archive:
                archive.writestr("gift_shop/spritesheet.png", b"other")
                archive.writestr("gift_shop/spritesheet.json", b"independent")
            harness = root / "RecoverTest.java"
            harness.write_text(HARNESS)
            subprocess.run(["javac", "--release", "8", "-d", tmp,
                            ROOT / "src/TextureCache.java", harness], check=True)
            command = ["java", "-cp", tmp, "com.atari.mobile.rct4m.RecoverTest", tmp]
            self.assertEqual(subprocess.check_output(command).strip(), b"3")
            self.assertEqual((folder / "gift_shop/spritesheet.json").read_bytes(), b"independent")
            self.assertEqual((folder / "hostel/spritesheet.png").read_bytes(), b"primary")
            self.assertFalse((folder / "hostel/spritesheet1.png").exists())
            self.assertFalse((folder / "hostel/spritesheet.json").exists())
            self.assertFalse((folder / "hostel/hostel.json").exists())
            self.assertFalse(list(folder.rglob("*.tmp")))
            pack.write_bytes(valid)
            self.assertEqual(subprocess.check_output(command).strip(), b"3")
            self.assertEqual(subprocess.check_output(command).strip(), b"0")
            self.assertEqual((folder / "hostel/spritesheet1.png").read_bytes(), b"secondary")
            self.assertEqual((folder / "hostel/spritesheet.json").read_bytes(), b"atlas")
            self.assertEqual((folder / "hostel/hostel.json").read_bytes(), b"definition")

    def test_create_missing_packs_after_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "Bundle/Tycoon/Textures/buildings"
            folder.mkdir(parents=True)
            (folder / "road_1.zip").write_bytes(b"existing")
            with ZipFile(root / "hostel_high.zip", "w") as archive:
                for name in ("hostel.json", "spritesheet.json", "spritesheet.png"):
                    archive.writestr("hostel/" + name, b"synthetic")
            with ZipFile(root / "gift_shop_high.zip", "w") as archive:
                archive.writestr("hostel/spritesheet.png", b"wrong directory")
            harness = root / "RecoverTest.java"
            harness.write_text(HARNESS)
            subprocess.run(["javac", "--release", "8", "-d", tmp,
                            ROOT / "src/TextureCache.java", harness], check=True)
            command = ["java", "-cp", tmp, "com.atari.mobile.rct4m.RecoverTest", tmp, "prepare"]
            self.assertEqual(subprocess.check_output(command).strip(), b"0/0")
            (folder / "buildings_0_v16").mkdir()
            self.assertEqual(subprocess.check_output(command).strip(), b"3/1")
            self.assertEqual(subprocess.check_output(command).strip(), b"0/1")
            self.assertEqual((folder / "hostel/spritesheet.png").read_bytes(), b"synthetic")
            self.assertEqual((folder / "road_1.zip").read_bytes(), b"existing")
            self.assertFalse((folder / "gift_shop.zip").exists())
            self.assertFalse((folder / "ice_cream_stand.zip").exists())
            self.assertFalse(list(folder.rglob("*.tmp")))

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
