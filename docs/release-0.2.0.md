# RCT4 Offline Installer 0.2.0

This preview creates a local **RCT4 Offline** game APK from a supported copy you already have. The download contains the installer and binary changes. It does not include the game, expansion files or a signing key.

## Try it

1. Download **RCT4-Offline-Installer.apk** below. No ZIP extraction or PC is required.
2. Open it on Android 8 or later. Select your authorized **1.13.5 offline base, unlimited edition** (206,846,769 bytes). The original store release lacks the required data.
3. Tap **Save RCT4-Offline.apk**. Open the saved file in Files on a compatible ARM32 device. Keep the installer and its data for updates.
4. Back up any existing park before changing installations. Different signing keys cannot update each other. Uninstalling the game can erase your park.

Input SHA-256 is `3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915`. The downloadable checksum file covers the **installer**.

## Changes and limitations

- The local server starts with the game. Offline income is calculated at the next cold start, up to eight hours and each building's capacity.
- The output uses the standard economy. The builder removes the billing permission, hides store offers and converts building ticket costs to coins. Full progression still needs playtesting.
- In Armbat 0.2.2 on the Android 17 emulator, the game recovered 33 cache files, paid 104 offline coins and saved a new Ferris wheel. A second restart kept all 35 objects and paid another 24 coins. Startup can be slow and the display can be letterboxed.
- Sound and water rendering are disabled. Social features and the old cloud service are unavailable.
- The Android 17 emulator built and exported an APK in airplane mode. The game engine requires ARM32. Direct installation on the 64-bit-only emulator failed. Physical devices and future Android releases remain unverified.

[Setup and signing](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md) · [Compatibility results](https://github.com/ZaXSeT/RCT4-offline#test-results) · [Roadmap](https://github.com/ZaXSeT/RCT4-offline/blob/main/ROADMAP.md)
