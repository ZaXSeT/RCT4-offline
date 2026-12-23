# RCT4 Offline Installer 0.2.1

This preview fixes missing starter textures on Android. The download contains the installer and 27 patch records. You need your own compatible offline base to build the game.

## Install or update

1. Download **RCT4-Offline-Installer.apk**. If you already have 0.2.0, install this over it to retain the device signing key. Back up your park before changing installations.
2. On Android 8 or later, select your authorized **1.13.5 offline base, unlimited edition** (206,846,769 bytes). The original store APK lacks the offline data.
3. Tap **Save RCT4-Offline.apk** and select a local folder. Open the new output on a device with ARM32 support or import it into a compatible runtime. No PC, ZIP extraction or external server is required.

The input SHA-256 is `3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915`. The checksum download below covers the installer.

## Changes

- Both game ZIP readers now close the archive as soon as extraction ends. The Android 17 emulator opened a park in a fresh Armbat profile on the first attempt in airplane mode. Earlier builds had exited during extraction.
- The game recreates absent starter archives from local building sheets. On an Android 17 emulator running Armbat 0.2.2, the patch rebuilt 39 files and restored the roads, hostel, gift shop and ice cream stand. All 34 objects survived and the balance increased by 92 coins.
- The installer separates cached builds by version. The update retained the signing key. The offline export matched all 1,708 payload entries of the desktop build.
- The PC debugger now checks the Armbat guest process, foreground activity, starter textures and crash log. Use `--armbat` with `--serial`.
- The new park spent 1,500 coins on a Roundabout and closed during construction. After a restart, 35 objects matched and 31 seconds earned 19 coins. Claiming completion raised the park to level 2 with 30 XP and 1,005 tickets. Income is calculated on cold launch, up to eight hours and each building's capacity.

## Known limits

- First extraction can be slow. If Armbat exits during extraction, reopen the game to let it continue. Keep saves and app data intact. A copy of the Armbat folder alone may conflict with retained runtime preferences.
- The engine still needs ARM32 support or translation. Armbat requests broad file access. Use an isolated test profile. Physical phones and future Android versions remain unverified.
- Sound and water rendering are disabled. Social features and the old cloud service are unavailable. Billing is disconnected and building prices use coins. Full campaign balance and unlocks need more playtesting.

[Phone setup](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md) · [Test results](https://github.com/ZaXSeT/RCT4-offline#test-results) · [Roadmap](https://github.com/ZaXSeT/RCT4-offline/blob/main/ROADMAP.md)
