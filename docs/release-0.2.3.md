# RCT4 Offline Installer 0.2.3

This Android preview restores park music, sound effects and animated water. The installer builds the game locally from your own compatible **1.13.5 unlimited offline base** (206,846,769 bytes). The stock store APK lacks the expansion data.

## How to update

Back up your park. Install this preview over your existing installer, select the original base again and save the new game APK. Keep the same installer data and signing key. See the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md).

## What changed

- The game loops one bundled track using Android playback. The original effects mixer remains active. Settings has separate Music and Sounds controls and no music purchase panel.
- The water renderer skips empty batches. New parks start with a 12-tile pond. Updates preserve existing terrain.
- Tap water to add tiles or sell one. Find **Water** at the end of **Build → Decorations → All**. Tiles list a price of 10 coins and sell for five. A new pond may appear before its first tile reaches the save. Use **Add Water**, add an adjacent tile, select **Done** and wait for the autosave.
- The debugger compares water coordinates across snapshots. The previous balance changes remain in effect.

## Verification and limits

An Android 17 API 37 emulator used Armbat 0.2.2 in airplane mode. A fixed-camera comparison showed water changing while the grass remained still. Audio recordings contained game output at 44.1 kHz, including effects with music muted. A cold start kept 14 tiles in two ponds, all 34 objects and 1,000 tickets. The park earned 16 coins over 24 seconds away.

The installer runs on Android 8 or later. The game is still ARM32. A 64-bit-only phone needs a compatible runtime. Armbat occasionally showed a response warning during testing. Physical phones, guest boarding and late-game progression remain unverified.

## Download check

The installer is 1,302,990 bytes. Its SHA-256 is `9863552f4111125acf6b4d34808dd0657b012154ac052221094c35f326b1b276`.
