import struct
import unittest
from unittest.mock import patch

import build


class ModernTests(unittest.TestCase):
    def test_field_cache_is_zero_filled_and_limited_to_text_lookup(self):
        # Synthetic ELF header. No game code is required in the test fixture.
        header = 52 + 3 * 32
        start = 0x3B22D0
        struct.pack_into("<8I", self.engine, header, 1, 0x96F1E0, 0x9701E0, 0x9701E0,
                         0x4F9F8, 0x6329C, 6, 0x1000)
        with self.assertRaisesRegex(ValueError, "text renderer"):
            build.cache_text_fields(self.engine)
        with patch("build.hashlib.sha256") as digest:
            digest.return_value.hexdigest.return_value = (
                "c80ea9648a5995f366559a6bf9a0f91f85a911f865e7dbc00e0ea965c2784aa3")
            out = build.cache_text_fields(self.engine)
            digest.assert_called_once_with(bytes(288))
            with self.assertRaises(ValueError):
                build.cache_text_fields(out)
        self.assertEqual(len(out), len(self.engine))
        self.assertEqual(out[:header+20], self.engine[:header+20])
        self.assertEqual(struct.unpack_from("<I", out, header+20)[0], 0x6329C + 16)
        self.assertEqual(out[header+24:start+0x2E], self.engine[header+24:start+0x2E])
        self.assertEqual(out[start+0x8C:], self.engine[start+0x8C:])
        ids, names = struct.unpack_from("<II", out, start+0x84)
        self.assertEqual(start+0x34+ids, 0x9701E0 + 0x6329C)
        self.assertEqual(start+0x42+names, 0x8E486F)
        self.assertEqual(list(out[start+0x70:start+0x80:4]), [0, 10, 19, 31])
        self.assertEqual(list(out[start+0x71:start+0x80:4]), [8, 8, 8, 40])
        self.assertEqual(0x6E + 4 + 2 * out[start+0x6E], 0x8C)

    def test_only_expected_alpha_buffer_is_pooled(self):
        sample = ("->ALPHA_8:\n    mul-int v0, p1, p2\n"
                  "    invoke-static {v0}, Ljava/nio/ByteBuffer;->allocateDirect(I)Ljava/nio/ByteBuffer;\n"
                  "    invoke-virtual {v0, v1}, Landroid/graphics/Bitmap;->copyPixelsToBuffer(Ljava/nio/Buffer;)V")
        result = build.patch_label_buffers(sample)
        self.assertIn("Lcom/atari/mobile/rct4m/LabelBuffers;->acquire(I)", result)
        self.assertLess(result.index("copyPixelsToBuffer"), result.index("->rewind()"))
        for invalid in (result, sample * 2, sample.replace("ALPHA_8", "ARGB_8888")):
            with self.assertRaises(ValueError):
                build.patch_label_buffers(invalid)

    def test_scenario_hook_is_limited_to_challenge_config(self):
        call = ('    const-string v0, "Bundle/Tycoon/challenges_config.json"\n\n'
                '    invoke-static {v0}, Lcom/atari/mobile/rct4m/Modules;->asset(Ljava/lang/String;)Ljava/lang/String;\n\n'
                '    move-result-object v0')
        maps = call.replace("challenges_config", "challenge_maps_config")
        result = build.patch_scenario_config(call + "\n" + maps)
        self.assertEqual(result.count("Lcom/atari/mobile/rct4m/ParkScenarios;->fresh"), 1)
        self.assertTrue(result.endswith(maps))
        for invalid in (result, call * 2, maps):
            with self.assertRaises(ValueError):
                build.patch_scenario_config(invalid)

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

    @patch("build.cache_text_fields", new=lambda data: data)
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
