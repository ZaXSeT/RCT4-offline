import json
import unittest
from unittest.mock import patch

import mission_reward


class MissionRewardTests(unittest.TestCase):
    def setUp(self):
        self.rows = {4: dict(id=4, minLevel=12, tiers=[{"xp": 4500}, {"coins": 37000}, {"tickets": 5}])}
        self.ratings = dict.fromkeys(range(5), 3)
        self.parks = []
        for i, money in enumerate((211874, 253374, 253400)):
            player = dict(level=47 if i else 38, xp_points=16259 if i else 11759,
                          premium=1640 if i else 1500, money=money, gameplay_time=100 + i,
                          num_in_app_purchases=0, limited_time_promo_start=0,
                          limited_time_promo_start_times=[],
                          rewarded_challenges_list={str(k): 3 for k in range(5 if i else 4)})
            buildings = [dict(id=name, ownerCell=dict(cellX=n, cellY=0), state=64)
                         for n, name in enumerate(["road_1", "ice_cream_stand", "booth", "gift", "hostel"])]
            pond = [dict(x=k, y=4, wtr=True) for k in range(12)]
            self.parks.append(dict(player_data=player, park_sync_timestamp=500 + i * 120,
                                   park_info=dict(encoded_park_name="private", park_opened=True),
                                   buildings_data=buildings, map_data=dict(Cells=pond),
                                   coasters_data=[], crates=[]))

    def check(self, return_credit=0, restart_credit=26):
        exports = [json.dumps(dict(format=1, park=p)).encode() for p in self.parks]
        return mission_reward.verify(exports, self.rows, self.ratings, return_credit, restart_credit)

    def test_three_stars_nine_level_rewards_and_one_restart(self):
        self.assertEqual(self.check(), 4)
        for park in self.parks[1:]:
            park["player_data"]["money"] += 73
        self.assertEqual(self.check(return_credit=73), 4)

    def test_prize_and_level_balances_must_match_at_both_checkpoints(self):
        for i in (1, 2):
            player = self.parks[i]["player_data"]
            for key in ("money", "premium", "xp_points"):
                for delta in (-1, 1):
                    with self.subTest(i=i, key=key, delta=delta), \
                            patch.dict(player, {key: player[key] + delta}), self.assertRaises(ValueError):
                        self.check()

    def test_requires_exactly_one_new_three_star_record(self):
        before, after, restart = [p["player_data"]["rewarded_challenges_list"] for p in self.parks]
        for target, change in ((before, {"4": 3}), (before, {"0": 2}), (after, {"4": 2}),
                               (restart, {"0": 0}), (restart, {"5": 3}), (self.ratings, {4: 2})):
            with self.subTest(change=change), patch.dict(target, change), self.assertRaises(ValueError):
                self.check()

    def test_rejects_purchases_and_edited_layout(self):
        mid, last = self.parks[1:]
        for target, change in ((mid["player_data"], {"num_in_app_purchases": 1}),
                               (mid["buildings_data"][0], {"id": "tree"}),
                               (last["buildings_data"][1]["ownerCell"], {"cellY": 10}),
                               (last["map_data"]["Cells"][0], {"x": 90})):
            with self.subTest(change=change), patch.dict(target, change), self.assertRaises(ValueError):
                self.check()

    def test_rejects_missing_and_duplicate_tiers_and_negative_credits(self):
        tiers = self.rows[4]["tiers"]
        for invalid in (tiers[:-1], tiers + [tiers[0]], [*tiers[:2], {"tickets": "5"}]):
            with self.subTest(tiers=invalid), patch.dict(self.rows[4], tiers=invalid), self.assertRaises(ValueError):
                self.check()
        for credits in ((-1, 26), (0, -1)):
            with self.subTest(credits=credits), self.assertRaises(ValueError):
                self.check(*credits)
