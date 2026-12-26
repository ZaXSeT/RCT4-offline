# Offline mission preview

Use a **disposable Android profile**. The experiment shares the normal package name and changes cached map settings. Use the mission backup command below to include the active mission and its completion record. Keep the experiment separate from any park you want to keep.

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

A fourth steel coaster reached the 950-foot goal. The World Map showed three stars on both missions. The local server returned ratings of 3 for IDs 0 and 1.

Returning to Tycoon Park awarded 2,200 XP, 20,000 coins and 5 tickets. Seven level rewards added another 3,500 coins and 105 tickets.

| Home park checkpoint | Level | XP | Coins | Tickets |
| --- | ---: | ---: | ---: | ---: |
| Before completing mission 2 | 16 | 2,959 | 123,227 | 1,155 |
| After the mission and level rewards | 23 | 5,159 | 146,727 | 1,265 |
| After reopening the park | 23 | 5,159 | 146,755 | 1,265 |

One relaunch crashed in the guest graphics thread after the first save. The next attempt restored the park. The extra 28 coins matched the offline credit logged on the interrupted launch. Neither mission paid twice. The park kept its 60 objects, 12 water tiles and $30 value.

The client can clear its own active mission while loading the home park. The preview holds that state in memory from the first successful home load to the first map response. It restores it only if the client cleared the value. A new save, a second load or a completion cancels recovery. Single-result updates keep the best star count per mission.

## Third mission on another emulator

An Android 17 test restored a level 23 home park with two three-star results. Mission 3 opened with 25,000 coins and a park value of $105,050. One Octopus Ride increased the value to $110,050. The player returned to the World Map and exported the active mission.

A fresh emulator running the same APK read the identical 156,545-byte mission state. The home park retained all 60 objects, 146,727 coins, 5,159 XP and 1,265 tickets. The first attempt to resume stopped with a PNG decoding error in Armbat. On relaunch, the Octopus Ride was in place, the clock had advanced, and 20,000 coins remained in the mission. Two more Octopus Rides and a Ferris Wheel brought the park to $125,050. The map and local server recorded three stars for each of the first three missions. The home park reached level 30 with 7,759 XP and 1,375 tickets. The balance rose from 175,292 to 175,360 on the next launch, matching only the 68 coins earned in 64 seconds away. The exported record showed all three results and no active mission.

## Mission shops and building graphics

The first 20 live missions now match the standard offline configuration, including shop filters, objectives and rewards. Earlier previews counted scenery and upgraded rides already on the map as items the player could buy. That disabled the shop filter cleanup on all 20 maps. The preview now uses the original catalog for these checks while retaining the extra objects for rendering.

The fourth mission exposed an interrupted download. The cache held a zero-byte image for a decorative car. The updated preview restored the 2,226,581-byte image from its local pack. Its SHA-256 matched the archived file. A second test moved the local Pirate Ship and Chain Carousel packs to a backup folder. The game rebuilt all three numbered sheets byte for byte. Some packs start at sheet 2. The preview supplies their missing early descriptors so the client can find the original images. It leaves existing descriptors intact.

To check the cache after a crash, run the following even if Armbat is closed. The debugger reads file sizes only. A clean result cannot establish that every required image is present or renders correctly.

```powershell
py -3 mission_debug.py --adb $adb --serial emulator-5586 --textures-only
```

For a complete comparison of the 20 live missions, use the running preview, the standard PC build and the matching private base. The APK and billing checks apply to the standard file. The live comparison checks the preview.

```powershell
py -3 audit_progression.py path/to/rct.xml --json-jar $jsonJar --base $base --apk build/RCT4-Offline.apk --adb $adb --serial emulator-5586 --preview-count 20
```

## Fourth mission on Android 17

Build a Pirate Ship and four Chain Carousels. This test spent 10,000 of the 65,000 starting coins. Armbat closed while the fourth ride was under construction. After reopening the game, the balance was still 57,000 coins. The goal briefly showed **0/5**. Tapping the green check over the finished ride brought the count back to **4/5**. Claiming the last ride completed the goal at **5/5**.

The World Map and the local server both showed three stars for each of the first four missions. Returning to the home park awarded 4,000 XP, 30,000 coins and five tickets. Eight level rewards added another 4,000 coins and 120 tickets. The mission backup showed four completed missions and no active mission.

| Home park | Level | XP | Coins | Tickets | Objects | Water tiles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| After the rewards | 38 | 11,759 | 211,848 | 1,500 | 60 | 12 |
| After a cold start | 38 | 11,759 | 211,874 | 1,500 | 60 | 12 |

The 26 additional coins matched 26 seconds of offline income. The purchase count stayed at zero. All 105 cached building images had data, but the graphics thread can still crash. To save an unfinished mission, return to the World Map and look for **in progress** before closing the app.

## Fifth mission and reward check

The fifth park started at $106,900 with 30,000 coins. Four Octopus Rides and a Ferris Wheel cost 25,000 coins together. Claiming the fifth ride reached the $130,000 goal with 5,000 coins to spare. The World Map and the local server showed 15 stars across the first five missions.

| Home export | Level | XP | Coins | Tickets |
| --- | ---: | ---: | ---: | ---: |
| Before the mission | 38 | 11,759 | 211,874 | 1,500 |
| After the prize and nine level rewards | 47 | 16,259 | 253,374 | 1,640 |
| After a cold start | 47 | 16,259 | 253,392 | 1,640 |

The 41,500-coin increase came from the 37,000-coin prize and nine level rewards of 500 coins. The next launch added only 18 coins of offline income. The park kept all 60 objects and 12 water tiles.

To check another first-time three-star result, run `py -3 backup.py export --adb $adb --serial emulator-5586` at three checkpoints. Save one export before entering the mission, one after all prizes have been paid at home and one after a cold start. Wait for a new autosave at each step. Leave the home park layout and balance untouched between exports. Run this during that last session, using the three local file paths in order.

```powershell
py -3 mission_debug.py --adb $adb --serial emulator-5586 --reward-saves $before $paid $reopened
```

The debugger reads the mission tiers, star history and latest offline credit from the running preview. If a restart between the first two exports also earned coins, record that credit separately and add `--return-credit N`. The default is zero. The check assumes standard level rewards, one newly paid mission and no other home income. It rejects a second prize, missing stars, changed building or coaster positions, changed water tiles, purchases and timed offers. Keep the exports private.

## Sixth and seventh missions

An earlier preview awarded all three stars for the sixth mission as soon as the map loaded. The park starts with a centrifuge and Bumper Cars. The centrifuge borrowed the Octopus Ride's rating of 6, which put the average at 5.25. The highest goal is 5.2. The centrifuge now has a rating of 3.5, the same as the Roundabout. This is an offline balance choice because the original rating is not in the local data. The preview also corrects the copied value in a cached configuration. Results from the earlier build do not count as a playtest.

With the fix, an Android 17 test opened the park at 3.9 with 20,000 coins and no stars. Three Octopus Rides raised the rating to 4.6, 5 and 5.2. They cost 15,000 coins.

The seventh park starts with 65,000 coins and a goal of 0/4. A 4D Cinema and three Bumper Cars cost 10,500 coins. The last completion check brought the count to 4/4 well inside the 69-hour limit for three stars.

| Home export | Level | XP | Coins | Tickets |
| --- | ---: | ---: | ---: | ---: |
| Before mission 6 | 47 | 16,259 | 253,993 | 1,640 |
| After the prize and eight level rewards | 55 | 21,259 | 297,993 | 1,765 |
| After a cold start | 55 | 21,259 | 298,021 | 1,765 |
| After the mission 7 prize and seven level rewards | 62 | 26,759 | 346,521 | 1,875 |
| After a cold start | 62 | 26,759 | 346,552 | 1,875 |

The reward check passed for both missions. The two restarts added only 28 and 31 offline coins. The park kept its 60 objects. The next visit to the World Map showed missions 8 to 14 with empty stars. None of them has been played yet.

The mission debugger now lists **Goals already met at the start** and fails if a starting layout passes a rating or park value goal. It skips the rating check on maps with a coaster because that rating depends on the track.

## Eighth mission

The eighth park starts with 78,000 coins and asks for 1,000, 1,300 and 1,700 feet of coaster track. The shop offers one Titanium Coaster to design by hand. Four coasters cost 1,840 coins in total.

| Coaster | Coins | Total track in feet | Stars |
| --- | ---: | ---: | ---: |
| First | 650 | 596 | 0 |
| Second | 430 | 1,082 | 1 |
| Third | 550 | 1,542 | 2 |
| Fourth | 210 | 1,700 goal reached | 3 |

**Complete** closed each loop back to the station. The third and fourth coasters crossed land outside the park. The game asked before adding those plots and charged 0 coins.

| Home export | Level | XP | Coins | Tickets |
| --- | ---: | ---: | ---: | ---: |
| Before mission 8 | 62 | 26,759 | 348,006 | 1,875 |
| After the prize and eight level rewards | 70 | 32,759 | 397,006 | 2,000 |
| After a crash and relaunch | 70 | 32,759 | 397,027 | 2,000 |
| After a clean cold start | 70 | 32,759 | 397,040 | 2,000 |

The first launch after the prize credited 21 offline coins, then closed with an abort in the graphics thread. The next launch loaded the park with the prize and those 21 coins intact. It added no offline income for the short time since the crash. The game saves a blank park ID while it loads, and the payout skipped any park without one. [That is now fixed](../README.md#offline-earnings). A clean cold start then added 13 coins for 13 seconds away. The reward check passed with `--return-credit 21`. The park kept its 60 objects.

## Ninth to twelfth missions

All four missions earned three stars on Android 17. Each has a single goal and awards more stars for finishing sooner.

| Mission | Starting coins | Goal | Built | Coins spent |
| --- | ---: | --- | --- | ---: |
| 9 | 35,000 | Park value from 85,000 to 140,000 | 13 Pool Halls | 55,900 |
| 10 | 30,000 | Average excitement from 1.7 to 5.5 | Two Freefall Dropzones | 6,000 |
| 11 | 110,000 | One Freefall Dropzone and three Merry-Go-Rounds | The four rides | 9,000 |
| 12 | 70,000 | Park value from 106,900 to 130,000 | Five Octopus Rides | 25,000 |

The ninth park cannot afford its goal at the start. Income collected from the first Pool Halls paid for the rest. New buildings count toward the park value only after you tap the green check.

Mission time keeps running while the game is closed. The twelfth mission was left open and the emulator was off for about a day. It resumed with a park value of 116,900, 45,000 coins and all five rides. Three green checks added 5,000 each and finished the mission within its 50-hour limit for three stars.

| Home export | Level | XP | Coins | Tickets |
| --- | ---: | ---: | ---: | ---: |
| Before mission 9 | 70 | 32,759 | 397,511 | 2,000 |
| After prize 9 and eight level rewards | 78 | 39,759 | 446,511 | 2,125 |
| After prize 10 and six level rewards | 84 | 47,259 | 494,532 | 2,220 |
| After prize 11 | 84 | 55,259 | 544,550 | 2,228 |
| Before mission 12 | 84 | 55,259 | 547,788 | 2,228 |
| After prize 12 | 84 | 64,259 | 597,788 | 2,236 |

The reward check passed for all four. The cold starts after each prize added only 21, 18, 23 and 26 offline coins. The balance rose by 3,238 coins between prize 11 and mission 12, all offline income from four launches. Level 84 is the cap, so missions 11 and 12 paid no level rewards. The home park kept its 60 objects. No crash occurred in these four missions.

The ninth check first failed because the camera had been turned. The game saves different artwork for a queue tile in each view. The debugger now compares the line style and position of queue tiles and ignores the artwork.

In the tenth park, a minute of screenshots at the wooden coaster shows a train stopping with riders and leaving with different ones. Individual guests were not followed.

## Thirteenth to twentieth missions

These eight missions also earned three stars each on Android 17. All 20 layouts in the preview have now been played to completion, for 60 stars. The third World Map group opened after a restart.

| Mission | Starting coins | Goal | Built | Coins spent |
| --- | ---: | --- | --- | ---: |
| 13 | 80,000 | 1,120 feet of track | Two Carbon Fiber Coasters | 1,540 |
| 14 | 330,000 | Two Swinging Hammers and two 4D Cinemas | The four rides | 13,000 |
| 15 | 50,000 | Average excitement from 3.3 to 6.5 | 14 Freefall Dropzones | 42,000 |
| 16 | 35,000 | 1,700 feet of track | Three Steel Coasters | 1,990 |
| 17 | 130,000 | Park value from 58,600 to 280,000 | Six Steakhouses, 15 Pool Halls and 17 Merry-Go-Rounds | 221,500 |
| 18 | 300,000 | One Italian Restaurant and one Chain Carousel | Both buildings | 6,250 |
| 19 | 130,000 | 2,460 feet of track | Four Titanium Coasters | 2,480 |
| 20 | 500,000 | One Swinging Hammer and two Roundabouts | The three rides | 5,000 |

- **Track length.** A steep climb and drop adds about 50 feet to a coaster that covers the same ground. In mission 16 a loop of 107 pieces with low hills measured 843 feet. In mission 19 a loop of 103 pieces with four tall towers measured 1,033 feet.
- **Excitement.** A finished ride counts as zero until you tap its green check. The average drops while several rides wait.
- **Income.** Shops and restaurants have a **Collect** button. The Merry-Go-Rounds in mission 17 did not. Pool Halls repaid their price fastest among the larger buildings and funded about 91,500 coins of that mission.
- **Land.** Mission 19 used plots outside the park for two coasters. The game asked first and charged 0 coins.

| Home export | XP | Coins | Tickets |
| --- | ---: | ---: | ---: |
| Before mission 13 | 64,259 | 599,145 | 2,236 |
| After prize 13 | 73,759 | 649,145 | 2,244 |
| After prize 14 | 83,759 | 709,163 | 2,252 |
| After prize 15 | 93,759 | 769,179 | 2,260 |
| After prize 16 | 105,759 | 829,200 | 2,268 |
| After prize 17 | 118,759 | 895,793 | 2,276 |
| After prize 18 | 133,759 | 970,816 | 2,284 |
| After prize 19 | 148,759 | 1,045,837 | 2,292 |
| After prize 20 | 166,759 | 1,125,855 | 2,300 |

The reward check passed for all eight. The cold starts after each prize added only 18, 16, 21, 18, 23, 21, 18 and 26 offline coins. Other small differences between rows are offline income from later launches. The home park stayed at level 84 with 60 objects. Mission 17 was left open overnight with the emulator off and resumed with its buildings and coins. No crash occurred.

## Inspect or transfer a mission

The preview returns 20 mission and map pairs. It shows at most seven on the World Map at a time. Slot 0 belongs to the main park and slot 1 is reserved for the land tutorial. After earning a star on each map in a group, restart to load the next group. The client still checks previous results and your park level. All three groups appeared on Android 17.

Use the emulator's actual serial in place of the example below. The mission debugger only reads data. Omit `--expect-completed` to see the saved results without an expectation.

```powershell
py -3 mission_debug.py --adb $adb --serial emulator-5586 --expect-count 20 --expect-completed 0:3,1:3,2:3,3:3,4:3
py -3 mission_backup.py export --adb $adb --serial emulator-5586
```

Finish pending rewards and let the park save before exporting. If a mission is active, return to the World Map and check that it says **in progress**. The tool reads the last saved home park, mission history and any active mission in one request. It refuses a snapshot if the stars and paid rewards differ. Keep the resulting `backups/missions-*.json` private. A regular park backup omits mission history and active play.

For a transfer, use a **fresh Android emulator** with Armbat initialized and stopped. Copy the exact same preview APK into its Armbat folder as `RCT4-Offline.apk` before starting the game. Supply the path printed by the export command.

```powershell
py -3 mission_backup.py stage $snapshot --adb $adb --serial emulator-5588
```

Staging checks the APK digest, refuses an existing game profile and verifies every file before publishing the new profile. Open the game, let the park load, then check the previous stars and the **Resume** button. Keep the original emulator and backup until you have checked the result. This workflow is for your own local saves. There is no cloud upload.

## Check map dependencies

The preview uses seven scenery definitions and twelve additional building templates for the first twenty starting layouts. The latter keep the local artwork and placed IDs but borrow parameters from similar offline buildings. They do not add new shop cards. These approximations can affect ratings and income. The regular installer excludes mission code.

Run the audit with your private stock preferences and base APK. Keep both files local.

```powershell
py -3 mission_audit.py path/to/rct.xml --base $base --summary
py -3 mission_audit.py path/to/rct.xml --base $base --mission 2
```

IDs start at zero. The first 20 layouts have their required templates. All 30 remaining layouts contain litter. Of 2,620 litter placements, 2,464 share a road cell. These four litter types need separate handling so they do not block visitor paths. There are also 19 missing ordinary building types. Fourteen of the later maps need hanging coasters or transport networks. Mission 21 is the first with a transport dependency. Availability checks cannot verify paths, textures, income or rewards. The first 20 maps have end-to-end playtests. Armbat can still show response warnings and occasionally close while loading a park.
