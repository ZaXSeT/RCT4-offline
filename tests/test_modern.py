import unittest
from unittest.mock import patch

import build


class ModernTests(unittest.TestCase):
    def test_launch_reporting_disabled_without_changing_other_calls(self):
        prefix = "    invoke-static {}, Lcom/growmobile/GrowMobileSDK;->"
        activity = "\n".join(prefix + name for name in (
            "enableLogging(Z)V", "initialize(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;)V",
            "reportOpen()V"))
        other = "    invoke-static {}, Ltest;->reportOpen()V"
        result = build.remove_launch_reporting(activity + "\n" + other)
        self.assertEqual(result, "    nop\n" * 3 + other)
        for bad in (activity.split("\n", 1)[1], activity + "\n" + activity,
                    activity + "\n" + prefix + "newCall()V"):
            with self.assertRaises(ValueError):
                build.remove_launch_reporting(bad)

    def setUp(self):
        self.start = 0x4D4738
        self.draw = self.start + 0xEC
        self.audio = 0x3C1DCC
        self.engine = bytearray(self.draw + 32)
        for pos, header in [(self.start, "4f4bf0b57b441b68"),
                            (self.draw, "0623a96804200a1c5a430023111c194a"),
                            (self.audio, "f0b56b4ba5b0c469")]:
            self.engine[pos:pos+len(header)//2] = bytes.fromhex(header)

    @patch("build.guard_booth_entrance", new=lambda data: data)
    @patch("build.refresh_first_tile", side_effect=lambda data: data)
    def test_no_other_engine_changes(self, refresh):
        result = build.modern_engine(self.engine)
        refresh.assert_called_once()
        self.assertEqual(len(result), len(self.engine))
        self.assertEqual(result[self.audio:self.audio+2], bytes.fromhex("7047"))
        guard = result[self.draw:self.draw+16]
        self.assertEqual(guard, bytes.fromhex("a968002906d00623594304200023194a"))
        # The empty branch lands after the four-byte draw call.
        self.assertEqual(self.draw + 4 + 4 + 2 * guard[4], self.draw + 20)
        result[self.audio:self.audio+2] = self.engine[self.audio:self.audio+2]
        result[self.draw:self.draw+16] = self.engine[self.draw:self.draw+16]
        self.assertEqual(result, self.engine)

    def test_unknown_engine_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "placement"):
            build.modern_engine(self.engine)
        for pos in (self.start, self.draw, self.audio):
            changed = self.engine.copy()
            changed[pos] ^= 1
            with self.assertRaises(ValueError):
                build.modern_engine(changed)

    def test_empty_entrance_returns_before_modulo(self):
        start = 0x4C156C
        self.engine[start+0x14:start+0x18] = bytes.fromhex("081e18d0")
        slot = start + 0x2A
        self.engine[slot:slot+16] = bytes.fromhex("aa235b00e4586968091b89107ff343f9")
        result = build.guard_booth_entrance(self.engine)
        self.assertEqual(result[slot:slot+8], bytes.fromhex("2c686968091b8910"))
        self.assertEqual(result[slot+9], 0xd0)
        displacement = int.from_bytes(result[slot+8:slot+9], "little", signed=True)
        self.assertEqual(slot + 8 + 4 + 2 * displacement, start + 0x14)
        self.assertEqual(result[slot+12:], self.engine[slot+12:])
        with self.assertRaises(ValueError):
            build.guard_booth_entrance(result)

    def test_pond_hook_targets_new_game_only(self):
        new = ("    invoke-static {v0}, Lcom/atari/mobile/rct4m/Modules;->startingState"
               "(Ljava/lang/String;)Ljava/lang/String;\n\n    move-result-object v3\n")
        recovery = new.replace("v0", "p1").replace("v3", "p1")
        result = build.patch_new_park(new + recovery)
        self.assertEqual(result.count("StarterPond;->apply"), 1)
        self.assertTrue(result.endswith(recovery))
        for other in (new + new, recovery):
            with self.assertRaises(ValueError):
                build.patch_new_park(other)
