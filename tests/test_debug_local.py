from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import debug_local


class LocalChecks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.apk = self.root / "example.apk"

    def package(self, omit=None):
        with ZipFile(self.apk, "w") as archive:
            for entry in debug_local.REQUIRED:
                if entry != omit:
                    data = b"Lcom/atari/mobile/rct4m/ParkHttp;" if entry == "classes3.dex" else b"data"
                    archive.writestr(entry, data)

    def test_apk_contents(self):
        self.assertEqual(debug_local._apk(self.apk)[0], "fail")
        self.apk.write_bytes(b"invalid")
        self.assertEqual(debug_local._apk(self.apk)[0], "fail")
        self.package(omit="assets/obb/main.168.obb")
        self.assertIn("main.168.obb", debug_local._apk(self.apk)[2])
        self.package()
        self.assertEqual(debug_local._apk(self.apk)[0], "pass")
        self.apk.write_bytes(self.apk.read_bytes().replace(b"data", b"oops", 1))
        self.assertIn("CRC", debug_local._apk(self.apk)[2])

    @patch("debug_local.subprocess.run")
    def test_suites_are_independent(self, command):
        ok = subprocess.CompletedProcess([], 0)
        command.side_effect = [FileNotFoundError(), ok, ok, ok, subprocess.CompletedProcess([], 1), ok]
        rows = debug_local.run()
        self.assertEqual([row[0] for row in rows], ["warn", "skip", "pass", "pass", "fail", "pass", "skip", "skip"])
        self.assertEqual(rows[1][1], "Offline economy")
        self.assertEqual(rows[2][1], "Label buffers")
        self.assertIn("discover", command.call_args_list[3].args[0])
        self.assertIn("--check", command.call_args_list[-1].args[0])

    @patch("debug_local.subprocess.run")
    def test_offline_jar(self, command):
        command.return_value = subprocess.CompletedProcess([], 0)
        jar = self.root / "json.jar"
        self.assertEqual(debug_local.run(json_jar=jar)[1][0], "pass")
        self.assertIn(str(jar), command.call_args_list[2].args[0])
        self.assertIn("-ea", command.call_args_list[3].args[0])

    @patch("debug_local.subprocess.run")
    def test_signer_is_optional(self, command):
        command.return_value = subprocess.CompletedProcess([], 0)
        self.package()
        self.assertEqual(debug_local.run(self.apk)[-1][0], "skip")
        signer = self.root / "lib/apksigner.jar"
        signer.parent.mkdir()
        signer.touch()
        self.assertEqual(debug_local.run(self.apk, self.root)[-1][0], "pass")
        self.assertEqual(command.call_args.args[0], ["java", "-jar", signer.resolve(),
                                                     "verify", self.apk.resolve()])
