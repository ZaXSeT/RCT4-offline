# RCT4 Offline 

An experimental local server for RollerCoaster Tycoon 4 Mobile 1.13.5 on Android. It runs inside the app at `127.0.0.1:8192` and stores park data on the device.

**Offline earnings work on the Android 7.1.1 ARM32 test park.** After an update and a cold launch, the park earned 590 coins in 36 minutes and 3 seconds. The tested build disables sound and water rendering. On Android 17 only the isolated server passed. The game still requires a compatible ARM32 runtime.

[Roadmap](ROADMAP.md) · [Progress tracker](https://github.com/ZaXSeT/RCT4-offline/issues/1) · [Offline earnings](#offline-earnings) · [Build instructions](#build-on-windows) · [Debugger](#debugger) · [Private backups](cloud/README.md)

## Status

[![Progress by milestone, including the current Android compatibility limits](docs/progress.svg)](ROADMAP.md)

Each bar measures completed checks in its own section. A partial check counts as half. The [source data](docs/status.json) and [chart generator](scripts/progress.py) are available in this repository.

## Test results

On a dedicated ARM32 emulator, the standard economy started with 100,000 coins. The test built a Ferris wheel and six road tiles. The park survived a force-stop with 94,750 coins. The ride still showed a wrench icon. Guest use, custom coaster operation and a clean first launch with this exact variant need further testing.

The APK update kept all 41 object types, positions and rotations, level 3, 108 XP and 1,000 tickets. The balance increased from 94,750 to **95,340 coins**. The hostel earned 540 and the ice cream stand reached its 50-coin capacity. The server reported 2,163 seconds since the last save. The game displayed 95K. Airplane mode was enabled, though the debugger detected a virtual IPv6 default route during this first check.

For the next test the virtual radio link was shut down. The debugger confirmed airplane mode, Wi-Fi and mobile data off and no default route. The park spent 70 coins on a custom wooden coaster. After a force-stop and 76 seconds since the last save, the balance rose from **95,270 to 95,320**. All eight rail entries matched. Tapping the wrench put the train back on the track briefly. The original configuration caused frequent breakdowns.

The test build also restored the exported park in an isolated diagnostics app on a second ARM32 emulator. After restarting that app, the saved objects, rail data and player balances matched. See [recovery checks](cloud/README.md#test-a-restore-locally) for the timestamp exceptions and limits.

The third run started a 180-second Octopus Ride build, closed the game during construction and installed a same-key update. On launch, the debugger confirmed 42 building entries, eight rail entries and **90,421 coins**. The 205-second interval earned 101 coins on top of the 90,320 saved balance. The ride showed a green check. Tapping it raised XP from 108 to 198. The next export confirmed the 90 XP award and the claimed flag.

The fourth launch kept 198 XP and earned **682 coins in 331 seconds**. The balance reached 91,103. The repaired Ferris wheel and the new Octopus Ride earned 275 each, the hostel earned 82 and the stand earned 50. The custom track and all 42 object positions still matched the previous save.

| Environment | Observed result |
| --- | --- |
| Android 7.1.1 ARM32, API 25, Google APIs, SwiftShader indirect | `Park-Local-Silent-NoWater.apk` passed park entry, touch controls, construction, leveling and one offline restart. The emulator ran slowly. A Google Play Games installation prompt could be dismissed. |
| Android 17, API 37, isolated server test | In airplane mode, the test app unpacked 92 asset packs. Registration, login, configuration, world map, save and load requests returned data. The test park name, play time and a count of 41 building entries survived a forced restart. |
| Android 17, 64-bit-only emulator | The game APK failed to install with `INSTALL_FAILED_NO_MATCHING_ABIS`. |
| Android 11, x86 and x86_64 emulators | The game installed and the server started. The native engine crashed in `libndk_translation.so`. |
| Android 7.1.1, ARM32 software emulator | The silent build reached park selection. After disabling the legacy Fabric callbacks, the game reached the map renderer. The emulator crashed inside `libGLESv2_enc.so` during `WaterBatch::Render`. The alternative guest renderer could not initialize the framebuffer. |
| Physical Android devices | Direct play requires a compatible ARM runtime. Testing is pending. |

## Offline earnings

The standard build credits the active park when the game starts in a new process. Android can stop the game completely. The calculation needs no network, background service or hosting account. Switching apps briefly may keep the process alive and will not trigger a new payout.

The [income rules](src/ParkRules.java) count up to **eight hours** from the latest saved timestamp or previous payout. Each eligible building earns whole coins at its configured rate up to its capacity. The park must be open. Buildings under construction, upgrading, broken or missing a positive capacity earn nothing. A missing save, first launch or clock rollback cannot produce a payout. Keep automatic time enabled.

| Example from the test park | Coins per minute | Capacity | After 15 minutes | After 8 hours |
| --- | ---: | ---: | ---: | ---: |
| Hostel | 15 | 1,000 | 225 | 1,000 |
| Ice cream stand | 25 | 50 | 50 | 50 |
| Total | 40 | 1,050 | 275 | 1,050 |

These examples assume both buildings were operating the entire time. Time since the last save can include unsaved time before closing. The calculation uses base rates and excludes demand, bonuses and running costs. Construction uses wall-clock time separately from the earnings cap. Reopen the park and use the game's finish button to collect XP.

### Playing without purchases

The builder disables Google and Amazon purchase calls, removes the community purchase adapter and disconnects rewarded ad entry points. In the test park the Resources and Promotion tiles disappeared. Attractions and Coasters remained usable. The plus buttons by the balances were still visible. Some third-party SDKs remain in the APK. A complete check of every screen and unlock is still pending.

The first balance pass converts each ticket in a building price to **250 coins** on top of its original coin price. Level rewards after level one grant at least five tickets in the configuration. Existing ticket balances are kept. These are experimental settings for playtesting. Other ticket costs, including shortcuts, need individual checks.

For attractions and coasters without a configured maintenance interval, the build supplies a four-hour initial interval and a one-hour minimum. Tap the wrench to repair an existing broken ride. The game keeps historical breakdown timestamps, so offline earnings resume only after a later repair and an active state. The wooden coaster uses separate material settings. After repair, the train ran and its saved maintenance interval changed from one second to 3,600 seconds. Sustained operation with guests still needs testing.

## Try a local build

1. Use a test device without an existing RCT4M installation. A different signing key can prevent updates. Back up existing parks before making any changes. Uninstalling the app can erase local saves.
2. Copy one APK from the local build folder to the device and open it. Use **Park-Local-Silent-NoWater.apk** to reproduce the ARM32 test. **Park-Local.apk** retains sound and water but has not passed the park test. Each includes the expansion data. No ZIP archive, separate OBB download or external server is needed. **Server-Test.apk** is a separate diagnostics app. Close it before starting the game because both apps use port 8192.
3. Enable airplane mode, turn off Wi-Fi and start the game. Allow time for the first extraction. The server starts automatically.
4. The test used **Keep park** when prompted and **Cancel** on the Google Play Games prompt. Allow placeholders to finish loading. Use **Build**, then **Attractions**. Pan to open land before selecting a ride. Confirm when the placement button is enabled. Select a road and use **One more** to extend it.
5. Close the game and open it again offline. Check that the same park and changes are present.

Old Atari cloud saves are unavailable. The community base has known limitations with goals, daily rewards, social features and some world map slots.

### Check a device

With USB debugging enabled on a test device, replace SERIAL with its ID from the first command.

```powershell
adb devices
py -3 check_device.py -s SERIAL
```

Look for `armeabi` or `armeabi-v7a` before testing installation. A phone that supports only `arm64-v8a` cannot load this engine directly. Raising the target SDK leaves the machine code unchanged. See [Android's 64-bit guidance](https://developer.android.com/google/play/requirements/64-bit).

### Test on an ARM64-only phone

These two options are **unverified for this game**. Use a clean test profile without personal accounts or sensitive files.

1. On Android 12 or newer with an ARM64 CPU, [Armbat](https://armbat.dev/en/install) accepts legacy `armeabi` games. It requests access to all files. If you trust the runtime, use its **+** button to select `Park-Local-Silent-NoWater.apk` directly. The [runtime requirements](https://f-droid.org/en/packages/dev.armbat/) include OpenGL ES 2.0.
2. An alternative is a [virtual Android environment with 32-bit app support](https://www.vphoneos.com/help/android/32bit-android/). Set up a Mixed or ARM32 guest and install the APK inside it.

After setup, switch the phone to airplane mode and disable Wi-Fi. Start the game from the runtime. Verify a park opens, place a ride, then quit and reopen the same park offline. Record the Android and runtime versions, the APK variant and the last working screen. Armbat stores diagnostic output at `/sdcard/armbat/logs/current.log`. Keep raw logs private.

## Build on Windows

Use Python 3.11 or newer, JDK 17, [Android SDK](https://developer.android.com/studio) Platform 35, Build Tools 35.0.0 and [Apktool 3.0.3](https://github.com/iBotPeaches/Apktool/releases/tag/v3.0.3). Run the commands from the repository root in PowerShell.

The builder accepts a local copy of the 1.13.5 offline base documented by [GooglyBlox](https://archive.notaspider.dev/details/rollercoaster-tycoon-4-mobile-offline). Expected SHA-256 is `3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915`. The stock 71.8 MB APK lacks the offline adapter and expansion data. Use a copy you are authorized to use.

```powershell
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
$tools = "$sdk\build-tools\35.0.0"
$android = "$sdk\platforms\android-35\android.jar"
py -3 build.py "D:\Input\RCT4Mobile-1.13.5-unlimited.apk" --apktool "D:\Tools\apktool_3.0.3.jar" --tools $tools --android-jar $android
py -3 build.py "D:\Input\RCT4Mobile-1.13.5-unlimited.apk" --apktool "D:\Tools\apktool_3.0.3.jar" --tools $tools --android-jar $android --silent --no-water
```

The first command creates `build/Park-Local.apk`. The second creates `build/Park-Local-Silent-NoWater.apk`. Run the command for your desired variant. Keep `.private` backed up securely for subsequent local updates. The default selects the standard economy. The optional `--unlimited` flag selects the input's sandbox variant and skips offline earnings. Store changes apply to both variants.

### Emulator troubleshooting

Some ARM emulators fail during OpenAL startup with `Invalid audio buffer size`. For an experimental silent build, add `--silent` to the same build command. The result is `build/Park-Local-Silent.apk`. It requests the OpenAL null output driver through an app-local configuration file. The regular build leaves audio unchanged. Both variants share the same package and signing key. Install only one at a time.

For the specific water rendering crash above, combine `--silent --no-water` to produce `build/Park-Local-Silent-NoWater.apk`. This diagnostic variant skips the engine's water batch draw call. Water surfaces may be invisible. The default APK retains water rendering. Neither option changes CPU architecture.

### How the server works

- [OfflineServer.java](src/OfflineServer.java) starts the loopback listener and dispatches asset and game requests. The health endpoint is `/health`. It reports the app package, save presence and last launch's elapsed seconds and earnings.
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
$apk = "build/Park-Local-Silent-NoWater.apk"
py -3 debug.py --apk $apk --tools $tools --json-jar "D:\Tools\json-20240303.jar"
adb devices
py -3 debug.py --apk $apk --tools $tools --serial SERIAL --capture
```

The debugger checks the ABI, radios, routing, game process, local server, park data and recent game crashes. It compares building positions, rotations, coaster rails, level, XP, tickets and coins. A moving train and ride condition still need visual checks. It writes `index.html` and `report.json` under `build/diagnostics/`. The optional `--capture` saves local screenshots when the game has focus. Notifications may be visible. Inspect the report before sharing. No screenshots, logs or saves are uploaded.

For a restart test, run `py -3 backup.py export --serial SERIAL` after the game saves. Close the game completely, wait a few minutes in airplane mode and open the same park again. Supply the exact path printed by the export command. Compare before playing or collecting anything. The expected balance is the exported balance plus the last cold launch's reported earnings. A different amount triggers a warning.

```powershell
py -3 debug.py --serial SERIAL --apk $apk --tools $tools --baseline backups/park-EXAMPLE.json --capture
```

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
