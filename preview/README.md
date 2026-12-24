# Offline mission preview

Use a **disposable Android profile**. The experiment shares the normal package name and changes cached map settings. A main park export omits the active mission and its completion record. Keep the experiment separate from any park you want to keep.

## Try it locally

1. Follow the [Windows build guide](../README.md#build-on-windows). Add `--scenario-preview` to the `--modern` command. This creates `build/RCT4-Mission-Preview.apk` from your own supported base. The ordinary game output stays separate.
2. Open the preview offline on the test profile. Reach level 8, or [restore a copy of a test park](../cloud/README.md#recover-a-park-in-a-fresh-android-emulator). Wait for the park to load and save. If the mission is missing after the first launch, reopen the game.
3. Tap **World Map**, then **mission_01**. Choose **Start**. The goal is an average excitement rating of 3.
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

## Resume the second mission

On the test profile, reach level 10 and open **World Map → mission_02 → Start**. Sell a decoration and return to the world map. Let the game save before closing it. Launch again and select **mission_02 → Resume**. Check the timer and the decoration. Build steel coasters to reach 700, 800 or 950 feet.

In the Android 17 test, the clock went from 32:44:13 to 32:42:05 across a restart. The flower pot sold near the gate stayed gone. The home park still had 60 objects, 12 water tiles, 1,155 tickets and the first mission's three stars. Only the 133 coins earned over 124 seconds away were added.

Three steel coasters brought the total to 808 feet. Armbat stopped drawing in the coaster menu. After a force stop, the game offered **Resume** with both stars and all 808 feet intact. During that test the main park earned 817 coins over 1,115 seconds. Its object count, XP and tickets stayed the same.

A fourth steel coaster reached the 950-foot goal. The World Map showed three stars on both missions. The local server returned ratings of 3 for IDs 0 and 1. The 48 other missions have yet to be played.

Returning to Tycoon Park awarded 2,200 XP, 20,000 coins and 5 tickets. Seven level rewards added another 3,500 coins and 105 tickets.

| Home park checkpoint | Level | XP | Coins | Tickets |
| --- | ---: | ---: | ---: | ---: |
| Before completing mission 2 | 16 | 2,959 | 123,227 | 1,155 |
| After the mission and level rewards | 23 | 5,159 | 146,727 | 1,265 |
| After reopening the park | 23 | 5,159 | 146,755 | 1,265 |

One relaunch crashed in the guest graphics thread after the first save. The next attempt restored the park. The extra 28 coins matched the offline credit logged on the interrupted launch. Neither mission paid twice. The park kept its 60 objects, 12 water tiles and $30 value.

The client can clear its own active mission while loading the home park. The preview holds that state in memory from the first successful home load to the first map response. It restores it only if the client cleared the value. A new save, a second load or a completion cancels recovery. Single-result updates keep the best star count per mission.

## Check map dependencies

The preview places the first two missions in slots 2 and 3. Slot 1 is reserved for the land tutorial. Seven additional scenery definitions cover the two starting layouts. The regular installer excludes this code and rejects preview inputs.

Run the audit with your private stock preferences and base APK. Keep both files local.

```powershell
py -3 mission_audit.py path/to/rct.xml --base $base --summary
py -3 mission_audit.py path/to/rct.xml --base $base --mission 1
```

The audit uses zero-based IDs. IDs 0, 1, 9 and 18 have all their starting templates. Across all 50 maps, 46 reference at least one of 35 missing building types, and 14 use one of three missing coaster or transport types. These counts overlap. A complete inventory cannot verify paths, ride behavior or rewards.

Cross-device transfer of mission history and active missions remains untested. Keep the preview on a disposable profile. Armbat may repeatedly show a response warning even when the park is running.
