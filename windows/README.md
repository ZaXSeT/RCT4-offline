# RCT4 Offline for Windows

A native Windows program that plays your own copy of RCT4 Offline. It needs no Android emulator, no Android files and no internet connection. The program contains no game code, graphics or sound. It reads them from the APK that the [RCT4 Offline installer](../installer/README.md) made from your copy of the game.

**Preview.** It has been tested on one Windows 11 PC with an NVIDIA graphics card. [Download the program](https://github.com/ZaXSeT/RCT4-offline/releases/download/v0.2.11/RCT4-Offline-Windows.exe) or [build it](#build) from this folder. It is not code-signed, so Windows may warn before the first start. The [release notes](../docs/release-0.2.11.md#download-check) list the checksum.

## Play

You need 64-bit Windows 10 or newer, a graphics driver with OpenGL 2.1, about 450 MB of free disk space and `RCT4-Offline.apk` from version 0.2.10 or a local build.

1. Start `RCT4-Offline-Windows.exe` and choose your APK. You can also drop the APK onto the program.
2. Answer **Yes** to write `RCT4 Offline Game.exe`. This single file contains the program and your game. Keep it to yourself because it includes the game. Answer **No** to keep using the APK where it is.
3. The first start prepares the graphics and takes about 15 seconds. Later starts take about two seconds.

| Control | Action |
| --- | --- |
| Left click, drag | Tap, pan the map or move a new building |
| Mouse wheel | Zoom at the pointer |
| Esc | Back or cancel |
| Keyboard | Type in a text field after clicking it |
| F11 or Alt+Enter | Full screen |
| F12 | Save a screenshot in the save folder |

Closing the window saves the park. Minimizing it pauses the game and stops the music.

## Saves

Parks are stored in `Saved Games\RCT4 Offline` in your user folder. The `files` and `shared_prefs` folders use the Android layout. Copy the whole folder to back it up. Windows and Android parks stay separate.

To continue an Android park, make a [private snapshot](../cloud/README.md) with `backup.py` and drop the JSON file onto the program. Your current Windows park moves to an `old-park` folder first.

## Build

Install a current [Rust](https://www.rust-lang.org/tools/install), tested with 1.101, and Python 3.11 or newer. The program uses no third-party crates. Run these commands from the repository root:

```powershell
py -3 windows/build.py --test
py -3 windows/build.py --pack build/RCT4-Offline.apk
```

The first command runs the unit tests and writes `build/RCT4-Offline-Windows.exe`. The second also writes `build/RCT4 Offline Game.exe`. Use `--rust DIR` when Rust lives in its own folder with `cargo` and `rustup` inside.

## How it works

The game engine is a 32-bit ARM library without a Windows version. [The translator](game/src/jit.rs) turns its code into x64 code when it first runs. The engine sees 4 GB of its own address space. Windows commits only the parts in use.

- [libc.rs](game/src/libc.rs), [files.rs](game/src/files.rs), [threads.rs](game/src/threads.rs) and [net.rs](game/src/net.rs) provide the Android C library functions that the engine calls. File access stays inside the save folder.
- [jni.rs](game/src/jni.rs) answers its calls into Java. Billing, ads, analytics and social features do nothing.
- [gl.rs](game/src/gl.rs), [font.rs](game/src/font.rs), [audio.rs](game/src/audio.rs) and [music.rs](game/src/music.rs) draw and play through Windows.
- [dex.rs](game/src/dex.rs) runs the park server classes directly from your APK, so Windows and Android follow the same rules for prices, rewards and offline income. Requests go to the server in memory. The program opens no network port and refuses every other address.
- [native.rs](game/src/native.rs) does the engine's software floating point with the processor. It also makes the engine corrections that [build.py](../build.py) applies to newer Android builds. A new building can be dragged to its place. Three [goals](../README.md#goals) run at once and pay as soon as they are completed. The **Cars** button of a coaster is left out because the offline configuration has no car colors and the engine closed when that panel opened.

## Test results

Tested on 26 December 2026 on Windows 11 with an RTX 4060.

- **New park.** The single EXE started with an empty save folder and reached the park. A Roundabout was dragged to free land, built and claimed. After closing, a restart kept 36 objects, level 2 and 1,015 tickets and paid 84 coins for 64 seconds away.
- **Release file.** The published program opened a new park with an APK exported by the 0.2.11 Android installer. A restart paid 26 coins for 24 seconds away.
- **Android parks.** A level 84 park with 60 objects and 1,125,881 coins opened from a private backup. So did a level 3 park with a wooden coaster.
- **Goals.** In a level 3 park the five kinds of goals were completed: building, building different rides, collecting coins, opening a coaster and raising the park value. Closing the program with the reward message open and stopping it by force right after a payment both left one payout.
- **Shop and food stands.** A Hot Dog Stand was changed into a Coffee Stand and kept its type after a restart. All tabs of the coaster shop opened in a park with a finished coaster. Random input had found a crash in both places.
- **Missions.** The first mission of the preview was finished with three stars. Its prize of 2,000 XP, 16,000 coins and five tickets was paid once. A level 84 park that already had the prize got nothing more.
- **Coaster editor.** A new wooden coaster was started, extended, completed automatically and saved.
- **Memory.** About 50 MB in use while playing after a peak of about 290 MB while loading. The Android emulator used 4.1 GB for the same park. Windows also lists about 650 MB as committed, mostly by the graphics driver.
- **Speed.** 60 frames per second with about 12% of one processor core in a small park.
- **Stability.** 5,898 random clicks, drags, zooms and back keys in 25 minutes without a crash. The window was minimized for about six of those minutes. A second run of 25 minutes with 5,943 actions in a park with goals caused no crash either. Earlier runs found the Cars, **Food type** and coaster shop crashes.
- **Network.** Windows listed no TCP or UDP endpoint for the game.
- **Sound.** The Windows meter showed music output. The volume slider and mute work.
- **Translator.** 42 engine math routines matched the processor on 60,000 inputs each except for eight results. Those come from an old rounding fault in the engine for extremely small numbers. Five hash and checksum routines gave the known results.

## Limits

- Other PCs, AMD and Intel graphics and Windows 10 are untested.
- Sessions longer than half an hour are untested.
- One mission of the [mission preview](../preview/README.md) has been finished on Windows. The other 19 have only been tested on Android. Finishing a mission closes the program in version 0.2.11.
- The goals, the mission fix and the fixes for **Food type** and the coaster shop are not in version 0.2.11. [Build the program](#build) from this folder or wait for the next version.
- When something goes wrong, `log.txt` in the save folder describes it. Read it before sharing because it contains local folder names.
