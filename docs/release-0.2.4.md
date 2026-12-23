# RCT4 Offline Installer 0.2.4

This preview restores walking guests in new parks and makes pond placement free. The download contains an Android installer with 30 patch records. Supply your own compatible 1.13.5 unlimited offline base (206,846,769 bytes).

## Update

Back up the park. Install the update over the previous installer, keep its app data and select the base again. Save the new APK locally. See the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md). Existing saves keep their layout. The new ticket booth appears only in a fresh starter park.

Use airplane mode with Wi-Fi off. The exported game runs a local server. A prerelease test uncovered a failed Grow Mobile hostname lookup. This build disables that SDK's initialization and open reporting. Other SDKs remain in the game.

## Changes

- Paths work as roads again. The game handles an empty entrance list during reload.
- Confirming one Water tile now updates the map. Wait for autosave before closing.
- The store catalog is empty. The audit checked 22 modified layouts, 49 shop cards, 28 coaster track prices and three add-ons. All 63 building prices that previously required tickets now use coins.
- The complete 60-row XP table now reaches row 84. Each added row awards 500 coins and 15 tickets. Nine optional scenarios still refer to missing buildings.
- The debugger can check a folder of exports or run only live Android checks. It reports guest audio, music startup and Android response warnings.

## Checks and limitations

On an Android 17 emulator, the installer updated from 0.2.3 and exported an APK with a valid v2 signature. All 1,708 payload entries matched the desktop build. The emulator used Armbat 0.2.2 in airplane mode. A Roundabout and four more path tiles survived a restart in a level 2 development park. The park kept 40 objects and 15 water tiles and gained 20 coins after 16 seconds away.

The game still needs ARM32 support or a compatible runtime. Armbat can show a response warning while loading. One test session closed after the dialog appeared again. Reopening restored the park. Reopening also restored missing text after a level-up. Physical phones, guest boarding and late-game progression remain unverified. The XP table has been checked separately from playtests, which have reached level 4.

The final clean installation reached the park, played music and added a single free water tile. A 26-second recording captured game audio at 44.1 kHz. The debugger also checked 56 historical park exports, including 13 saved coaster loops. These snapshots cover multiple sessions and versions. All 94 Python tests passed.

## Download check

The installer is 1,298,894 bytes. Its SHA-256 is `a167017fda678a7ab0f50c1c802e912bd441c4a5a211c539a354e5a402da1d62`.
