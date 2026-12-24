"""Test the staging sequence with disposable files and a simulated ADB only."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import restore_armbat as restore


class ArmbatRestoreTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = root / "snapshot.json"
        self.source.write_bytes(b"synthetic snapshot")
        self.folder = root / "restore-test"
        self.folder.mkdir()
        for name in ("rct4m_park_1.json", "rct4m_state_1.txt", "unrelated.txt"):
            (self.folder / name).write_bytes(name.encode())
        self.prepare = self.enterContext(patch("backup.prepare_restore", return_value=self.folder))
        self.adb = self.enterContext(patch("subprocess.check_output", side_effect=self.respond))
        self.temporary = "/sdcard/armbat/android/data/.restore-test"
        self.profile = "/sdcard/armbat/android/data/com.atari.mobile.rct4m"
        self.events = []
        self.qemu = "1"
        self.package = "package:/data/app/dev.armbat/base.apk"
        self.processes = "NAME\nsystem_server"
        self.blocked = False
        self.broken_link = False
        self.redirect = None
        self.bad_hash = None
        self.race = None

    def respond(self, args, **kwargs):
        self.assertEqual(args[:3], ["mock-adb", "-s", "emulator-5580"])
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        if args[3] == "push":
            source, target = args[4:]
            self.assertEqual(Path(source).parent, self.folder)
            self.assertEqual(target, self.temporary + "/files/" + Path(source).name)
            self.events.append(("push", Path(source).name))
            return ""
        self.assertEqual(args[3], "shell")
        cmd = args[4]
        if cmd == "getprop ro.kernel.qemu":
            return self.qemu
        if cmd == "pm path dev.armbat":
            return self.package
        if cmd == "ps -A -o NAME":
            if self.race == "busy" and self.events:
                return "dev.armbat:guest"
            return self.processes
        if "echo ready" in cmd:
            self.assertIn("test ! -e " + self.profile, cmd)
            self.assertIn("test ! -L " + self.profile, cmd)
            self.assertIn("test -s /sdcard/armbat/RCT4-Offline.apk", cmd)
            if self.blocked or self.broken_link or (self.race == "claimed" and self.events):
                return "blocked"
            return "ready"
        if cmd.startswith("mkdir -p "):
            directory = cmd.split(" && realpath ")[-1]
            if directory == self.redirect:
                return "/storage/emulated/0/unrelated"
            return directory.replace("/sdcard", "/storage/emulated/0")
        if cmd == f"mkdir {self.temporary} && mkdir {self.temporary}/files":
            self.events.append(("mkdir", self.temporary))
            return ""
        if cmd == "sha256sum /sdcard/armbat/RCT4-Offline.apk":
            return "a" * 64 + "  RCT4-Offline.apk"
        if cmd.startswith("sha256sum "):
            target = cmd.removeprefix("sha256sum ")
            name = target.rsplit("/", 1)[-1]
            self.assertEqual(target, self.temporary + "/files/" + name)
            self.events.append(("verify", name))
            payload = b"damaged" if self.bad_hash == name else (self.folder / name).read_bytes()
            return hashlib.sha256(payload).hexdigest() + "  " + target
        if cmd.startswith("mv "):
            self.assertIn(f"mv -nT {self.temporary} {self.profile} &&", cmd)
            self.assertIn("test ! -e " + self.temporary, cmd)
            self.assertIn("test -d " + self.profile + "/files", cmd)
            if self.race == "no-op":
                raise subprocess.CalledProcessError(1, args)
            self.events.append(("publish", self.profile))
            return ""
        self.fail(f"Unexpected command {cmd}")

    def stage(self):
        return restore.stage("mock-adb", "emulator-5580", self.source)

    def test_publish_only_after_both_verified(self):
        self.assertEqual(self.stage(), self.folder)
        self.prepare.assert_called_once_with(b"synthetic snapshot")
        self.assertEqual(self.events, [
            ("mkdir", self.temporary),
            ("push", "rct4m_park_1.json"), ("verify", "rct4m_park_1.json"),
            ("push", "rct4m_state_1.txt"), ("verify", "rct4m_state_1.txt"),
            ("publish", self.profile),
        ])

    def test_stage_preview_data_only_with_same_apk(self):
        transfer = (b"home", [{"challengeId": 1, "rating": 2}], "active", "a" * 64)
        restore.stage("mock-adb", "emulator-5580", self.source, mission=transfer)
        self.assertEqual((self.folder / "rct4m_resume.txt").read_bytes(), b"active")
        self.assertIn(("verify", "rct4m_challenges.json"), self.events)
        self.assertEqual(self.events[-2:], [("verify", "rct4m_resume.txt"), ("publish", self.profile)])

    def test_stop_before_upload_when_preview_build_differs(self):
        transfer = (b"home", [], "", "b" * 64)
        with self.assertRaisesRegex(RuntimeError, "same preview"):
            restore.stage("mock-adb", "emulator-5580", self.source, mission=transfer)
        self.assertEqual(self.events, [])

    def test_wrong_device_or_missing_runtime(self):
        for serial in ("physical-device", "emulator-5580-extra", "localhost:5580"):
            with self.assertRaises(ValueError):
                restore.stage("mock-adb", serial, self.source)
        self.adb.assert_not_called()
        for key, value in (("qemu", "0"), ("qemu", ""), ("package", "")):
            with patch.object(self, key, value), self.assertRaises(RuntimeError):
                self.stage()
        self.assertEqual(self.events, [])

    def test_existing_profile_or_busy_runtime(self):
        with patch.object(self, "blocked", True), self.assertRaises(RuntimeError):
            self.stage()
        for process in ("dev.armbat", "dev.armbat:guest", "dev.park.localtest",
                        "com.atari.mobile.rct4m", ""):
            with self.subTest(process=process), patch.object(self, "processes", process), \
                 self.assertRaises(RuntimeError):
                self.stage()
        self.assertEqual(self.events, [])

    def test_dangling_profile_symlink_is_not_an_empty_profile(self):
        self.broken_link = True
        with self.assertRaises(RuntimeError):
            self.stage()
        self.assertEqual(self.events, [])

    def test_invalid_backup_stops_before_adb(self):
        self.prepare.side_effect = ValueError("Invalid snapshot")
        with self.assertRaises(ValueError):
            self.stage()
        self.adb.assert_not_called()

    def test_redirected_ancestor_blocks_staging(self):
        for self.redirect in ("/sdcard/armbat", "/sdcard/armbat/android", "/sdcard/armbat/android/data"):
            with self.subTest(path=self.redirect), self.assertRaises(RuntimeError):
                self.stage()
        self.assertEqual(self.events, [])

    def test_hash_mismatch_stops_immediately(self):
        for self.bad_hash in ("rct4m_park_1.json", "rct4m_state_1.txt"):
            self.events.clear()
            with self.subTest(name=self.bad_hash), self.assertRaisesRegex(RuntimeError, "verification"):
                self.stage()
            self.assertEqual(self.events[-1], ("verify", self.bad_hash))
            self.assertNotIn(("publish", self.profile), self.events)

    def test_recheck_before_publish_and_detect_no_op_move(self):
        for self.race in ("busy", "claimed", "no-op"):
            self.events.clear()
            error = subprocess.CalledProcessError if self.race == "no-op" else RuntimeError
            with self.subTest(race=self.race), self.assertRaises(error):
                self.stage()
            self.assertEqual(self.events[-1], ("verify", "rct4m_state_1.txt"))
            self.assertNotIn(("publish", self.profile), self.events)
