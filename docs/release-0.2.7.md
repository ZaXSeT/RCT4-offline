# RCT4 Offline Installer 0.2.7

This Android preview restores ride ratings and the numbers on the World Map. It also moves texture recovery off the Android activity thread.

## Install or update

Download **RCT4-Offline-Installer.apk** and provide your own compatible 1.13.5 unlimited offline base (206,846,769 bytes). The installer contains 30 patch records. The game and expansion come from your base.

Back up your park first. Update the installer on the same device and keep its data to retain the signing key. Select the original base and save the new game APK. Keep airplane mode on and Wi-Fi off while playing because the game retains legacy SDKs. See the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md).

## Changes

- Twelve attractions have excitement ratings. The Roundabout shows 3.5 and the Octopus Ride shows 6. Four coaster materials use track length, forces, deviation and speed to calculate ratings. Existing custom rating settings are preserved.
- World Map displays the saved park value and visitor count. The offline map skips the unavailable ship auction prompt.
- The debugger reports startup timings and warns about invalid graphics calls in the current guest. It can compare consecutive saves before and after a level reward.
- The progression audit now checks whether rating goals exceed the limits of the available coasters. All 50 live configurations matched expectations, with no missing shop choices or rating goals above the configured limits.

## Android 17 emulator results

In airplane mode on API 37, the installer updated from 0.2.6. The exported game retained its signing certificate and matched all 1,708 payload entries of the PC build. Armbat 0.2.2 loaded 59 objects, 41 connected roads, eight queue tiles, 12 water tiles, 954 XP and 1,030 tickets. After 2,557 seconds away, the balance increased by 1,853 coins to 101,501. The map showed $0 and 109 visitors, matching the server summary.

The first save after the update arrived 44.2 seconds after the server started. The debugger detected two active 44.1 kHz audio tracks and a local music start. On a second cold start, Android showed a response warning more than once. After selecting **Wait**, the park reopened and the marketplace responded. The balance rose by exactly 22 coins for 19 seconds away, reaching 101,523. All 155 Python tests passed, along with the Java and backup worker checks.

Regular playtests reached level 4. In a separate level 83 test save, a 30-coin bush took the park from 44,649 to 44,654 XP. Level 84 paid 500 coins and 15 tickets. The save recorded no purchases or timed offers.

## Known limits

The installer keeps missions disabled. A [separate experiment](https://github.com/ZaXSeT/RCT4-offline/blob/main/preview/README.md) completed the first map with three stars. The main park kept its layout but received no mission prizes. The remaining 49 maps need playtests.

Armbat can show a response warning during startup. One experimental run stopped drawing while the server kept saving. Choose **Wait** and let the park finish loading before opening the map. Direct installation still requires ARM32 support. Physical phones, full passenger trips and long sessions need testing. Windows remains on the roadmap.

## Download check

The installer is 1,315,278 bytes. Its SHA-256 is `cfd4dfa90c645445cad38f62ec22cd09eb366d2eace39d8b03a9ce2f50df276f`.
