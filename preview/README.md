# First mission experiment

Use a **disposable Android profile**. The experiment shares the normal package name and changes cached map settings. A main park export omits the active mission and its completion record. Keep the experiment separate from any park you want to keep.

## Try it locally

1. Follow the [Windows build guide](../README.md#build-on-windows). Add `--scenario-preview` to the `--modern` command. This creates `build/RCT4-Mission-Preview.apk` from your own supported base. The ordinary game output stays separate.
2. Open the preview offline on the test profile. Reach level 8, or [restore a copy of a test park](../cloud/README.md#recover-a-park-in-a-fresh-android-emulator). Wait for the park to load and save. If the mission is missing after the first launch, reopen the game.
3. Tap **World Map**, then **mission_01** next to Tycoon Park. Choose **Start**. The goal is an average excitement rating of 3.
4. In **Build → Attractions**, choose the Octopus Ride for 5,000 coins. Drag it to free land beside the wooden coaster. Confirm, wait for construction and tap the completion check.
5. Choose **Goto Map**. Check the stars, select **Tycoon Park**, then **Goto Park**. Compare the main park with your pre-test export.

## Results and limits

An Android 17 emulator running an experimental build reached The Devil's Park in airplane mode. The starting rating was 1.7. Finishing the Octopus Ride triggered completion. The map displayed three stars and the local server returned challenge ID 0 with rating 3. The main park still had 59 objects, 12 water tiles, 954 XP, 1,030 tickets and 99,920 coins. The advertised prizes did not reach those balances.

The test exposes one map from the supplied base and uses six scenery definitions for its preplaced objects. The preview keeps the level gate, goals and rewards from that map. The regular server still returns all 50 configurations for auditing. Its installer excludes this experiment. The installer builder rejects the extra preview marker.

Open work includes paying the prize exactly once, resuming an unfinished mission, restoring completion history and testing the other 49 maps.
