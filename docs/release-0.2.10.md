# RCT4 Offline Installer 0.2.10

This update pays offline income after the game closes while a park is loading.

## Install or update

1. Back up your park. Download **RCT4-Offline-Installer.apk**. Keep the existing installer and its data when updating so it can reuse its signing key.
2. Choose your own compatible 1.13.5 unlimited offline base (206,846,769 bytes). Save the generated APK. The installer contains 30 patch records. It requires the game and expansion from your base.
3. Follow the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md). Use airplane mode with Wi-Fi off while playing. The game retains legacy SDKs.

## Changes

- **Offline income.** The game saves a blank park ID for a few seconds while it loads. If it closed in that window, 0.2.9 skipped the next payout. The game now reads the ID from the save file when exactly one park exists.
- **Building graphics.** Before using a repaired archive, the game checks that each image has a matching layout file. It can also restore a missing first layout file from the same archive.

## Android verification

Tests ran on an Android 17 emulator with Armbat 0.2.2 in airplane mode.

- The 0.2.9 to 0.2.10 update kept the signing key. All 1,708 exported entries matched the PC build.
- A level 2 park from 0.2.9 kept its 36 objects, 12 water tiles, 90 XP and 1,015 tickets. A 35-hour break paid 4,075 coins once.
- The exported game was closed while the ID was blank. The next launch paid 70 coins for 38 seconds away. The same test with the 0.2.9 payout code paid nothing.
- A first launch without a save opened a new park with 100,000 coins and 35 objects. A restart paid 34 coins for 33 seconds.

## Known limits

Armbat can show response warnings and may close with a graphics error. Neither happened in these tests. Direct game installation still requires ARM32. Physical phones and later Android releases need testing. The public installer keeps the [experimental missions](https://github.com/ZaXSeT/RCT4-offline/blob/main/preview/README.md) disabled. It includes no saved parks, game APK or expansion.

## Download check

The installer is 1,315,278 bytes. Its SHA-256 is `3835a8e73744e17fe2b25c885d692647da787fc44d16c6b3537dd0b108de2349`.
