import importlib.util
from pathlib import Path
import re
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "windows/game"


def build_module():
    spec = importlib.util.spec_from_file_location("windows_build", ROOT / "windows/build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WindowsGame(unittest.TestCase):
    def test_no_third_party_crates(self):
        self.assertNotIn("dependencies]", (GAME / "Cargo.toml").read_text("utf-8"))
        self.assertEqual((GAME / "Cargo.lock").read_text("utf-8").count("[[package]]"), 1)

    def test_only_source_files(self):
        # Engine code, dex classes, textures and packed programs must never enter this folder.
        found = {p.suffix for p in GAME.rglob("*") if p.is_file()}
        self.assertLessEqual(found, {".rs", ".toml", ".lock", ".bin"})
        self.assertEqual([p.name for p in GAME.rglob("*.bin")], ["deflate.bin"])
        self.assertLess((GAME / "tests/deflate.bin").stat().st_size, 1000)

    def test_game_talks_only_to_itself(self):
        source = "\n".join(p.read_text("utf-8") for p in (GAME / "src").glob("*.rs"))
        for name in ("TcpStream", "TcpListener", "UdpSocket", "ws2_32", "WinHttp", "InternetOpen"):
            self.assertNotIn(name, source)
        self.assertIn("ip == [127, 0, 0, 1] && port == 8192", (GAME / "src/net.rs").read_text("utf-8"))

    def test_shared_names_match_android(self):
        server = (ROOT / "src/OfflineServer.java").read_text("utf-8")
        self.assertIn("PORT = 8192", server)
        track = re.search(r'TRACK = "([^"]+)"', (ROOT / "src/ParkMusic.java").read_text("utf-8")).group(1)
        self.assertIn(track, (GAME / "src/music.rs").read_text("utf-8"))

    def test_build_without_rust(self):
        module = build_module()
        with patch.object(module.shutil, "which", return_value=None), self.assertRaises(FileNotFoundError):
            module.cargo("build")


if __name__ == "__main__":
    unittest.main()
