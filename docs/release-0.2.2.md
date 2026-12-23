# RCT4 Offline Installer 0.2.2

This preview makes it easier to progress through normal park management. Use the installer to build a private copy from your own compatible offline base. The installer contains 28 patch records. Game data and expansion files stay on your device.

## What changed

- Removed the two green balance shortcuts that opened the empty store. Both balances remain visible. Building catalog prices use coins. Real-money billing and rewarded ad entry points remain disabled.
- Reduced 46 construction timers. The longest configured wait is now 60 seconds. A Roundabout takes 15 seconds and a Ferris wheel takes 50.
- Raised storage on 28 entries. All 33 buildings with a positive income rate now have capacity. Working buildings earn while the app is closed, up to eight hours and their individual caps.
- Increased completion XP on 17 entries. Levels 2–60 now offer at least 500 coins and 15 tickets each. Later XP thresholds rise more slowly. Existing balances carry over.
- Added local recovery tools for a fresh Android emulator, saved park comparisons and checks for disconnected rails and maintenance.

## Install or update

1. [Back up your park](https://github.com/ZaXSeT/RCT4-offline/blob/main/cloud/README.md#export-locally). Update the installer in place on Android 8 or newer. Keep its data to retain the signing key.
2. Choose your own supported 1.13.5 unlimited offline base (206,846,769 bytes). The original store APK lacks expansion data. A previously patched game is also unsuitable as input.
3. Tap **Save RCT4-Offline.apk**. Open the output on an ARM32-compatible device or use a compatible guest runtime. The [installation guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md) covers compatibility and signing.

## Verification and limits

The Android 17 emulator updated from installer 0.2.1 in airplane mode. Its export retained the same signer and matched all 1,708 PC payload entries. Armbat 0.2.2 reloaded a level 2 park with all 42 objects. Both former store targets were inactive. A new Roundabout and Ferris wheel raised the park to level 3. The save confirmed a 500-coin reward and 15 additional tickets. Another 50-second ride took the park to level 4 at 261 XP, with 1,035 tickets and zero purchases.

Some text temporarily disappeared during a level-up in Armbat. It returned after restarting the guest. Sound and water rendering remain off. The full late-game economy, queue access, physical phones and future Android releases still need testing.

Installer SHA-256 is `c877f63ed6e36d0a96b714d780e1583d985988ee516c183518fc30128467a091`.
