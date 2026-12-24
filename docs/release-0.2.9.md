# RCT4 Offline Installer 0.2.9

This update improves recovery when Android interrupts extraction of a building's graphics.

## Install or update

1. Back up your park. Download **RCT4-Offline-Installer.apk**. Keep the existing installer and its data when updating so it can reuse its signing key.
2. Choose your own compatible 1.13.5 unlimited offline base (206,846,769 bytes). Save the generated APK. The installer contains 30 patch records. It requires the game and expansion from your base.
3. Follow the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md). Use airplane mode with Wi-Fi off while playing. The game retains legacy SDKs.

## Graphics and diagnostics

- During recovery, the client restores missing or incomplete images before their layout files. When image validation fails, it defers the affected metadata and continues checking the other packs. A later launch can retry the damaged pack.
- The PC debugger now reports PNG decoding errors from the current Armbat guest without keeping raw log messages. It ignores ordinary color profile warnings.

## Android verification

On Android 17 in airplane mode, the 0.2.6 to 0.2.9 update kept the signing key. All 1,708 exported entries matched the PC build. The level 8 park kept 59 objects, 954 XP and 1,030 tickets. The game credited exactly 2,325 coins after 10,884 seconds away. The pond appeared on screen, the save contained 12 water tiles and Android reported two active audio tracks at 44,100 Hz. One ride needed maintenance.

The local server returned all 50 expected scenario definitions. That check covers configuration only.

## Experimental missions

The [separate preview](https://github.com/ZaXSeT/RCT4-offline/blob/main/preview/README.md) provides 20 mission and map pairs. The first seven appeared on the World Map. A local transfer carried an active mission and two previous three-star results to a new Android 17 emulator. The player finished the third mission there and reached level 30.

The public installer keeps missions disabled. It includes no saved parks, mission backups, game APK or expansion.

## Known limits

Armbat can show response warnings. The first attempt to resume the transferred mission stopped on a PNG decoding error. A second launch worked. The cache change does not resolve every graphics crash. Direct game installation still requires ARM32. Physical phones, later Android releases and the remaining 47 missions need testing.

## Download check

The installer is 1,315,278 bytes. Its SHA-256 is `6c012a919a28547a6312315c459afcdc0b75cc0c906c1e58450dd97c96f8ec88`.
