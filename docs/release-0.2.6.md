# RCT4 Offline Installer 0.2.6

This Android preview restores ride queues, fixes empty shop filters and removes the timed sales offer that appeared at level 8.

## Install or update

Download **RCT4-Offline-Installer.apk** and supply your own compatible 1.13.5 unlimited offline base (206,846,769 bytes). The installer contains 30 patch records. The base supplies the game and expansion files.

Back up your park before updating. Install over your previous installer, keep its data and select the original base again. Use the same device to retain the signing key. Play with airplane mode on and Wi-Fi off. The game still includes legacy SDKs. See the [phone guide](https://github.com/ZaXSeT/RCT4-offline/blob/main/installer/README.md).

## What changed

- Tap **Add Queue** on a ride to place a free Queue Center. Place both gates, choose a style and connect your queue to a public path. Give the exit its own path. Line tiles cost 10, 20 or 30 coins.
- Food & Biz and Decorations now have six populated filters between them. Empty categories are hidden. Water is free under **Decorations → Other**.
- World Map shows the main park. The server supplies its name, value and visitor count. The emulator showed the park name and labels, but the two numbers were blank.
- The server removes 1,831 unavailable choices from 197 mixed scenario filters. All 50 live configurations matched the audit, with zero missing filter IDs. Actual scenario play remains unverified.
- The [save debugger](https://github.com/ZaXSeT/RCT4-offline#inspect-a-saved-park) can trace a queue from its banner to the entrance and check the exit. Wait for the park to finish loading and autosave before exporting. Early snapshots can contain incomplete links.

## Android 17 emulator results

The installer exported a signed game in airplane mode. A fresh installation and an update from 0.2.5 both matched all 1,708 payload entries of the PC build. The update retained the export signing certificate. The game ran through Armbat 0.2.2 on the 64-bit emulator. All 143 Python tests passed.

The updated 0.2.5 park opened with 35 objects, 12 water tiles and 1,000 tickets. The offline payout added 1,575 coins. The Food stand filter showed the Ice Cream Stand, Hot Dog Stand and Coffee Stand.

A separate level 7 test save started at 949 XP. A 30-coin bush raised it to 954 XP. The level 8 reward added 500 coins and 15 tickets. No timed offer started and the purchase count stayed at zero. This test used a prepared save. Normal play has been tested through level 4.

After a force-stop, the exported game retained 59 objects, 41 connected roads, eight queue tiles, both ride gates, 12 water tiles and 1,030 tickets. The server credited 22 coins for 19 seconds away. The balance rose from 99,626 to 99,648 coins. Guests walked along the queue and left through the exit. The recording did not establish whether the same guest completed an entire ride.

## Known limits

Armbat can display a response warning under load. One development launch closed during startup. The clean export launched and reopened successfully. Tap the game once, choose **Wait** if prompted and let the park finish loading. A fresh restore can show temporary placeholders until the next launch.

Full passenger trips, later unlocks, extended play and physical phones still need testing. Direct installation requires ARM32 support. Windows remains on the roadmap.

## Download check

The installer is 1,311,182 bytes. SHA-256 is `d64250bee689777188b4bbb18bac30116b45491f92ca55ec906a68ff031b6d4f`.
