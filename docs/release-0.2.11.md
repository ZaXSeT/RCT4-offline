# RCT4 Offline 0.2.11

New buildings can be dragged into place. This release also adds the first Windows preview, a native program that needs no Android emulator.

## Which file

- **RCT4-Offline-Installer.apk** runs on Android. It makes `RCT4-Offline.apk` from your own copy of the game.
- **RCT4-Offline-Windows.exe** runs on 64-bit Windows 10 or newer. It plays the `RCT4-Offline.apk` that the installer made.

Neither file contains the game. You need your own compatible 1.13.5 unlimited offline base (206,846,769 bytes).

## Install or update on Android

1. Back up your park. Download **RCT4-Offline-Installer.apk**. Keep the existing installer and its data when updating so it can reuse its signing key.
2. Choose your offline base and save the generated APK. The installer contains 30 patch records.
3. Follow the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md). Use airplane mode with Wi-Fi off while playing. The game retains legacy SDKs.

## Play on Windows

1. Make `RCT4-Offline.apk` with the Android installer and copy it to your PC.
2. Start **RCT4-Offline-Windows.exe** and choose that APK.
3. Answer **Yes** to pack the program and your game into one private EXE, or **No** to keep them separate. Do not share the packed EXE because it contains the game.

The program is not code-signed, so Windows may warn before the first start. Compare the checksum below. The [Windows guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/windows/README.md) covers controls, saves and limits.

## Changes

- **Placing buildings.** Drag a new ride, shop or coaster station to free land before confirming. The engine only allowed this after the tutorial, which offline parks never finish.
- **Coaster menu.** The **Cars** button is gone. The offline configuration has no car colors and the game closed when that panel opened.
- **Windows preview.** The program plays the same game with the same prices, rewards and offline income. It uses about 50 MB of memory while playing and opens no network port.

## Android verification

Tests ran on an Android 17 emulator with Armbat 0.2.2 in airplane mode.

- The 0.2.10 to 0.2.11 update kept the signing key. All 1,708 exported entries matched the PC build.
- A level 2 park kept its 36 objects and 12 water tiles. A 52-hour break paid 4,075 coins once.
- A Roundabout was dragged to free land, built and claimed. Level 3 paid 500 coins and 15 tickets. A restart kept all 37 objects and paid 46 coins for 22 seconds.
- With the matching PC build, a new coaster with 12 track pieces was dragged, saved and built. It survived a restart.

## Windows verification

Tests ran on one Windows 11 PC with an NVIDIA graphics card.

- The program opened a new park with an APK exported by installer 0.2.11. A restart paid 26 coins for 24 seconds.
- 5,898 random clicks, drags, zooms and back keys in 25 minutes caused no crash. The window was minimized for about six of those minutes.
- Microsoft Defender found no threats in the program.

## Known limits

- **Android.** Armbat can show response warnings and may close with a graphics error. The PC build closed once this way while loading and worked on the next start. Direct game installation still requires ARM32. Physical phones and later Android releases need testing.
- **Windows.** Other PCs, Windows 10 and AMD or Intel graphics are untested. Windows and Android parks stay separate.
- Both files keep the [experimental missions](https://github.com/ZaXSeT/RCT4-offline/blob/main/preview/README.md) disabled. They include no saved parks, game APK or expansion.

## Download check

| File | Size | SHA-256 |
| --- | --- | --- |
| RCT4-Offline-Installer.apk | 1,315,278 bytes | `881c4952d1f930320d66e95aed2a9009323e58f76e1fc21fbe2d218fcadf7fc2` |
| RCT4-Offline-Windows.exe | 1,318,400 bytes | `5a2e2bc1c639aa7bdee69dfc435930bd22d8864e37871d2fade6468aff075a8f` |
