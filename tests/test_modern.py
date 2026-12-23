import unittest

import build


class ModernTests(unittest.TestCase):
    def setUp(self):
        self.start = 0x4D4738
        self.draw = self.start + 0xEC
        self.audio = 0x3C1DCC
        self.engine = bytearray(self.draw + 32)
        for pos, header in [(self.start, "4f4bf0b57b441b68"),
                            (self.draw, "0623a96804200a1c5a430023111c194a"),
                            (self.audio, "f0b56b4ba5b0c469")]:
            self.engine[pos:pos+len(header)//2] = bytes.fromhex(header)

    def test_no_other_engine_changes(self):
        result = build.modern_engine(self.engine)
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
        for pos in (self.start, self.draw, self.audio):
            changed = self.engine.copy()
            changed[pos] ^= 1
            with self.assertRaises(ValueError):
                build.modern_engine(changed)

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
