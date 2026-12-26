# RCT4 Offline

An experimental local server for RollerCoaster Tycoon 4 Mobile 1.13.5 on Android. It runs inside the app at `127.0.0.1:8192` and stores park data on the device.

[**Download the Android installer**](https://github.com/ZaXSeT/RCT4-offline/releases/download/v0.2.12/RCT4-Offline-Installer.apk) · [**Windows preview**](https://github.com/ZaXSeT/RCT4-offline/releases/download/v0.2.12/RCT4-Offline-Windows.exe) · [Phone setup](installer/README.md) · [Release notes](docs/release-0.2.12.md)

**Bring your own offline base.** The installer applies the patch to a compatible 1.13.5 unlimited offline base (206,846,769 bytes). The original store APK lacks the expansion files. The resulting game uses the standard economy with music, sound effects and water enabled. A new park starts with a small pond. Existing parks keep their terrain.

**Keep the game offline.** The installer has no network permission. The exported game uses a local server and retains legacy SDKs. The current build skips Grow Mobile startup and open reporting. Keep Wi-Fi and mobile data off while testing. The debugger flags failed Grow Mobile lookups without saving the host or raw log.

**Android 17 emulator test passed in airplane mode.** Armbat 0.2.2 launched a new park on the first attempt. Two fresh profiles also [recovered saved parks](#recover-a-saved-park-and-edit-a-coaster), including a level 3 park with an editable wooden coaster. Direct game installation still requires ARM32 support. The Android 7.1.1 ARM32 emulator ran a park and earned coins after five restarts. Testing on physical phones is pending.

[Roadmap](ROADMAP.md) · [Windows version](windows/README.md) · [Progress tracker](https://github.com/ZaXSeT/RCT4-offline/issues/1) · [Offline earnings](#offline-earnings) · [Build instructions](#build-on-windows) · [Debugger](#debugger) · [Private backups](cloud/README.md)

## Status

**Windows has a playable preview.** A native program runs your own APK without an Android emulator and can pack both into one EXE. It uses about 50 MB of memory while playing. Parks, the coaster editor, music, saves and offline income work on the test PC. The download contains no game files, so you need your own APK. See the [Windows guide](windows/README.md).

[![Progress by milestone, including the current Android compatibility limits](docs/progress.svg)](ROADMAP.md)

Each bar measures completed checks in its own section. A partial check counts as half. The [source data](docs/status.json) and [chart generator](scripts/progress.py) are available in this repository.

## Test results

### Android 17 with Armbat

**Version 0.2.12 fills the Goals window with [25 goals](#goals).** The updated installer kept the signing key and the export matched the PC build. An old level 2 park showed the first three goals. A new Roundabout completed one and paid 500 coins once. After a restart the next goal was active and a planted flower still counted as 1/5. It also fixes two crashes that version 0.2.11 has on Android 17 and Windows. See the [0.2.12 release notes](docs/release-0.2.12.md). The game closed when you tapped **Food type** on a food stand. After you had built a coaster, it also closed when you opened a material tab such as **Steel** in the coaster shop.

**Version 0.2.11 lets you drag new buildings into place.** The updated installer kept the signing key and the export matched the PC build. A new building or coaster station can be dragged to free land before confirming. The **Cars** button of a coaster is gone. The offline configuration has no car colors and the engine closed when that panel opened. On Android 17 a dragged Roundabout and a new wooden coaster with 12 track pieces survived a restart. The Roundabout led to level 3 with 500 coins and 15 tickets. See the [0.2.11 release notes](docs/release-0.2.11.md).

**Version 0.2.10 pays offline income after the game closes while loading.** On Android 17 the updated installer kept the signing key and the export matched the PC build. A level 2 park kept all 36 objects. After a forced close during loading, the next launch paid 70 coins for 38 seconds away. See the [0.2.10 release notes](docs/release-0.2.10.md).

**Version 0.2.9 improves recovery of building graphics.** When an image needs repair, the game checks it before restoring the matching layout files. The game retries a failed repair at the next launch. On Android 17 the updated installer kept the signing key, restored all 59 objects and credited 2,325 coins in airplane mode.

**The [separate mission preview](preview/README.md#thirteenth-to-twentieth-missions) has 20 layouts.** All 20 missions earned three stars each. The fourth park recovered after a crash. The sixth used to finish as soon as it loaded and now needs three new rides. The eighth needed four new coasters. The twelfth resumed after a day with the emulator off. The home park reached level 84, the cap, and kept its rewards after a restart. All three World Map groups opened. Missions remain experimental and are excluded from the installer.

**Version 0.2.8 keeps the park value after a restart.** On Android 17, a 50-coin flower raised the World Map value from $0 to $50. The exported game still showed $50 after a cold start. This fix carries forward the last saved value. It cannot reconstruct older values already saved as zero. See the [0.2.8 release notes](docs/release-0.2.8.md).

**Version 0.2.6 restores ride queues and six shop filters.** Select a ride and tap **Add Queue**. Place the free Queue Center once. Return to the ride, set the entrance and exit, choose a line style and connect the queue to a public path. Give the exit a separate path back to the park. The three styles cost 10, 20 and 30 coins per tile.

In **Food & Biz**, use Food stand, Businesses or Restaurants. In **Decorations**, use Greenhouse, Stone or Other. Water is free under Other. Filters without any matching cards are hidden in these two menus.

The exported game reloaded 59 objects, 41 connected roads, eight queue tiles and both Roundabout gates. After 19 seconds away, the balance rose by 22 coins. Guests used both gates. A full trip by one passenger is still unconfirmed. The [release notes](docs/release-0.2.6.md) cover the level 8 test, startup warnings and world map limitations.

**Version 0.2.5 keeps shop text visible during repeated visits.** Earlier builds could lose individual digits and then entire labels. The new renderer reuses four field IDs and a small pool of text buffers. In one session the emulator opened 11 categories across five different menus. The balance, XP, names and prices were still visible at the end.

**Version 0.2.3 adds sound and animated water.** Adjust **Music** and **Sounds** separately in Settings. One local track loops after the park loads. The music purchase panel is gone. The emulator captured 44.1 kHz audio with music on and with only effects enabled.

**Version 0.2.4 restores the entrance in new parks.** Guests walked from the ticket booth along the paths. Four new road tiles connected the Roundabout to the starter paths for 200 coins. After a restart the debugger matched all 40 objects, 35 connected road cells, 30 XP, 1,015 tickets and 15 water tiles. The level 2 park earned 20 coins in 16 seconds. Watching a guest board and leave a ride is still on the checklist.

New parks start with a 12-tile pond. Existing parks keep their layout. Choose **Build → Decorations → All → Water** to place a free tile. Confirm and wait for an autosave. [Water controls](installer/README.md#music-and-water) also cover expanding a pond.

Under load Armbat sometimes showed a response warning during startup. Choosing **Wait** let the test continue.

**Version 0.2.2.** In airplane mode, installer 0.2.1 updated in place. The new export retained its signing certificate and matched all 1,708 payload entries of the PC build. The level 2 park kept all 42 objects and received 1,119 coins for 2,089 seconds away. Both balance shortcuts disappeared. Tapping their former positions and the balances left the park open.

The test added a Roundabout and a Ferris wheel for 6,500 coins. They took 15 and 50 seconds respectively. The first level-up popup lost some text in Armbat. A restart restored the numbers, preserved all 44 objects and paid 16 coins. A new plot was offered for zero coins. Completing an Octopus Ride on it brought the park to **level 4 with 261 XP**, 45 objects, 88,941 coins and 1,035 tickets. Both levels awarded 500 coins and 15 tickets each. No in-app purchases were recorded. A second cold start retained all 45 objects and the expanded map. It awarded 23 coins for nine seconds away, bringing the total to 88,964.

**Still to test.** Guest boarding, long sessions and later unlocks need more playtesting. If text goes missing, wait for a save and restart the guest.

**Clean install, 0.2.1.** An Android 17 API 37 emulator had a fresh Armbat 0.2.2 profile, airplane mode on and both Wi-Fi and mobile data off. The installer was updated from 0.2.0 before importing the game. The new build closed both ZIP readers explicitly. The guest extracted 32 art packs, prepared 39 starter files and reached the park on the first launch. The first save arrived about 50 seconds after the server started. The crash buffer was empty.

The test park started with 100,000 coins and 1,000 tickets. Panning to open land before selecting **Build → Attractions → Roundabout** enabled placement. The exported save showed 98,500 coins, 35 objects and construction at cell (2, 0). The game was force-stopped during the 30-second build.

On the next launch the server measured **31 seconds** since the last save and credited **19 coins**, bringing the balance to 98,519. The debugger matched every object ID, position and rotation, along with level, XP and 1,000 tickets. Tapping the completion check raised the park to level 2. The next export confirmed 30 XP, 1,005 tickets, 35 objects and 98,519 coins. The crash buffer stayed empty through the restart. A later cold start credited 126 coins after 155 seconds. The two 15-coin-per-minute producers contributed 38 each and the stand hit its 50-coin limit.

**Road test, 0.2.1.** Seven new Road-1 tiles extended the existing path to the Roundabout. The park spent 350 coins and gained 21 XP. After a force-stop, the server credited 11 coins for 12 seconds away. All 42 objects, 51 XP and 1,005 tickets survived. The export showed 98,306 coins, 38 distinct road cells in one connected group and 109 visitors out of 1,000. No queue segments or ticket booths were present. The visitor counter and offline income alone cannot confirm that a guest boarded a ride.

### Installer and earlier guest tests

On Android 17, the installer rejected an unsupported APK and exported a game APK using the supported base in airplane mode. The device kept its signing key across an installer update. All 1,708 uncompressed payload entries matched the desktop build byte for byte. [Check an export](installer/README.md#check-a-phone-export).

The test used an API 37 x86_64 emulator with ARM64 translation, Armbat 0.2.2 and the APK exported by the installer. This runtime already had a park from earlier builds. The new build recovered 33 missing or incomplete files from four cached archives. The hostel image matched the source checksum. Roads, the gift shop and the ice cream stand appeared again.

With Wi-Fi and data off, the first restart added 104 coins over 218 seconds. The save recorded 100,104 coins and 34 objects. Panning to empty land, opening **Build → Attractions** and confirming a Ferris wheel cost 5,000 coins. The next save held 95,104 coins, 1,000 tickets and 35 objects. The wheel was under construction at cell (5, 0). After a force-stop and a second cold launch, the balance rose by 24 coins to **95,128**. The server measured 37 seconds. All 35 object IDs, positions and rotations still matched, including the wheel. Tickets remained at 1,000. After the 180-second timer finished, tapping the green check brought the park to **level 2 with 90 XP and 1,005 tickets**. The save still held all 35 objects and 95,128 coins.

During development, a second test moved the guest files aside while keeping the runtime's preferences. With 0.2.0, Armbat closed once with a ZIP close error (`EIO`). Reopening the game finished extraction. The new park saved normally, but four starter packs still showed loading placeholders across another restart. On the same guest, **a 0.2.1 test build rebuilt all four archives and prepared 39 files**. The roads, hostel, gift shop and ice cream stand rendered. All 34 object positions and rotations matched. The balance rose from 100,019 to 100,111 in 168 seconds.

**Do not rely on copying the Armbat folder as a backup.** When the previous folder was put back, runtime preferences still pointed to the second park. Both test saves were preserved separately. In a controlled emulator test, replaying the saved park and player data through the local game server restored level 2. The game saved again with the same 35 objects, 90 XP, 1,005 tickets and 95,128 coins. This test used a lab snapshot. Use a [fresh emulator for a recovery test](cloud/README.md#recover-a-park-in-a-fresh-android-emulator).

### Recover a saved park and edit a coaster

Two new Android 17 emulators ran Armbat 0.2.2 with the same game exported by installer 0.2.1. Each started with a separate local export in the first park slot. Neither test used a cloud account.

| Save | First game autosave | Play and restart |
| --- | --- | --- |
| Level 2, Roundabout | 42 objects, 51 XP, 1,005 tickets and 98,306 coins | Collected 50 coins. Two restarts earned 15 coins each. Final balance 98,386. |
| Level 3, wooden coaster from Android 7.1.1 | 42 objects, eight rails, 198 XP, 1,000 tickets and 91,103 coins | Replaced one rail for five coins. A restart awarded 26 coins after 18 seconds. Final balance 91,124. |

Both initial loads matched the exported park and player data, apart from server timestamps. The first load had no prior offline clock. On the first Roundabout restart the mobile data setting still read on despite airplane mode and no external default route. The next restart and the coaster test passed the debugger's airplane mode, Wi-Fi, mobile data and routing checks.

The Ferris wheel and coaster needed repairs when the older park resumed. In the coaster editor, removing a piece opened a gap. Reconnecting it, saving and selecting **Build** changed rail reference 4 to 8 and updated both neighbors. The next launch preserved the edited loop. The train moved around the track, and all three rides reported an operating state after repairs. Guest boarding is still unverified. The debugger checks reciprocal rail links and reports repairs separately from layout changes.

This emulator occasionally showed a black screen or an Android wait dialog during startup. Selecting **Wait** allowed loading to continue. The game appeared in a letterboxed region on a 1080 × 1920 display. A 540 × 960 test showed cropped loading graphics. Frame rate, extended play and physical phones still need testing.

### ARM32 test park

On a dedicated ARM32 emulator, the standard economy started with 100,000 coins. The test built a Ferris wheel and six road tiles. The park survived a force-stop with 94,750 coins. The ride still showed a wrench icon. Guest use, custom coaster operation and a clean first launch with this exact variant need further testing.

The APK update kept all 41 object types, positions and rotations, level 3, 108 XP and 1,000 tickets. The balance increased from 94,750 to **95,340 coins**. The hostel earned 540 and the ice cream stand reached its 50-coin capacity. The server reported 2,163 seconds since the last save. The game displayed 95K. Airplane mode was enabled, though the debugger detected a virtual IPv6 default route during this first check.

For the next test the virtual radio link was shut down. The debugger confirmed airplane mode, Wi-Fi and mobile data off and no default route. The park spent 70 coins on a custom wooden coaster. After a force-stop and 76 seconds since the last save, the balance rose from **95,270 to 95,320**. All eight rail entries matched. Tapping the wrench put the train back on the track briefly. The original configuration caused frequent breakdowns.

The test build also restored the exported park in an isolated diagnostics app on a second ARM32 emulator. After restarting that app, the saved objects, rail data and player balances matched. See [recovery checks](cloud/README.md#test-a-restore-locally) for the timestamp exceptions and limits.

The third run started a 180-second Octopus Ride build, closed the game during construction and installed a same-key update. On launch, the debugger confirmed 42 building entries, eight rail entries and **90,421 coins**. The 205-second interval earned 101 coins on top of the 90,320 saved balance. The ride showed a green check. Tapping it raised XP from 108 to 198. The next export confirmed the 90 XP award and the claimed flag.

The fourth launch kept 198 XP and earned **682 coins in 331 seconds**. The balance reached 91,103. The repaired Ferris wheel and the new Octopus Ride earned 275 each, the hostel earned 82 and the stand earned 50. The custom track and all 42 object positions still matched the previous save.

The fifth launch used the renamed game on Android 7.1.1. After 1,999 seconds the balance reached **93,252 coins**, a gain of 2,149. All 42 objects, eight rail entries, level 3, 198 XP and 1,000 tickets matched the previous export. Airplane mode was on with no default route. This check preceded the final changes to guest audio and texture recovery.

| Environment | Observed result |
| --- | --- |
| Android 7.1.1 ARM32, API 25, Google APIs, SwiftShader indirect | `RCT4-Offline.apk` passed park entry, touch controls, construction, leveling and one offline restart. The emulator ran slowly. A Google Play Games installation prompt could be dismissed. |
| Android 17, API 37, isolated server test | In airplane mode, the test app unpacked 92 asset packs. Registration, login, configuration, world map, save and load requests returned data. The test park name, play time and a count of 41 building entries survived a forced restart. |
| Android 17, 64-bit-only emulator | The installer ran. Direct game installation failed with `INSTALL_FAILED_NO_MATCHING_ABIS`. |
| Android 11, x86 and x86_64 emulators | The game installed and the server started. The native engine crashed in `libndk_translation.so`. |
| Android 7.1.1, ARM32 software emulator | The silent build reached park selection. After disabling the legacy Fabric callbacks, the game reached the map renderer. The emulator crashed inside `libGLESv2_enc.so` during `WaterBatch::Render`. The alternative guest renderer could not initialize the framebuffer. |
| Physical Android devices | Direct play requires a compatible ARM runtime. Testing is pending. |

### Recover interrupted downloads

If the game stops during extraction, a partial PNG can crash the next launch. The startup check looks for missing or shorter PNG and JSON entries in the cached hostel, gift shop, ice cream stand and first road packs. Starting in 0.2.1, the unpack worker also asks the local adapter to regenerate absent starter ZIPs from the bundled building sheets. This helps when a runtime remembers the download but has lost the files. The repair step requires an intact local ZIP. An existing file must match the beginning of the archived copy. The check verifies size and CRC before replacing the incomplete file. It leaves park saves alone.

## Offline earnings

The standard build credits the active park when the game starts in a new process. Android can stop the game completely. The calculation needs no network, background service or hosting account. Switching apps briefly may keep the process alive and will not trigger a new payout.

The [income rules](src/ParkRules.java) count up to **eight hours** from the latest saved timestamp or previous payout. Each eligible building earns whole coins at its configured rate up to its capacity. The park must be open. Buildings under construction, upgrading, broken or missing a positive capacity earn nothing. A missing save, first launch or clock rollback cannot produce a payout. Keep automatic time enabled.

The game briefly saves a blank park ID while it loads. If it closed in that window, version 0.2.9 skipped the next payout. Since 0.2.10 the game reads the ID from the save file when exactly one park exists.

| Example from the test park | Coins per minute | Capacity | After 15 minutes | After 8 hours |
| --- | ---: | ---: | ---: | ---: |
| Hostel | 15 | 1,000 | 225 | 1,000 |
| Ice cream stand | 25 | 75 | 75 | 75 |
| Total | 40 | 1,075 | 300 | 1,075 |

These examples assume both buildings were operating the entire time. Time since the last save can include unsaved time before closing. The calculation uses base rates and excludes demand, bonuses and running costs. Construction uses wall-clock time separately from the earnings cap. Reopen the park and use the game's finish button to collect XP.

### Goals

The **Goals** window was empty because its list came from the online service. The original list is not in the game files, so these 25 goals and their rewards are new. They are part of version 0.2.12.

Three goals are active at a time. For a building goal, **GO!** opens the matching shop page. A goal in progress shows its count, for example 1/2. Coins and XP arrive as soon as a goal is completed, even if the game closes before you tap **Claim reward!** Each goal pays once. All 25 pay 39,400 coins together. The window is empty after the last one.

<details>
<summary>All goals and rewards</summary>

| Goal | Task | Coins | XP |
| --- | --- | ---: | ---: |
| Green fingers | Plant 5 flowers, bushes or trees | 300 | 10 |
| First thrills | Build a new ride | 500 | 20 |
| Snack time | Build 2 food stands | 300 | 10 |
| Payday | Collect coins from your buildings 5 times | 500 | 15 |
| On the rails | Build a roller coaster and open it | 1,000 | 40 |
| Room for the night | Build a hotel | 500 | 20 |
| Clean and tidy | Build 2 restrooms | 500 | 15 |
| Something for everyone | Build 2 different rides | 1,000 | 30 |
| Cool water | Build 2 fountains | 500 | 15 |
| Dinner is served | Build a restaurant | 1,000 | 30 |
| Nerves of steel | Build a Steel Coaster and open it | 1,000 | 40 |
| Shopping trip | Build 2 shops, for example a Souvenir Shop | 1,000 | 20 |
| Shade for everyone | Plant 10 trees | 1,000 | 15 |
| Coffee break | Build 2 Coffee Stands | 300 | 10 |
| Worth a visit | Reach a park value of $25,000 | 2,000 | 40 |
| Ghost stories | Build a Haunted House | 1,000 | 25 |
| The big sleep | Build a Large Hotel or a Plaza | 2,000 | 40 |
| Titanium dream | Build a Titanium Coaster and open it | 1,000 | 50 |
| Ride collector | Build 5 different rides | 3,000 | 60 |
| World kitchen | Build 3 different restaurants | 4,000 | 60 |
| Lighter than air | Build a Carbon Fiber Coaster and open it | 2,000 | 50 |
| Busy hands | Collect coins from your buildings 50 times | 3,000 | 50 |
| A sea of flowers | Plant 25 flowers | 2,000 | 30 |
| Worth a fortune | Reach a park value of $100,000 | 5,000 | 100 |
| Park of dreams | Build 10 new rides | 5,000 | 100 |

</details>

Only buildings opened after a goal becomes active count. Park value is the number on the World Map and grows with each purchase. [ParkGoals.java](src/ParkGoals.java) holds the list. The client's own quest system tracks the progress and saves it with the park.

### Playing without purchases

The builder removes the Android billing permission, disables Google and Amazon purchase calls, removes the community purchase adapter and disconnects rewarded ad entry points. In the test park the Resources and Promotion tiles disappeared. Attractions and Coasters remained usable. Version 0.2.2 also removes the balance buttons that led to an empty Resources screen in 0.2.1. The Armbat test showed six centered tiles in two rows. Attractions listed a Ferris wheel for 5,000 coins and a Roundabout for 1,500 coins. Some third-party SDKs remain in the APK. A complete check of every screen and unlock is still pending.

Each ticket in a building price converts to **250 coins** on top of the existing coin price. All 127 catalog entries, including variants, have zero ticket cost. Tickets remain earnable in the game. Existing balances carry over. Some shortcuts may still use tickets.

| Progression | 0.2.1 | 0.2.2 |
| --- | ---: | ---: |
| Longest catalog build | 2,000 seconds | 60 seconds |
| XP threshold for level 4 | 500 | 250 |
| Minimum level reward after level 1 | 5 tickets | 500 coins and 15 tickets |
| Roundabout storage | 200 coins | 750 coins |
| Ferris wheel storage | 800 coins | 2,500 coins |

The [balance report](ROADMAP.md#5-balance-standard-play) covers all 127 base entries. Water and 40 queue components bring the modern catalog to 168. The XP table covers all 50 scenario gates through level 84. The server replaces 13 unavailable build targets and 11 coaster filters. Version 0.2.6 also trims unavailable choices from 197 mixed filters. All 50 server configurations matched the audit. The installer keeps optional missions disabled. The [isolated experiment](preview/README.md) earned three stars on the first map. The main park received the prize once and kept it after a restart. On the second map, the player recovered 808 feet of track after a force stop and reached the 950-foot goal with a fourth coaster. A [local mission backup](preview/README.md#inspect-or-transfer-a-mission) carried the first two results and the active third park to another Android 17 emulator. That park reached the $125,000 goal and the server retained all nine stars. Regular playtests reached level 4. Separate test saves covered the transitions from level 7 to 8 and from 83 to 84.

For attractions and coasters without a configured maintenance interval, the build supplies a four-hour initial interval and a one-hour minimum. Tap the wrench to repair an existing broken ride. The game keeps historical breakdown timestamps, so offline earnings resume only after a later repair and an active state. The wooden coaster uses separate material settings. After repair, the train ran and its saved maintenance interval changed from one second to 3,600 seconds. Sustained operation with guests still needs testing.

## Try a local build

You can [build the APK on your phone](installer/README.md) or use the [desktop builder](#build-on-windows). Do not switch signing keys on a device with an existing park.

1. Use a test device without an existing RCT4M installation. A different signing key can prevent updates. Back up existing parks before making any changes. Uninstalling the app can erase local saves.
2. Copy one APK from the local build folder to the device and open it. Use **RCT4-Offline.apk** for the current release. The earlier ARM32 test used **Park-Local-Silent-NoWater.apk**. Each includes the expansion data. No ZIP archive, separate OBB download or external server is needed. **Server-Test.apk** is a separate diagnostics app. Close it before starting the game because both apps use port 8192.
3. Enable airplane mode, turn off Wi-Fi and start the game. Allow time for the first extraction. The server starts automatically.
4. Select **Keep park** when prompted. The latest build disables automatic Google+ sign-in. Allow placeholders to finish loading. Use **Build**, then **Attractions**. Pan to open land before selecting a ride. Confirm when the placement button is enabled. Select a road and use **One more** to extend it.
5. Close the game and open it again offline. Check that the same park and changes are present.

Old Atari cloud saves are unavailable. The community base has known limitations with daily rewards, social features and some world map slots.

### Check a device

With USB debugging enabled on a test device, replace SERIAL with its ID from the first command.

```powershell
adb devices
py -3 check_device.py -s SERIAL
```

Look for `armeabi` or `armeabi-v7a` before testing installation. A phone that supports only `arm64-v8a` cannot load this engine directly. Raising the target SDK leaves the machine code unchanged. See [Android's 64-bit guidance](https://developer.android.com/google/play/requirements/64-bit).

### Test on an ARM64-only phone

Armbat was tested inside the Android 17 emulator. Both options remain **unverified on physical phones**. Use a clean test profile without personal accounts or sensitive files.

1. On Android 12 or newer with an ARM64 CPU, [Armbat](https://armbat.dev/en/install) accepts legacy `armeabi` games. It requests access to all files. If you trust the runtime, use its **+** button to select `RCT4-Offline.apk` directly. The [runtime requirements](https://f-droid.org/en/packages/dev.armbat/) include OpenGL ES 2.0.
2. An alternative is a [virtual Android environment with 32-bit app support](https://www.vphoneos.com/help/android/32bit-android/). Set up a Mixed or ARM32 guest and install the APK inside it.

After setup, switch the phone to airplane mode and disable Wi-Fi. Start the game from the runtime. Verify a park opens, place a ride, then quit and reopen the same park offline. Record the Android and runtime versions, the APK variant and the last working screen. Armbat stores diagnostic output at `/sdcard/armbat/logs/current.log`. Keep raw logs private.

## Build on Windows

This section builds the Android app. The [Windows guide](windows/README.md#build) covers the native Windows program.

Use Python 3.11 or newer, JDK 17, [Android SDK](https://developer.android.com/studio) Platform 35, Build Tools 35.0.0 and [Apktool 3.0.3](https://github.com/iBotPeaches/Apktool/releases/tag/v3.0.3). Run the commands from the repository root in PowerShell.

The builder accepts a local copy of the 1.13.5 offline base documented by [GooglyBlox](https://archive.notaspider.dev/details/rollercoaster-tycoon-4-mobile-offline). Expected SHA-256 is `3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915`. The stock 71.8 MB APK lacks the offline adapter and expansion data. Use a copy you are authorized to use.

```powershell
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
$tools = "$sdk\build-tools\35.0.0"
$android = "$sdk\platforms\android-35\android.jar"
py -3 build.py "D:\Input\RCT4Mobile-1.13.5-unlimited.apk" --apktool "D:\Tools\apktool_3.0.3.jar" --tools $tools --android-jar $android
py -3 build.py "D:\Input\RCT4Mobile-1.13.5-unlimited.apk" --apktool "D:\Tools\apktool_3.0.3.jar" --tools $tools --android-jar $android --modern
```

The first command creates `build/Park-Local.apk`. The second creates `build/RCT4-Offline.apk` with Android music playback, native sound effects and a check for empty water draws. Run the command for your desired variant. Keep `.private` backed up securely for subsequent local updates. The default selects the standard economy. The optional `--unlimited` flag selects the input's sandbox variant and skips offline earnings. Store changes apply to both variants.

### Emulator troubleshooting

Some ARM emulators fail during OpenAL startup with `Invalid audio buffer size`. For an experimental silent build, add `--silent` to the same build command. The result is `build/Park-Local-Silent.apk`. It selects the OpenAL null output driver and skips the separate OpenSL ES ambient music player. The regular build leaves audio unchanged. Both variants share the same package and signing key. Install only one at a time.

If the modern profile fails on an older emulator, use `--silent --no-water` alone to produce `build/Park-Local-Silent-NoWater.apk`. This diagnostic variant skips the engine's water batch draw call. Water surfaces may be invisible. The default APK retains water rendering. Neither option changes CPU architecture.

### How the server works

- [OfflineServer.java](src/OfflineServer.java) starts the loopback listener and dispatches asset and game requests. The health endpoint is `/health`. It reports the app package, save presence, starter image and atlas pair count, elapsed seconds and earnings on the last launch.
- [OfflineProgress.java](src/OfflineProgress.java) records the balance and clock in a single local preferences commit, then updates the server copies. An interrupted copy can be retried without awarding the same interval twice.
- [ParkHttp.java](src/ParkHttp.java) reads query parameters and form submissions, limits request sizes and returns JSON.
- [build.py](build.py) replaces the local HTTP implementation, skips legacy AppsFlyer and Crashlytics startup calls, disables analytics callbacks in the event tracker, rebuilds the APK and verifies its signature. Other third-party SDKs remain present. Use airplane mode for offline tests.
- The local input supplies the protocol handlers, asset reader, storage adapter, client redirect and expansion data. The [stubs](stubs/) declare compile-time interfaces only.
- Other apps on the same device may reach the loopback port. Do not expose it to the internet.

### Optional private server

The in-app server handles offline gameplay without a hosting account. [Private park snapshots](cloud/README.md) describes a separate, optional Cloudflare Workers API for saving a copy of one park. It runs only when you deploy it. The PC tool transfers data manually. The Android game has no cloud dependency.

## Debugger

Use Python 3.11+, Pillow, Node.js 24 and JDK 17. To include the Java economy tests, supply a local [org.json 20240303 JAR](https://repo.maven.apache.org/maven2/org/json/json/20240303/json-20240303.jar) with `--json-jar`. The first run checks the HTTP parser, economy, Python suite, Worker, chart, APK contents and signature. The second adds Android diagnostics. Start the game first and replace SERIAL with its ADB ID.

```powershell
py -3 -m pip install Pillow
$apk = "build/RCT4-Offline.apk"
py -3 debug.py --apk $apk --tools $tools --json-jar "D:\Tools\json-20240303.jar"
adb devices
py -3 debug.py --apk $apk --tools $tools --serial SERIAL --capture
```

Use `--armbat` when the game runs inside Armbat. Add `--device-only` for a quick check between edits. This skips the host build and test suite. It checks the current guest's audio tracks, music start, Android response logs, graphics errors and park data. Startup timings show individual work durations and elapsed time since the server started. These intervals overlap. A mixer sample alone cannot confirm audible playback.

```powershell
py -3 debug.py --serial SERIAL --armbat --device-only --capture
```

Guest mode checks the guest process and the game server identity before capturing the foreground guest activity. Android 17 can leave a default route through `dummy0` in airplane mode. The debugger ignores that interface and flags external default routes. When Android shows a response warning over the game, capture mode reports it and skips the screenshot. The debugger now recognizes native crashes from a fatal signal line even if Android shortens the process name and omits the full crash report. Check the timestamp because the crash buffer can include earlier runs. The starter cache check counts nonempty primary image and atlas pairs. Inspect the screen for missing textures even when all four are present.

The debugger also reports PNG decoding errors for the running Armbat guest. Color profile warnings are excluded. The debugger checks the ABI, radios, routing, game process, local server, park data and recent game crashes. It compares building positions, rotations, coaster rails, level, XP, tickets and coins. The report checks whether each coaster forms a single closed loop and flags saved maintenance states. Confirm train movement and guest boarding on screen. It writes `index.html` and `report.json` under `build/diagnostics/`. The optional `--capture` saves local screenshots when the game has focus. Notifications may be visible. Inspect the report before sharing. No screenshots, logs or saves are uploaded.

For a restart test, run `py -3 backup.py export --serial SERIAL` after the game saves. Close the game completely, wait a few minutes in airplane mode and open the same park again. Supply the exact path printed by the export command. Compare before playing or collecting anything. The expected balance is the exported balance plus the last cold launch's reported earnings. A different amount triggers a warning.

```powershell
py -3 debug.py --serial SERIAL --apk $apk --tools $tools --baseline backups/park-EXAMPLE.json --capture
```

### Inspect a saved park

The debugger counts distinct water tiles and compares their coordinates across saves. Check the ripples in the game itself. A save can verify the layout but cannot show that the renderer or speakers work.

Use two local exports to compare a restart without a connected device. The example assumes the local server reported a credit of 11 coins for that restart. Omit `--expected-credit` for a comparison with no expected change in coins.

```powershell
py -3 debug.py --snapshot backups/park-AFTER.json --baseline backups/park-BEFORE.json --expected-credit 11
```

A single `--snapshot` shows the road groups, isolated cells, queue centers, queue pieces and ticket booths. A disconnected path can be intentional. Watch guests in the game to verify access.

For a more detailed route check, pass one or more exports from the same park in time order. The optional base supplies ride footprint data. The report follows the queue from its banner to the entrance and checks whether the exit serves the same ride and touches a reachable road.

```powershell
py -3 paths.py backups/park-BEFORE.json backups/park-AFTER.json --base $base
```

To test an unlock, make a **private test copy** one XP below the selected level. This writes a separate file under `build/fixtures` and leaves the original export untouched. Use it only in a disposable emulator. A test copy does not show how long normal progression takes.

```powershell
py -3 level_fixture.py backups/park-EXAMPLE.json --next-level 8
```

To check one level reward, export twice in the same session. Start one XP below the threshold with no purchase or timed promotion history. Place and finish one 30-coin bush, claim the level reward and wait for autosave. Avoid collecting income or restarting between exports. This comparison checks for five XP, a net gain of 470 coins and 15 tickets, and no new promotion or purchase.

```powershell
py -3 level_fixture.py backups/BEFORE.json --next-level 84 --after-bush backups/AFTER.json
```

### Check the first Ferris wheel

Use the [wheel debugger](debug_wheel.py) with five private exports from a fresh standard park. Leave the park open for visitors. Use `py -3 backup.py export --serial SERIAL` after each autosave and keep the files in order. Avoid other purchases, ticket shortcuts and income collection.

| Export | Action | Coins in the Android 17 test | XP | Tickets |
| --- | --- | ---: | ---: | ---: |
| Start | Open the new park | 100,000 | 0 | 1,000 |
| Building | Spend 5,000 coins on a Ferris wheel and close the game during construction | 95,000 | 0 | 1,000 |
| Ready | Reopen after the 50-second timer and leave the green check untouched | 95,073 | 0 | 1,000 |
| Claimed | Tap the check, accept the level 2 reward and save before closing | 95,573 | 90 | 1,015 |
| Reopened | Restart a second time and let the park save | 95,669 | 90 | 1,015 |

After each restart, run `py -3 debug.py --serial SERIAL --device-only --armbat`. Record the seconds from **Last cold launch**. Omit `--armbat` for a direct installation. Substitute your own file paths and both elapsed times below.

```powershell
py -3 debug_wheel.py start.json building.json ready.json claimed.json reopened.json --away 69 51
```

The check calculates earnings separately for the booth, hostel and ice cream stand. The second interval includes the finished wheel. It checks the construction state, object positions, pond, XP, tickets, coins and recorded purchases and timed offers. It prints a summary and leaves the exports unchanged. It cannot establish whether guests boarded the ride.

### Check a batch of saves or the economy

```powershell
py -3 debug.py --archive backups
py -3 audit_progression.py path/to/rct.xml --json-jar path/to/json.jar --base $base --apk $apk
```

The first command inspects local park exports without a running emulator. Multiple snapshots can belong to the same park. The second uses a private Android preferences copy and a JDK. It applies the Java rules twice, compares the building prices with the Python model, checks scenario requirements and verifies store changes in the APK. Keep preferences, APKs, captures and saves private. Missing scenario targets are reported separately from policy errors.

To compare the actual server response with the 50 expected scenarios, open the park and append `--serial emulator-5586 --adb path/to/adb` to the audit command. Use the serial from `adb devices`. The check reads the configuration without saving the response.

For a visual regression check, install Pillow and run `py -3 check_labels.py park.png shop.png`. Supply undimmed 1080 × 1920 emulator screenshots with the default letterboxed HUD and a two- or three-digit balance in thousands. The check looks for missing white strokes in the coin and XP fields. Inspect the actual numbers and shop labels manually.

Use `--samples 3 --interval 15` to repeat checks with a 15-second pause between samples. Without an explicit baseline the first successful sample becomes the reference. A change triggers a warning so that normal gameplay can be distinguished from unexpected data loss. Skipped gameplay checks require visual confirmation. A failed check sets exit code 1. The debugger never installs, stops or edits the game.

## Test the server independently

Use a separate Android emulator without the game installed. The smoke test changes the test park name and play time, restarts the diagnostics app and checks those fields and building data. Replace SERIAL with the emulator ID.

```powershell
py -3 probe.py --tools $tools --android-jar $android
adb -s SERIAL install -r build/Server-Test.apk
py -3 tests/smoke.py --serial SERIAL
adb -s SERIAL shell am force-stop dev.park.localtest
```

The HTTP parser and browser controls can also be tested without game data.

```powershell
javac -d build/test src/ParkHttp.java tests/ParkHttpTest.java
java -ea -cp build/test com.atari.mobile.rct4m.ParkHttpTest
py -3 -m pip install Pillow
py -3 -m unittest discover -s tests
py -3 scripts/progress.py --check
```

## Optional browser controls

This experimental feature requires a dedicated PC emulator **already running a playable park**. It uses unencrypted HTTP. Use a trusted private network and a clean emulator with no personal accounts or notifications. Keep the session link private and never forward the port to the internet.

```powershell
py -3 remote/play.py --serial emulator-5554 --bind 192.168.1.10
```

Replace the example serial and IP with the emulator ID and PC's private address. Open the complete session link printed in the terminal on a phone connected to the same Wi-Fi. Rotate to landscape and tap **Start**. The server checks the session key and the foreground window before each request. Tap and single-finger swipe input are sent on release. Frame rate is limited. Audio and multitouch are unavailable. Press Ctrl+C to stop. End-to-end gameplay through this interface remains unverified.

On a portrait Android emulator running the game in landscape at rotation 1, add `--emulator-mouse` to send gestures through the emulator console. This avoids starting Android's input command for every tap. The option rejects other rotations. The browser waits for each gesture to finish before accepting another. Use the default mode for other displays.

## Credits

RollerCoaster Tycoon 4 Mobile is a game by Atari and On5. This unofficial project depends on the offline base by GooglyBlox. Game packages, expansion files, decompiled game sources and signing keys are excluded from the repository.
