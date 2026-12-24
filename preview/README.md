# First mission experiment

Use a **disposable Android profile**. The experiment shares the normal package name and changes cached map settings. A main park export omits the active mission and its completion record. Keep the experiment separate from any park you want to keep.

## Try it locally

1. Follow the [Windows build guide](../README.md#build-on-windows). Add `--scenario-preview` to the `--modern` command. This creates `build/RCT4-Mission-Preview.apk` from your own supported base. The ordinary game output stays separate.
2. Open the preview offline on the test profile. Reach level 8, or [restore a copy of a test park](../cloud/README.md#recover-a-park-in-a-fresh-android-emulator). Wait for the park to load and save. If the mission is missing after the first launch, reopen the game.
3. Tap **World Map**, then **mission_01** next to Tycoon Park. Choose **Start**. The goal is an average excitement rating of 3.
4. In **Build → Attractions**, choose the Octopus Ride for 5,000 coins. Drag it to free land beside the wooden coaster. Confirm, wait for construction and tap the completion check.
5. Choose **Goto Map**. Check the stars, select **Tycoon Park**, then **Goto Park**. Let the park save. If the prize has not appeared yet, restart the game. Check **Scenario Rewards** and compare the main park with your pre-test export.

## Results and limits

An Android 17 emulator running an experimental build reached The Devil's Park in airplane mode. The starting rating was 1.7. Finishing the Octopus Ride triggered completion. The map displayed three stars and the local server returned challenge ID 0 with rating 3. The initial version of the local server omitted the request ID. The park loaded, but the client discarded the completion record. The experiment now returns the matching ID on challenge replies so the game can process the original rewards.

A cold launch with that completion record restored all three stars. The game displayed **2,000 XP, 16,000 coins and 5 tickets**. The park moved from level 8 to 16 and earned a further 4,000 coins and 120 tickets across those eight levels. These figures come from a test save, with no recorded purchase or timed promotion.

| Checkpoint | Coins | Tickets | XP |
| --- | ---: | ---: | ---: |
| Before syncing the completion | 100,999 | 1,030 | 954 |
| After mission and level rewards | 120,999 | 1,155 | 2,954 |
| After a second restart with 22 seconds away | 121,022 | 1,155 | 2,954 |

The last increase matched the 23-coin offline payout. The park retained 59 objects and 12 water tiles. The client recorded the three-star reward once.

The test exposes one map from the supplied base and uses six scenery definitions for its preplaced objects. The preview keeps the level gate, goals and rewards from that map. The regular server still returns all 50 configurations for auditing. Its installer excludes this experiment. The installer builder rejects the extra preview marker.

Open work includes resuming an unfinished mission, restoring completion history on a different device and testing the other 49 maps.
