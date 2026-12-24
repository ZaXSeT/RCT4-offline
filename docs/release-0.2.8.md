# RCT4 Offline Installer 0.2.8

A park with a saved value above zero can now keep that value after a restart. In the exported game on Android 17, a 50-coin flower raised the World Map value from $0 to $50. The next cold start still showed $50. The separate tycoon value was $1,580.

## Install or update

1. Back up your park. Download **RCT4-Offline-Installer.apk**. Keep the existing installer and its data when updating so it can reuse its signing key.
2. Choose your own compatible 1.13.5 unlimited offline base (206,846,769 bytes). Save the generated APK. The installer contains 30 patch records. It requires the game and expansion from your base.
3. Follow the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md). Use airplane mode with Wi-Fi off while playing. The game retains legacy SDKs.

## What changed

The legacy loader reads park value from player data. The local server now supplies that field from the same park's saved summary when it is missing. The stored save and the newer response format stay unchanged. This fix cannot recover values that were already saved as zero.

## Testing and limits

In airplane mode on Android 17, the installer updated from 0.2.6 to 0.2.8. The export retained its signing certificate and all 1,708 payload entries matched the PC build. The first launch restored 59 objects and credited 2,325 coins. After adding the flower, a second launch restored 60 objects, 959 XP, 1,030 tickets and 12 water tiles. It credited exactly 26 coins. The debugger reported two active audio tracks at 44.1 kHz. A Roundabout in the test save was marked for maintenance.

All 161 Python tests passed. The debugger now recognizes abbreviated native crash reports and reports visible app response warnings during capture.

The [separate mission preview](https://github.com/ZaXSeT/RCT4-offline/blob/main/preview/README.md) lets testers resume a second challenge on a disposable profile. Both missions earned three stars. One guest graphics crash interrupted a later launch. The next launch recovered both results without repeating either prize. The public installer keeps missions disabled.

The original engine requires ARM32 support for direct installation. Armbat can display response warnings and sometimes stop drawing under load. Physical phones and future Android versions remain unverified.

## Download check

The installer is 1,315,278 bytes. Its SHA-256 is `19b1ba9eb57d9f85ba547da42ae42970cf7f6b8816e0101c629def8e7a13e3d4`.
