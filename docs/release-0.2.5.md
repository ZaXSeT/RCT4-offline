# RCT4 Offline Installer 0.2.5

This Android preview fixes disappearing prices and level-up text in the tested Armbat session. It also replaces missing objectives in optional scenarios.

## Install or update

Download **RCT4-Offline-Installer.apk**. Bring your own compatible 1.13.5 unlimited offline base (206,846,769 bytes). The installer contains 30 patch records. The game and its expansion files must come from your base.

Back up the park first. Install the update over the previous installer, keep its data, choose the base again and save the new APK locally. Use the same installer on the same device to retain the signing key. Keep airplane mode on and Wi-Fi off during play. The exported game still contains legacy SDKs. See the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md).

## Changes

- The modern build reuses text buffers and the four field IDs used by the text renderer. Earlier sessions could lose a single digit and then entire menu labels. The Food Stand description also no longer overlaps the mascot description.
- Nine scenarios now use 13 available substitutes for missing build targets. Eleven coaster filters now offer steel or titanium. Quantities, timers, rewards, level gates and existing park layouts stay unchanged.
- The [debugger](https://github.com/ZaXSeT/RCT4-offline#check-a-batch-of-saves-or-the-economy) checks for missing HUD digits in saved screenshots. The progression audit can compare all 50 scenario configurations with the running offline server.

## Emulator results

Android 17 ran the exported APK in Armbat 0.2.2 in airplane mode. Updating the installer from 0.2.4 kept the export signing certificate. All 1,708 payload entries matched the PC build. The park reloaded 35 objects and 13 water tiles and earned 1,087 coins for 2,048 seconds away.

Building a Roundabout and a Ferris wheel cost 6,500 coins. Both level-up screens showed 500 coins and 15 tickets. The resulting level 3 save held 37 objects, 120 XP, 1,030 tickets and 95,634 coins with zero recorded purchases. After a cold restart the park retained all objects, XP and tickets. It earned 78 coins over 37 seconds, bringing the total to 95,712. A 42-second recording included 44.1 kHz game audio. All 114 Python tests passed.

The running server returned all 50 expected scenario configurations. This check covers the objectives and filters. Starting maps, 45 unknown filter IDs, road orientation in scenario 49 and actual completion still need testing. The Food stand and Mascots tabs appeared empty in this session. The Food Stand card was available under **Food & Biz → All**.

Direct game installation still requires ARM32. Long sessions, guest boarding, later unlocks and physical devices remain unverified. Windows is on the roadmap.

## Download check

The installer is 1,307,086 bytes. SHA-256 is `f0c592499c110ed6240913ac9a38ad4317cac9472b689d0184ec61beeb616feb`.
