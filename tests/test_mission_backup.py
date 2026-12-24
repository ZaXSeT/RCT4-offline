"""Synthetic preview backups only. No files, game, device or network required."""
import json
import unittest

import backup
import mission_backup


APK = "0123456789abcdef" * 4
OMITTED = object()


def snapshot(rewards=OMITTED):
    player = {"level": 16, "xp_points": 2954, "money": 120999, "premium": 1155,
              "gameplay_time": 240}
    if rewards is not OMITTED:
        player["rewarded_challenges_list"] = rewards
    park = {
        "park_info": {"park_id": "1", "encoded_park_name": "Q2Fmw6k=", "park_name": "Café"},
        "player_data": player,
        "map_data": {"Cells": [{"x": 3, "y": 5, "wtr": True}]},
        "buildings_data": [{"id": "bush", "ownerCell": {"cellX": 4, "cellY": 6}}],
        "coasters_data": [], "crates": [], "park_sync_timestamp": 123,
    }
    return json.dumps({"format": 1, "created": "2026-01-01T00:00:00Z", "park": park},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def result(number, stars):
    return {"challengeId": number, "rating": stars}


class MissionBackupTests(unittest.TestCase):
    def round_trip(self, rewards, completed, active):
        original = snapshot(rewards)
        backup._restore_park(original)
        payload = mission_backup.encode(original, completed, active, APK)
        self.assertIsInstance(payload, bytes)
        restored, history, resumed, apk = mission_backup.decode(payload)
        self.assertIsInstance(restored, bytes)
        self.assertEqual(json.loads(restored), json.loads(original))
        backup._restore_park(restored)
        self.assertEqual(history, completed)
        self.assertEqual(resumed, active)
        self.assertEqual(apk, APK)

    def test_no_history_or_active_mission(self):
        self.round_trip(OMITTED, [], "")
        self.round_trip({}, [], "")

    def test_paid_reward_and_opaque_resume_text(self):
        self.round_trip({"0": 3}, [result(0, 3)], '  café 雪 🎢\n{"opaque": true}\t')

    def test_all_twenty_ids_and_star_boundaries(self):
        rewards = {str(n): n % 3 + 1 for n in range(20)}
        self.round_trip(rewards, [result(n, n % 3 + 1) for n in range(20)], "")

    def test_history_must_match_the_paid_rewards_exactly(self):
        for rewards, history in (
                (OMITTED, [result(0, 3)]), ({}, [result(0, 3)]), ({"0": 3}, []),
                ({"0": 3}, [result(0, 2)]), ({"0": 3}, [result(1, 3)]),
                ({"0": 3, "1": 1}, [result(0, 3)]),
                ({"0": 3}, [result(0, 3), result(1, 1)]),
                ({"0": 3}, [result(0, 3), result(0, 3)]),
                ({"0": 3}, [result(0, 2), result(0, 3)])):
            with self.subTest(rewards=rewards, history=history), self.assertRaises(ValueError):
                mission_backup.encode(snapshot(rewards), history, "", APK)

    def test_malformed_and_out_of_range_records(self):
        for history in (None, {}, "[]", [None], [{}], [{"challengeId": 0}], [{"rating": 3}]):
            with self.subTest(history=history), self.assertRaises(ValueError):
                mission_backup.encode(snapshot({}), history, "", APK)
        for number in (-1, 20, 50, False, 0.0, "0"):
            rewards = {str(number) if type(number) is int else "0": 3}
            with self.subTest(number=number), self.assertRaises(ValueError):
                mission_backup.encode(snapshot(rewards), [result(number, 3)], "", APK)
        for stars in (0, 4, 1.0, True, "1", None):
            with self.subTest(stars=stars), self.assertRaises(ValueError):
                mission_backup.encode(snapshot({"0": 1}), [result(0, stars)], "", APK)
            with self.subTest(paid=stars), self.assertRaises(ValueError):
                mission_backup.encode(snapshot({"0": stars}), [result(0, 1)], "", APK)

    def test_invalid_reward_table(self):
        for bad in (None, [], "{}", False):
            with self.subTest(table=bad), self.assertRaises(ValueError):
                mission_backup.encode(snapshot(bad), [], "", APK)

    def test_require_lowercase_sha256(self):
        for bad in (APK.upper(), APK[:-1], APK + "0", APK + "\n", "g" * 64, "", 123, None):
            with self.subTest(apk=bad), self.assertRaises(ValueError):
                mission_backup.encode(snapshot(), [], "", bad)

    def test_active_limit_counts_utf8_bytes(self):
        at_limit = "é" * (1024 * 1024)
        self.round_trip({}, [], at_limit)
        with self.assertRaises(ValueError):
            mission_backup.encode(snapshot(), [], at_limit + "a", APK)
        for bad in (None, {}, 5, b""):
            with self.subTest(active=bad), self.assertRaises(ValueError):
                mission_backup.encode(snapshot(), [], bad, APK)

    def test_reject_incomplete_or_wrong_park(self):
        for key in ("map_data", "coasters_data", "crates", "player_data"):
            sample = json.loads(snapshot())
            del sample["park"][key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                mission_backup.encode(json.dumps(sample).encode(), [], "", APK)
        sample = json.loads(snapshot())
        sample["park"]["park_info"]["park_id"] = "2"
        with self.assertRaises(ValueError):
            mission_backup.encode(json.dumps(sample).encode(), [], "", APK)

    def test_reject_unknown_outer_format_and_regular_export(self):
        for data in (snapshot(), b"not JSON", b"[]", b'{"format":999}', b""):
            with self.subTest(prefix=data[:20]), self.assertRaises(ValueError):
                mission_backup.decode(data)
