# RCT4 Offline 0.2.12

The empty Goals window now has 25 goals. Two places where the game closed itself are fixed.

## Which file

- **RCT4-Offline-Installer.apk** runs on Android. It makes `RCT4-Offline.apk` from your own copy of the game.
- **RCT4-Offline-Windows.exe** runs on 64-bit Windows 10 or newer. It plays the `RCT4-Offline.apk` that the installer made.

Neither file contains the game. You need your own compatible 1.13.5 unlimited offline base (206,846,769 bytes).

## Install or update on Android

1. Back up your park. Download **RCT4-Offline-Installer.apk**. Install it over the old installer. Do not uninstall the old one because it holds your signing key.
2. Choose your offline base and save the generated APK. The installer contains 30 patch records.
3. Follow the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md). Use airplane mode with Wi-Fi off while playing. The game retains legacy SDKs.

## Update on Windows

1. Make a new `RCT4-Offline.apk` with this installer and copy it to your PC. The goals and both fixes are in that APK.
2. Start the new **RCT4-Offline-Windows.exe** and choose the new APK. Your park in `Saved Games\RCT4 Offline` stays.
3. If you play a packed EXE, answer **Yes** to pack it again. Do not share the packed EXE because it contains the game.

The program is not code-signed, so Windows may warn before the first start. Compare the checksum below. The [Windows guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/windows/README.md) covers controls, saves and limits.

## Changes

- **Goals.** Three goals are active at a time and pay 300 to 5,000 coins plus some XP. For a building goal, **GO!** opens the matching shop page. The original list came from the online service and is lost, so [all goals and rewards](https://github.com/ZaXSeT/RCT4-offline#goals) are new.
- **Food type.** The game closed when you tapped **Food type** on a food stand. The panel now opens and changes the stand.
- **Coaster shop.** After you had built a coaster, the game closed when you opened a material tab such as **Steel**. All tabs now open.
- **Windows.** Finishing a mission of the separate [mission preview](https://github.com/ZaXSeT/RCT4-offline/blob/main/preview/README.md) no longer closes the program.

## Android verification

Tests ran on an Android 17 emulator with Armbat 0.2.2 in airplane mode.

- The 0.2.11 to 0.2.12 update kept the signing key. All 1,708 exported entries matched the PC build.
- An existing level 2 park showed the first three goals. A new Roundabout completed one. Its 500 coins arrived once although the game was stopped before **Claim reward!** was tapped.
- **Food type** and the **Steel** tab opened. Version 0.2.11 closed in both places.
- A first launch without a save opened a new park with 35 objects and three goals. A restart paid 23 coins for 23 seconds.

## Windows verification

Tests ran on one Windows 11 PC with an NVIDIA graphics card.

- The program opened a new park with an APK exported by this installer and showed three goals. A restart paid 13 coins for 12 seconds.
- All five kinds of goals were completed and paid once. A forced stop right after a payment did not repeat it.
- 5,943 random clicks, drags, zooms and back keys in 25 minutes caused no crash.
- Microsoft Defender found no threats in the program.

## Known limits

- **Goals.** The window is empty after the last goal.
- **Android.** Armbat can show **isn't responding** while the game loads. Choose **Wait**. The prompt returned several times in one session. Later starts of 0.2.11 and 0.2.12 in the same emulator showed none. Armbat may also close with a graphics error. Direct game installation still requires ARM32. Physical phones and later Android releases need testing.
- **Windows.** Other PCs, Windows 10 and AMD or Intel graphics are untested. Windows and Android parks stay separate.
- Both files keep the experimental missions disabled. They include no saved parks, game APK or expansion.

## Download check

| File | Size | SHA-256 |
| --- | --- | --- |
| RCT4-Offline-Installer.apk | 1,319,374 bytes | `cd717c9e69cfd43d4881a73ac59472072d176931b9312d19ee243d7815a55838` |
| RCT4-Offline-Windows.exe | 1,328,128 bytes | `f95cf2ad6b573255b5b8e4863f89bc0dd63f6111523da0e467cea08b0304a810` |
