import re
import struct
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build


class ModernTests(unittest.TestCase):
    def test_mission_experiment_is_isolated_from_standard_server(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            normal = build.server_sources(root, False)
            preview = build.server_sources(root, True)
            self.assertTrue(all(p.parent == build.ROOT / "src" for p in normal))
            self.assertFalse(any("MissionPreview" in p.read_text(encoding="utf-8") for p in normal))
            self.assertEqual(set(p.name for p in preview) - set(p.name for p in normal), {
                "MissionPreview.java", "MissionBridge.java", "MissionTransfer.java", "MissionTemplates.java"})
            self.assertTrue(all(p.is_file() for p in preview))
            self.assertIn("MissionPreview.", (root / "StarterPond.java").read_text(encoding="utf-8"))
            self.assertIn("MissionBridge.", (root / "OfflineServer.java").read_text(encoding="utf-8"))
            scenarios = (root / "ParkScenarios.java").read_text(encoding="utf-8")
            self.assertIn("MissionPreview.shopCatalog(catalog)", scenarios)
            self.assertIn("boolean trim = standardCatalog(stock);", scenarios)
            self.assertLess(scenarios.index("if (trim) catalog = stock;"),
                            scenarios.index("changed |= objectives("))
            cache = (root / "TextureCache.java").read_text(encoding="utf-8")
            self.assertIn("String[] PACKS = MissionPreview.texturePacks(STARTERS);", cache)
            self.assertEqual(cache.count("for (String dir : PACKS)"), 2)
            self.assertIn("for (String dir : STARTERS)", cache)

    def test_offline_map_only_skips_ship_prompt(self):
        addr = 0x46C224
        data = bytearray(0x8EF700)
        data[addr:addr+10] = bytes.fromhex("10b5041cfff7c5fc0028")
        data[0x8EF6E6:0x8EF6FC] = b"AUCTIONS_SOCKET_ERROR\0"
        expected = data.copy()
        expected[addr:addr+2] = bytes.fromhex("7047")
        self.assertEqual(build.offline_world(data), expected)
        for pos in (addr + 8, 0x8EF6E6):
            data[pos] ^= 1
            with self.assertRaisesRegex(ValueError, "ship auction"):
                build.offline_world(data)
            data[pos] ^= 1

    def test_promotion_guard_only_changes_the_three_entry_points(self):
        data = bytearray(0x4663BA)
        entries = [(0x465BA8, "10b5041c6af7"), (0x465CF0, "f8b5041c69f7"),
                   (0x4663B0, "f0b55b4e5b4b")]
        for address, signature in entries:
            data[address:address+6] = bytes.fromhex(signature)
        expected = data.copy()
        for address, _ in entries:
            expected[address:address+4] = bytes.fromhex("00207047")
        self.assertEqual(build.suppress_timed_promotions(data), expected)
        for address, _ in entries:
            data[address+5] ^= 1
            with self.assertRaisesRegex(ValueError, "timed promotion"):
                build.suppress_timed_promotions(data)
            data[address+5] ^= 1
        for invalid in (expected, data[:-6]):
            with self.assertRaises(ValueError):
                build.suppress_timed_promotions(invalid)

    def test_shop_filter_keys_and_tabs(self):
        data = bytearray(0x9B6300)
        data[0x8EC4A1:0x8EC4A8] = b"filter\0"
        for addr, signature in [(0x59DAAC, "769c3400"), (0x59F958, "5a7d3400"),
                                (0x59F7A4, "df453500"), (0x59DDD4, "1649281c7944321c"),
                                (0x59E018, "244904ae301c7944")]:
            data[addr:addr+len(signature)//2] = bytes.fromhex(signature)
        struct.pack_into("<3I", data, 0x9B6278, 0x8F4EBA, 0x8E787F, 0x8E4E8D)
        result = build.shop_filters(data)
        self.assertEqual(len(result), len(data))
        for slot, pc in [(0x59DAAC, 0x59D9A6), (0x59F958, 0x59F8C2), (0x59F7A4, 0x59F58C)]:
            target = pc + struct.unpack_from("<I", result, slot)[0]
            self.assertEqual(result[target:target+7], b"filter\0")
        for branch, end in [(0x59DDD4, 0x59DDEE), (0x59E018, 0x59E050)]:
            self.assertEqual(branch + 4 + 2 * result[branch], end)
        self.assertEqual(result[0x9B6278:0x9B627C], data[0x9B6280:0x9B6284])
        with self.assertRaises(ValueError):
            build.shop_filters(result)
        data[0x59E018] ^= 1
        with self.assertRaisesRegex(ValueError, "tabs"):
            build.shop_filters(data)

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
        prefix = ('    const-string v3, "v2Checksums"\n'
                  '    invoke-static {}, Lcom/atari/mobile/rct4m/Modules;->configJson()Ljava/lang/String;\n\n'
                  '    move-result-object v2\n')
        call = ('    const-string v0, "Bundle/Tycoon/challenges_config.json"\n\n'
                '    invoke-static {v0}, Lcom/atari/mobile/rct4m/Modules;->asset(Ljava/lang/String;)Ljava/lang/String;\n\n'
                '    move-result-object v0')
        maps = call.replace("challenges_config", "challenge_maps_config")
        result = build.patch_scenario_config(prefix + call + "\n" + maps)
        self.assertEqual(result.count("Lcom/atari/mobile/rct4m/ParkScenarios;->fresh"), 1)
        self.assertIn("move-result-object v2\n    move-object v3, v2", result)
        self.assertIn("invoke-static {v0, v3}, Lcom/atari/mobile/rct4m/ParkScenarios;->fresh"
                      "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;", result)
        self.assertTrue(result.endswith(maps))
        for invalid in (result, prefix + call * 2, maps, call, prefix + "    move-object v3, v1\n" + call,
                        prefix + "    if-nez v1, :skip\n" + call):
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

    @patch("build.offline_world", new=lambda data: data)
    @patch("build.suppress_timed_promotions", new=lambda data: data)
    @patch("build.run_goals", new=lambda data: data)
    @patch("build.hide_car_colors", new=lambda data: data)
    @patch("build.drag_new_buildings", new=lambda data: data)
    @patch("build.shop_filters", new=lambda data: data)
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

    def test_new_building_can_be_dragged(self):
        start = 0x540ACC
        engine = bytes(start) + bytes.fromhex("bff710fd00285cd1")
        result = build.drag_new_buildings(engine)
        self.assertEqual(result[start:], bytes.fromhex("c046c04600285cd1"))  # nop, nop, cmp, bne
        with self.assertRaises(ValueError):
            build.drag_new_buildings(result)

    def test_cars_button_block_is_skipped(self):
        start = 0x5AD54A
        engine = bytes(start) + bytes.fromhex("24f6fbf9b34912ae")
        result = build.hide_car_colors(engine)
        self.assertEqual(result[start:start+4], bytes.fromhex("12ae11af"))  # add r6, sp, #0x48; add r7, sp, #0x44
        branch = int.from_bytes(result[start+4:start+6], "little")
        self.assertEqual(branch >> 11, 0b11100)
        self.assertEqual(start + 4 + 4 + 2 * (branch & 0x7FF), 0x5AD5AC)  # the block that adds the queue button
        self.assertEqual(result[start+6:], engine[start+6:])
        with self.assertRaises(ValueError):
            build.hide_car_colors(result)

    GOALS = {0x519D70: "08b5b5f6", 0x51CC94: "9b1a0b2b", 0x51C8E2: "934204d3",
             0x52B580: "002f05d0002803d00368391cdb6898472b68281c5b6b9847", 0x51A85E: "1cf71fff3ff043fc311c"}

    @staticmethod
    def bl(code, address):
        """Target of the Thumb BL at an address."""
        high, low = (int.from_bytes(code[i:i+2], "little") for i in (address, address + 2))
        offset = (high & 0x7FF) << 12 | (low & 0x7FF) << 1
        return address + 4 + offset - ((offset >> 22 & 1) << 23)

    def test_three_goals_run_and_pay_once(self):
        engine = bytearray(0x52B5A0)
        for start, code in self.GOALS.items():
            engine[start:start+len(code)//2] = bytes.fromhex(code)
        result = build.run_goals(bytes(engine))
        self.assertEqual(result[0x519D70:0x519D74], bytes.fromhex("01207047"))  # return true
        self.assertEqual(result[0x51CC96:0x51CC98], bytes.fromhex("ff2b"))      # cmp r3, #255
        self.assertEqual(result[0x51C8E4:0x51C8E6], bytes.fromhex("04e0"))      # always enter the loop
        for branch in (0x52B582, 0x52B586):  # without saved progress continue behind the new call
            self.assertEqual(branch + 4 + 2 * result[branch], 0x52B598)
        self.assertEqual(self.bl(result, 0x52B594), 0x516340)  # ITask::UpdateProgress
        self.assertEqual(self.bl(result, 0x51A85E), 0x42DE0C)  # the goal list
        self.assertEqual(self.bl(result, 0x51A862), 0x51B1BC)  # CQuestSystem::ClaimReward
        leave = int.from_bytes(result[0x51A866:0x51A868], "little")
        self.assertEqual(0x51A866 + 4 + 2 * (leave & 0x7FF), 0x51A8C4)
        changed = {i for i in range(len(engine)) if engine[i] != result[i]}
        self.assertTrue(all(any(a <= i < a + len(c) // 2 for a, c in self.GOALS.items()) for i in changed))
        for start in self.GOALS:
            broken = engine.copy()
            broken[start] ^= 1
            with self.assertRaises(ValueError):
                build.run_goals(bytes(broken))
        with self.assertRaises(ValueError):
            build.run_goals(result)

    def test_windows_program_makes_the_same_corrections(self):
        source = (Path(build.__file__).parent / "windows/game/src/native.rs").read_text("utf-8")
        engine = bytearray(0x52B5A0)
        for start, code in self.GOALS.items():
            engine[start:start+len(code)//2] = bytes.fromhex(code)
        goals = build.run_goals(bytes(engine))
        for start, code in self.GOALS.items():
            row = re.search(rf"\(0x{start:x}, &\[([^\]]+)\],\s*&\[([^\]]+)\]\)", source)
            old, new = (bytes(int(x, 16) for x in part.split(",")) for part in row.groups())
            self.assertEqual(old, bytes.fromhex(code))
            self.assertEqual(goals[start:start+len(new)], new)
        for address, engine_patch in ((0x540ACC, build.drag_new_buildings), (0x5AD54A, build.hide_car_colors)):
            row = re.search(rf"\(0x{address:x}, &\[([^\]]+)\], &\[([^\]]+)\]\)", source)
            old, new = (bytes(int(x, 16) for x in part.split(",")) for part in row.groups())
            tail = bytes.fromhex("5cd1") if address == 0x540ACC else bytes.fromhex("12ae")
            result = engine_patch(bytes(address) + old + tail)
            self.assertEqual(result[address:address+len(new)], new)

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
