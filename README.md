# RCT4 Offline 

An experimental local server for RollerCoaster Tycoon 4 Mobile 1.13.5 on Android. It runs inside the app at `127.0.0.1:8192` and stores park data on the device.

**The server passed an offline save test on Android 17. Full gameplay is still unverified.** The game engine requires 32-bit ARM support.

[Roadmap](ROADMAP.md) · [Progress tracker](https://github.com/ZaXSeT/RCT4-offline/issues/1) · [Build instructions](#build-on-windows) · [Test results](#test-results)

## Status

[![Progress by milestone, including the current Android compatibility limits](docs/progress.svg)](ROADMAP.md)

Each bar measures completed checks in its own section. A partial check counts as half. The [source data](docs/status.json) and [chart generator](scripts/progress.py) are available in this repository.

## Test results

| Environment | Observed result |
| --- | --- |
| Android 17, API 37, isolated server test | In airplane mode, the test app unpacked 92 asset packs. Registration, login, configuration, world map, save and load requests returned data. The test park name, play time and a count of 41 building entries survived a forced restart. |
| Android 17, 64-bit-only emulator | The game APK failed to install with `INSTALL_FAILED_NO_MATCHING_ABIS`. |
| Android 11, x86 and x86_64 emulators | The game installed and the server started. The native engine crashed in `libndk_translation.so`. |
| Android 7.1.1, ARM32 software emulator | The regular build hit an invalid audio buffer size. The silent build reached park selection. Both choices stalled during loading. A crash trace showed an uninitialized Fabric analytics call. The builder now disables those callbacks. |
| Physical Android devices | Direct play requires a compatible ARM runtime. Testing is pending. |

## Try a local build

1. Use a test device without an existing RCT4M installation. A different signing key can prevent updates. Back up existing parks before making any changes. Uninstalling the app can erase local saves.
2. Copy one APK from the local build folder to the device and open it. Use **Park-Local.apk** for normal audio or **Park-Local-Silent.apk** for the ARM32 emulator test. Each includes the expansion data. No ZIP archive, separate OBB download or external server is needed. **Server-Test.apk** is a separate diagnostics app. Close it before starting the game because both apps use port 8192.
3. Enable airplane mode, turn off Wi-Fi and start the game. Allow time for the first extraction. The server starts automatically.
4. Once the park opens, place a ride, connect a path and collect income. Close the game and open it again offline. Check that the same park and changes are present.

Old Atari cloud saves are unavailable. The community base has known limitations with goals, daily rewards, social features and some world map slots.

### Check a device

With USB debugging enabled on a test device, replace SERIAL with its ID from the first command.

```powershell
adb devices
py -3 check_device.py -s SERIAL
```

Look for `armeabi` or `armeabi-v7a` before testing installation. A phone that supports only `arm64-v8a` cannot load this engine directly. Raising the target SDK leaves the machine code unchanged. See [Android's 64-bit guidance](https://developer.android.com/google/play/requirements/64-bit).

One experimental option is a [virtual Android environment with 32-bit app support](https://www.vphoneos.com/help/android/32bit-android/). Select Mixed or ARM32, import the APK into the guest and test with networking disabled. RCT4M compatibility and offline availability inside that environment remain unverified. Use a clean test profile without personal accounts.

## Build on Windows

Use Python 3.11 or newer, JDK 17, [Android SDK](https://developer.android.com/studio) Platform 35, Build Tools 35.0.0 and [Apktool 3.0.3](https://github.com/iBotPeaches/Apktool/releases/tag/v3.0.3). Run the commands from the repository root in PowerShell.

The builder accepts a local copy of the 1.13.5 offline base documented by [GooglyBlox](https://archive.notaspider.dev/details/rollercoaster-tycoon-4-mobile-offline). Expected SHA-256 is `3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915`. The stock 71.8 MB APK lacks the offline adapter and expansion data. Use a copy you are authorized to use.

```powershell
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
$tools = "$sdk\build-tools\35.0.0"
$android = "$sdk\platforms\android-35\android.jar"
py -3 build.py "D:\Input\RCT4Mobile-1.13.5-unlimited.apk" --apktool "D:\Tools\apktool_3.0.3.jar" --tools $tools --android-jar $android
```

The signed output is `build/Park-Local.apk`. Keep `.private` backed up securely for subsequent local updates. The default selects the community base's standard variant. Starting balances, progression and store behavior may differ from the original service. The optional `--unlimited` flag preserves the input's sandbox variant. Removing the store and balancing standard play are [planned work](ROADMAP.md#4-remove-microtransactions).

### Audio troubleshooting

Some ARM emulators fail during OpenAL startup with `Invalid audio buffer size`. For an experimental silent build, add `--silent` to the same build command. The result is `build/Park-Local-Silent.apk`. It requests the OpenAL null output driver through an app-local configuration file. The regular build leaves audio unchanged. Both variants share the same package and signing key. Install only one at a time.

### How the server works

- [OfflineServer.java](src/OfflineServer.java) starts the loopback listener and dispatches asset and game requests. The health endpoint is `/health`. The replacement server exposes no remote debug route.
- [ParkHttp.java](src/ParkHttp.java) reads query parameters and form submissions, limits request sizes and returns JSON.
- [build.py](build.py) replaces the local HTTP implementation, skips legacy AppsFlyer and Crashlytics startup calls, disables analytics callbacks in the event tracker, rebuilds the APK and verifies its signature. Other third-party SDKs remain present. Use airplane mode for offline tests.
- The local input supplies the protocol handlers, asset reader, storage adapter, client redirect and expansion data. The [stubs](stubs/) declare compile-time interfaces only.
- Other apps on the same device may reach the loopback port. Do not expose it to the internet.

## Test the server independently

Use a dedicated test emulator. The smoke test changes the test park name and restarts the diagnostics app. Close the game first. Replace SERIAL with the emulator ID.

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

## Credits

RollerCoaster Tycoon 4 Mobile is a game by Atari and On5. This unofficial project depends on the offline base by GooglyBlox. Game packages, expansion files, decompiled game sources and signing keys are excluded from the repository.
