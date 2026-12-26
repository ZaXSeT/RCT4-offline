# Roadmap

The first playable milestone is a park that opens, earns income and survives a restart in airplane mode. The next milestone is a complete progression path without real-money purchases.

[Live checklist](https://github.com/ZaXSeT/RCT4-offline/issues/1) · [Build and test instructions](README.md) · [Status data](docs/status.json)

## Status

![Progress and verification notes for each feature](docs/progress.svg)

## 1. Verify the park on an emulator

The Android 7.1.1 ARM32 emulator loaded an interactive park with sound and water disabled. A Ferris wheel, six new road tiles and a custom wooden coaster survived a force-stop. After adding maintenance settings to the coaster materials, a repaired train ran with a 3,600-second service interval. Sustained operation and guest access still need testing. The Android 11 emulator crashed during ARM translation. The Android 17 image supports 64-bit apps only. Armbat translated the ARM32 engine and reached an interactive park.

- [x] Verify the local server independently from native rendering.
- [x] Launch in airplane mode and interact with the park selection dialog on ARM32.
- [x] Capture an interactive park with networking disabled on ARM32.
- [x] Build a Ferris wheel, add road tiles, collect from the ice cream stand and reach level 3.
- [x] Restart offline once. Verify the layout, rotations, 108 XP and 94,750 coins with the [debugger](README.md#debugger).
- [x] Test the eight-hour cap, per-building limits, clock rollback, closed parks and duplicate payments with synthetic saves.
- [x] Compare a cold launch with the previous park. The game displayed 95K and the debugger confirmed a gain of 590 coins in 2,163 seconds.
- [x] Repeat with the virtual radio link shut down. Airplane mode was on, both radios were off and there was no default route. The next 76 seconds added 50 coins.
- [x] Repair the Ferris wheel and confirm the next payout includes 275 coins from the wheel and 275 from Octopus Ride. The total was 682 coins after 331 seconds, with no duplicate XP.
- [x] Close the game during a 180-second build. After 205 seconds, finish Octopus Ride with the green check and verify 90 XP, a single claim and 101 extra coins in the export.
- [x] Check a fifth cold start after renaming the app. The debugger measured 2,149 coins over 1,999 seconds and preserved all 42 objects.
- [x] Test the 0.2.9 export in a fresh Android 17 profile in airplane mode. The first launch needed repeated taps on Wait. The game saved 100 visitors. Closing nine seconds into a 50-second Ferris wheel build and reopening after the timer credited 73 coins. Claiming the ride awarded 90 XP and the level 2 prize once. The second restart added 96 coins, leaving 95,669 coins and 1,015 tickets. All 36 objects and 12 water tiles survived. See the [five-export check](README.md#check-the-first-ferris-wheel).
- [x] Credit offline income after a crash during loading. The game saves a blank park ID for a few seconds. The payout now finds the ID when exactly one park exists. A launch with a blank ID credited 23 coins for 23 seconds away in the preview on Android 17.
- [x] Release the blank park ID fix in installer 0.2.10. After a forced close during loading, the exported game paid 70 coins for 38 seconds away. The 0.2.9 payout code paid nothing in the same test.
- [ ] Confirm guests board a working ride and follow its income over a longer session.
- [x] Build a wooden coaster for 70 coins, restart offline, check all eight rail entries and repair the ride to see a train.
- [x] Edit and reconnect the existing wooden coaster in Android 17. Verify the new rail and both neighboring links after a restart. Watch the train move again.
- [ ] Observe guests boarding and leaving the coaster during sustained operation.

A server response alone cannot pass this milestone.

## 2. Validate Android compatibility

- [x] Preserve water rendering on the Android 17 emulator by skipping only empty draws. Compare two frames with a stationary camera.
- [x] Play local music and native effects offline. Record 44.1 kHz output, mute music, test effects and restore the music slider.
- [x] Restore the water decoration in new and cached configurations. Select, expand and sell water. Reload two ponds with 14 tiles and compare their coordinates.
- [x] Confirm one Water tile from Decorations and verify the saved tile count rises from 14 to 15 with no change to the 100,030-coin balance. Reload all 15 tiles.
- [x] Restore the starter booth and walkable road types. Check that a missing entrance no longer crashes the reload. Observe guests walking along the paths.
- [x] Extend the Roundabout path with four tiles for 200 coins. Verify 35 road cells form one group after restart.
- [ ] Test sound, water and app switching on physical hardware.
- [x] On Android 17 API 37, install the patcher and export the game in airplane mode. Verify direct ARM32 installation fails on a 64-bit-only image.
- [x] Open the exported APK through Armbat 0.2.2. Recover a truncated hostel image and three missing building directories. Verify the saved 104-coin payout and build a Ferris wheel for 5,000 coins.
- [x] Force-stop Armbat. Confirm 35 objects retained their positions and rotations and 1,000 tickets survived. Check the second payout of 24 coins over 37 seconds.
- [x] Finish the Ferris wheel in the Android 17 guest. Verify 90 XP, level 2 and a five-ticket reward in the save.
- [x] Detect Armbat guest crashes, check foreground activity and count the four primary texture pairs in the debugger.
- [x] Reproduce missing starter archives on an existing guest. Update to 0.2.1, verify 39 recovered files and match all 34 objects after a 92-coin payout.
- [x] Close both ZIP readers explicitly. Verify a fresh Armbat profile launches on the first attempt with no recorded crash. Build a Roundabout for 1,500 coins.
- [x] Restart during Roundabout construction. Match 35 objects and the 19-coin gain in 31 seconds. Claim 30 XP and five tickets. Verify the next save and the crash buffer.
- [x] Lay seven Road-1 tiles to the Roundabout for 350 coins and 21 XP. Restart and verify 42 objects, 38 connected road cells and an 11-coin payout.
- [x] Compare exported parks without a device. Count visitors, road groups and queue pieces separately.
- [x] Build a free Queue Center and place both Roundabout gates. Spend 80 coins on eight queue tiles and 500 coins on ten public road tiles. Verify the banner, all eight links, both gate targets and the exit road in the reloaded save.
- [ ] Follow one guest through the full ride and exit, then repeat after a restart. The route debugger can check the saved connections. It cannot track passengers.
- [ ] Repeat clean starts on more devices and test interruptions during unpacking.
- [ ] Test direct installation on a physical device with 32-bit ARM support. Record Android version, ABI list, memory page size and build hash.
- [ ] Check touch input, rotation, backgrounding and resume on the physical phone.
- [ ] Evaluate [Armbat and an ARM32 guest](README.md#test-on-an-arm64-only-phone) on a 64-bit-only phone. Repeat the park test with networking disabled.
- [x] Test browser control requests against the running game. The first local frame took 12.2 seconds and a tap request took 42.2 seconds. A system prompt interrupted the next frame. On a later run with `--emulator-mouse`, the tap request took 1.8 seconds and opened the marketplace. The two frames took 4.4 and 3.4 seconds. Emulator load varied between runs.
- [ ] Test sustained input and frame delivery in a phone browser. The ARM32 software emulator is too slow for comfortable remote play.
- [ ] Repeat installation, launch, save and upgrade tests on every new Android release before marking it supported.

## 3. Protect park data

- [x] Confirm that the server can write a test park and reload it after a process restart.
- [x] Add a versioned local snapshot exporter and test a [private backup server](cloud/README.md) locally with synthetic data.
- [x] Verify the exported snapshot against a park modified through game controls.
- [x] Restore a real export to a separate Android 7.1.1 diagnostics app. Restart that app and verify the park and player data with the read-only comparison.
- [x] Verify that a folder copy alone can conflict with runtime preferences. In a lab guest, replay a level 2 snapshot and verify all 35 objects after the next autosave.
- [x] [Recover two exported parks in separate fresh Android 17 test installations](cloud/README.md#recover-a-park-in-a-fresh-android-emulator). Verify the first autosave, collect from a stand, edit a coaster and check cold launches.
- [ ] Repeat recovery on a physical phone with a separate test profile. Additional park slots remain untested.
- [ ] After offline play works, test an optional owner-hosted backup over HTTPS. Confirm the game still works when the service is unavailable.
- [x] Simulate a failed file replacement. Verify that the old contents remain readable.
- [x] Simulate an interruption between the two server writes in a JVM test. Recover the missing files from committed preferences and verify the payout appears once.
- [x] Upgrade a populated park using the same signing key. Confirm 41 object positions and rotations, level 3, XP, tickets and the new balance.

## 4. Remove microtransactions

The [store changes](store.py) disable payment requests and selected ad paths during the local build. The remaining tests cover what a player can still see and whether every essential upgrade is attainable.

- [x] Inventory the packaged sample economy. It contains 60 entries including roads and decorations, 15 positive premium prices and three store records.
- [x] Compare the sample with the running park's 127 building entries. Of these, 63 had a positive ticket price.
- [x] Remove the Android billing permission, center the remaining six store buttons and hide extra sale badges in the patched layouts.
- [x] Disconnect Google and Amazon billing, the offline purchase adapter and rewarded ad entry points.
- [x] Confirm the Resources and Promotion tiles disappeared from the marketplace. Open the Coasters and Attractions menus and place a ride.
- [x] Test price conversion and level rewards in Java. Verify that applying the same prices twice leaves costs stable.
- [x] Check the updated Android cache. All 127 building entries have zero ticket cost and levels 2–60 grant at least five tickets each in the configuration.
- [x] Open the six-tile marketplace through Armbat and select a Ferris wheel from Attractions.
- [x] Claim the level 2 ticket award in airplane mode. The balance increased from 1,000 to 1,005 without a purchase.
- [x] Test both balance shortcuts in the restored level 3 park. No offers appeared and neither balances nor the purchase counter changed.
- [x] Remove both balance shortcuts in 0.2.2. Tap the balances and old button positions before and after restart in Armbat.
- [x] Remove the music purchase panel from Settings in 0.2.3 and verify both volume controls remain visible.
- [x] Earn level 3 and 4 rewards with no purchases. Both awarded 500 coins and 15 tickets. Confirm 261 XP and 1,035 tickets in the level 4 save.
- [x] Empty the three packaged offers. Verify all 22 modified layouts and the removal of billing permission and the old store adapter.
- [x] Check 49 shop cards, 28 track prices and three add-ons against the standard rules. Reapply the configuration and confirm costs stay the same.
- [x] Reproduce the timed promotion at level 8, disable the legacy offer, then repeat with the exported APK. A 30-coin bush brought a test save from 949 to 954 XP. The reward added 500 coins and 15 tickets. No promotion started and no purchase was recorded.
- [ ] Check every remaining payment prompt and rewarded offer during play. Test late-game unlocks.
- [x] Reproduce missing digits on Android 17 and verify that text remains visible after repeated shop visits.
- [x] Verify that the level 2 and 3 popups show 500 coins and 15 tickets and both rewards reach the save.
- [x] Restore the Food stand, Businesses, Restaurants, Greenhouse, Stone and Other filters. Hide empty Mascots, Flags and Queue Line categories. Keep the queue control on the ride.
- [x] Verify the level 83 to 84 transition with a test save. One bush brought XP from 44,649 to 44,654. The reward added 500 coins and 15 tickets with no recorded purchase or timed offer.
- [ ] Check late rewards and text after a longer play session.
- [ ] Audit each ticket cost, construction shortcut and exclusive unlock. Provide an earnable route for every progression requirement.
- [ ] Preserve existing balances and purchased unlocks during migration. Verify that no progress requires an external account, ad or payment.

## 5. Balance standard play

The test park started with 100,000 coins and 1,000 tickets. Version 0.2.2 converts building prices at 250 coins per ticket and awards at least 500 coins and 15 tickets per level after level one. The [offline income model](README.md#offline-earnings) uses configured rates and capacities. Repeat each stage in a fresh, standard park. Keep sandbox results separate.

| Stage | Measure | Acceptance check |
| --- | --- | --- |
| Opening | Cash remaining after a ride, path and first business | A new park can earn income before running out of cash |
| Early expansion | Construction time, XP, collection intervals and time to recover costs | Several build orders can reach the next unlock |
| Midgame | Maintenance, net income and idle capacity | A park can recover from an expensive build through normal play |
| Late game | Coaster costs, expansion prices and access to premium items | All essential content is reachable without purchases or unlimited funds |
| Existing parks | Balances, owned items, map layout and level | Updating keeps the park usable and preserves earned progress |

Generate a local spreadsheet-compatible baseline from a supported original or offline input.

```powershell
py -3 economy.py "D:\Input\RCT4Mobile-1.13.5-original.apk"
```

The command accepts either supported base. It writes the packaged sample to `build/economy-baseline.csv` and the standard configuration model to `build/economy-standard.csv`. The latter includes road orientations and coaster material variants. The Java rules and Python report agreed on eight fields for all 127 entries. The report includes 63 price conversions, 46 shorter build timers, 17 increased XP awards and 28 larger storage caps. Nine entries previously earned nothing while away because storage was zero. All 33 positive-rate entries now have storage. Eligibility still depends on the actual park and building states.

Rows 2 through 60 use the lower of the existing XP threshold and `100 + 150n + 5n(n - 1)`, where `n` is the row number minus two. Crossing row 3 at 250 XP took the test park to level 4. Row 60 falls from 7,021,000 to 25,330 XP. Version 0.2.4 extends the complete 60-row table through row 84 at 45,610 XP. Every new row awards 500 coins and 15 tickets.

The [progression audit](README.md#check-a-batch-of-saves-or-the-economy) found that 22 of the 50 scenario gates exceed level 60. The updated table covers the highest gate. Version 0.2.5 adapts the challenge configuration when the server loads it. Existing parks and the bundled challenge maps keep their layout.

- [x] Replace 13 missing build targets in scenarios 17, 19, 28, 31, 35, 39, 45, 46 and 49 with available items from their own shop lists.
- [x] Replace 11 single-option coaster filters with steel or titanium. Keep the original goals, quantities, rewards and timing.
- [x] Compare all 50 live scenario configurations with the expected result on the Android 17 emulator.
- [x] Fill the empty **Goals** window with [25 new goals](README.md#goals). Test each kind of goal, a restart in the middle and a single payout after a forced stop. The original list is lost.
- [x] Open the **Food type** panel of a food stand. It closed the game because two dates were missing from the offline configuration.
- [x] Open the material tabs of the coaster shop after building a coaster. The server sent each finished coaster as a shop card without a material and the game closed.
- [x] Release the goals and both crash fixes in version 0.2.12.
- [ ] Turn finished coasters into working blueprint cards. They are stored, but the shop cannot show them.
- [ ] Offer something after the last goal, for example daily goals.
- [x] Show the saved home park on the world map. The server supplied the park details and the emulator labeled Tycoon Park as Main Park.
- [x] Carry a nonzero park value through the legacy loader. The mission preview retained $30. The regular export retained $50 with a separate tycoon value of $1,580.
- [x] Check the World Map numbers against the park summary. The Android 17 test displayed $0 and 109 visitors.
- [x] Provide rating settings for 12 attractions and four coaster materials. Check every restricted coaster list against its rating goal.
- [x] Complete the first challenge on a [separate level 8 preview](preview/README.md). The map showed three stars and the server recorded a rating of 3. The main park retained its 59 objects.
- [x] Remove 1,831 unavailable optional choices from 197 mixed filters. The audit found zero missing filter IDs across the 50 live configurations, down from 45. Preserve required objectives and restrict this change to the standard catalog.
- [ ] Test the starting maps, including unavailable building and transport entries. Verify road orientation in scenario 49 and play each scenario through its reward.
- [x] Restore the first three-star prize in the main park on restart. The client awarded 2,000 XP, 16,000 coins and 5 tickets. On the following launch, only 23 coins of offline income were added.
- [x] Resume the second mission after a cold start. The sold pot stayed gone, the clock advanced and the previous three stars were intact.
- [x] Check all 50 starting layouts with [the offline audit](preview/README.md#check-map-dependencies). The first 20 layouts have template coverage. Resolve 23 building and three coaster or transport types before opening all maps.
- [x] Reload the 808-foot coaster objective and finish the second mission with four coasters. The server retained both three-star results.
- [x] Transfer an active mission and two completed results to a fresh emulator. The 156,545-byte state matched. Resume needed a second launch after a graphics crash.
- [x] Finish the third mission on the destination emulator. Its park reached $125,050 and all three results showed three stars. The main park reached level 30.
- [x] Check all 20 preview shop filters, goals and rewards against the standard catalog. The earlier preview had shop filter differences in all 20 missions. All 20 live mission configurations now match.
- [x] Restore the missing decorative car sheet in mission 4. Rebuild the three numbered ride sheets, compare their bytes with the original files and confirm both rides render on Android 17.
- [x] Resume the fourth mission with 57,000 coins after a crash and complete all five rides. All 12 stars survived a restart. The home park reached level 38 and earned only 26 offline coins on the next launch.
- [x] Clear the fifth mission using 25,000 coins. [Compare three home saves](preview/README.md#fifth-mission-and-reward-check) with the live result. The park reached level 47 and retained 15 stars after a restart.
- [x] Stop the sixth mission from finishing on arrival. Its centrifuge had the Octopus Ride's rating of 6, so the park opened at 5.25 against a top goal of 5.2. The centrifuge now rates 3.5 and the debugger rejects rating and value goals that a starting layout already meets.
- [x] Clear the [sixth and seventh missions](preview/README.md#sixth-and-seventh-missions). Each prize was paid once. The park reached level 62 with 21 stars.
- [x] Clear the [eighth mission](preview/README.md#eighth-mission) with four titanium coasters. The prize was paid once. The park reached level 70 with 24 stars.
- [x] Clear the [ninth to twelfth missions](preview/README.md#ninth-to-twelfth-missions). Each prize was paid once. The park reached the level 84 cap with 36 stars.
- [x] Clear the [thirteenth to twentieth missions](preview/README.md#thirteenth-to-twentieth-missions). Each prize was paid once. The home park has 60 stars.
- [x] Open the third World Map group, missions 15 to 20.
- [x] Resume the twelfth mission after a day with the emulator off. Its park value, coins and rides were intact.
- [x] Stop the reward check from failing when the camera has been turned. The game saves different artwork for the same queue tile, so the debugger now compares its line style and position.
- [x] Open the second World Map group after a restart. Missions 8 to 14 appeared on Android 17.
- [x] Find the cause of the graphics thread crashes in Armbat. A fresh Android 17 profile crashed on three of seven launches, with the same abort as earlier reports. A recorder on the last one caught `assertion failed: header->magic && header->size`. Its CPU translator looks for a floating-point record in the ARM64 signal frame, and the x86 emulator's ARM translation layer leaves that record out.
- [ ] Confirm on a 64-bit ARM phone that this crash does not occur. The Linux kernel supplies the missing record there, but this has not been tested. In the emulator, launch the game again after a crash.
- [x] Verify the first 20 live configuration and map pairs with the [mission debugger](preview/README.md#inspect-or-transfer-a-mission).
- [ ] Play the remaining 30 missions and verify their rewards before enabling them in the installer. Their layouts need litter and other missing building types first.

| Operating ride | Cost in coins | Coins per minute | Storage | After 15 minutes away | Full payouts to recover cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Roundabout | 1,500 | 15 | 750 | 225 | 2 |
| Ferris wheel | 5,000 | 50 | 2,500 | 750 | 2 |

Both rides have a theoretical payback time of 100 minutes before storage limits. The last column assumes repeated absences long enough to reach the cap. Ideal times exclude downtime, demand and operating costs. Blank estimates indicate insufficient data or no offline payout. Compare actual earnings before tuning prices.

## 6. Release checks

The [Android installer](installer/README.md) is a preview for players who have the supported offline base. Keep game data, saves and signing keys local.

- [x] Rename the game and its launcher activity to RCT4 Offline.
- [x] Build a standalone installer without bundling a game APK or expansion data.
- [x] Reject a wrong input in airplane mode on Android 17 and export a locally signed APK using the supported base.
- [x] Check the exported signature and alignment with Android SDK tools. Compare 1,708 payload entries byte for byte and confirm the installer retained its signing key after an update.
- [x] Install the 0.2.6 preview in a fresh Android 17 emulator and export in airplane mode. Restore a 58-object test park, build one bush, claim the level 8 reward and restart. Match all 59 objects, 954 XP, 1,030 tickets, 12 water tiles and the 22-coin payout.
- [x] Test the 0.2.12 export. On Android 17 in airplane mode, the 0.2.11 to 0.2.12 update kept the signing key and all 1,708 entries matched the PC build. An old park finished a goal and its reward was paid once after a forced stop. A first launch without a save showed three goals.
- [x] Test the 0.2.11 export. On Android 17 in airplane mode, the 0.2.10 to 0.2.11 update kept the signing key and all 1,708 entries matched the PC build. A level 2 park kept 36 objects and gained a dragged Roundabout, level 3 and its prize. All 37 objects survived a restart.
- [x] Test the 0.2.10 export. On Android 17 in airplane mode, the 0.2.9 to 0.2.10 update kept the signing key and all 1,708 entries matched the PC build. A level 2 park kept 36 objects, 12 water tiles and 1,015 tickets. A first launch without a save also opened a park.
- [x] Test the 0.2.9 export. On Android 17 in airplane mode, the 0.2.6 to 0.2.9 update kept the signing key. All 1,708 exported entries matched the PC build. The level 8 park kept 59 objects, 954 XP and 1,030 tickets. The game credited exactly 2,325 coins after 10,884 seconds away. The pond appeared on screen, the save contained 12 water tiles and Android reported two active audio tracks at 44,100 Hz. One ride needed maintenance.
- [x] Verify the 0.2.6 to 0.2.8 upgrade in airplane mode. The signing certificate matched the previous export and all 1,708 payload entries matched the new PC build. The exported game reloaded the 59-object park, added a flower and kept all 60 objects after a restart. Offline credits matched both times at 2,325 and 26 coins.
- [x] Update the installer from 0.2.6 to 0.2.7 in airplane mode on Android 17. Verify the signing certificate, 1,708 exported entries, 59 saved objects and two distinct offline awards of 1,853 and 22 coins.
- [ ] Investigate the recurring Armbat response dialog on cold starts. The game reopened after choosing Wait.
- [ ] Verify a fresh game and an in-place update on physical hardware.
- [ ] Test a long play session with a populated park before promoting a stable release.

[Release notes](docs/release-0.2.12.md) · [Download the preview](https://github.com/ZaXSeT/RCT4-offline/releases/tag/v0.2.12)

## 7. Windows EXE

**Playable preview in release 0.2.12.** A native Rust program translates the ARM32 engine, runs the park server from the player's own APK and needs no Android emulator. It can pack the program and the APK into one EXE. See the [Windows guide](windows/README.md).

- [x] **Runtime feasibility.** The program runs all 1,152 engine start routines and matches 42 math routines against the processor. The Android emulator route worked but used 4.1 GB of memory and was dropped.
- [x] **Desktop launcher.** Start one EXE without a terminal, choose the APK once and reach a park. Problems are shown in plain messages.
- [x] **Mouse and keyboard.** Select, pan, zoom, type, resize and use full screen. Drag a new ride to free land. Build and save a coaster.
- [x] **Saves and progression.** Windows saves stay separate. A level 84 Android park opened with its layout, XP and tickets. A restart paid 84 coins for 64 seconds away.
- [x] **Windows preview.** Publish the game-free program with a checksum in release 0.2.11.
- [ ] Test on a clean PC, on Windows 10, on AMD and Intel graphics and in long sessions.
- [x] Finish a mission on Windows. The first mission of the preview earned three stars and paid its prize once.
- [ ] Finish the other 19 preview missions on Windows.

## Updating the chart

Edit [docs/status.json](docs/status.json) and its date. Set each entry to `done`, `partial` or `todo` and include a short verification note. Run `py -3 scripts/progress.py` and commit the updated JSON and SVG together. Each section is scored independently, with one point per completed check, half a point per partial check and zero for pending work. Percentages are rounded to the nearest whole number.
