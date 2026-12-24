"""Verify one first-time three-star clear using three private home park exports."""
import backup
import debug
from level_fixture import starting_xp


def _count(value):
    return type(value) is int and 0 <= value <= 2_147_483_647


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _prize(row):
    tiers = row.get("tiers")
    keys = ("xp", "coins", "tickets")
    _require(isinstance(tiers, list) and len(tiers) == len(keys)
             and all(isinstance(t, dict) and set(t) == {key} and _count(t[key]) and t[key] > 0
                     for key, t in zip(keys, tiers)), "Unexpected reward tiers.")
    return tuple(t[key] for key, t in zip(keys, tiers))


def verify(exports, rows, ratings, return_credit, restart_credit):
    """Compare the live result and tier amounts with actual awards. Never edit a save."""
    _require(len(exports) == 3 and _count(return_credit) and _count(restart_credit),
             "Specify three exports and valid offline credits.")
    _require(all(_count(k) and k < 50 and _count(v) and 1 <= v <= 3 for k, v in ratings.items()),
             "Invalid mission history.")
    expected = {str(k): v for k, v in ratings.items()}
    previous_sync = previous_played = -1
    players = []
    layout = None
    for raw in exports:
        park = backup._restore_park(raw)
        sample = debug.archive_sample(raw)
        player = park["player_data"]
        sync = park.get("park_sync_timestamp")
        _require(sample["valid_water"] and sample["water_layout"] is not None
                 and sample["valid_balance"] and sample["valid_state"]
                 and _count(sync) and sync > previous_sync and player["gameplay_time"] >= previous_played,
                 "Invalid park or out-of-order exports.")
        previous_sync, previous_played = sync, player["gameplay_time"]
        current = (park["park_info"]["encoded_park_name"], sample["layout"],
                   sample["tracks"], sample["water_layout"])
        _require(layout is None or current == layout, "Home park layout changed.")
        layout = current
        _require(sample["purchases"] == 0 and _count(player.get("limited_time_promo_start"))
                 and player["limited_time_promo_start"] == 0
                 and player.get("limited_time_promo_start_times") == [],
                 "Missing or nonzero purchases or promotions.")
        rewards = player.get("rewarded_challenges_list", {})
        _require(isinstance(rewards, dict) and all(_count(v) and expected.get(k) == v
                                                  for k, v in rewards.items()),
                 "Home park and mission results disagree.")
        if players:
            _require(rewards == expected, "Missing mission payout.")
        else:
            new = expected.keys() - rewards.keys()
            _require(len(new) == 1, "Expected one new mission.")
            mission = int(next(iter(new)))
        players.append(player)

    before, paid, restarted = players
    row = rows.get(mission)
    _require(ratings[mission] == 3 and isinstance(row, dict) and row.get("id") == mission
             and _count(row.get("minLevel")) and 3 <= row["minLevel"] <= before["level"] <= 84,
             "Expected a new three-star result for an unlocked mission.")
    xp, coins, tickets = _prize(row)
    final_xp = before["xp_points"] + xp
    # The first playable mission unlocks at level 8. Use the standard cumulative
    # thresholds, not the potentially incorrect level in the paid snapshot.
    level = before["level"]
    while level < 84 and final_xp > starting_xp(level + 1):
        level += 1
    gained = level - before["level"]
    money = before["money"] + coins + gained * 500 + return_credit
    premium = before["premium"] + tickets + gained * 15
    for player, credit in ((paid, 0), (restarted, restart_credit)):
        _require((player["level"], player["xp_points"], player["money"], player["premium"])
                 == (level, final_xp, money + credit, premium), "Unexpected reward or restart balance.")
    return mission
