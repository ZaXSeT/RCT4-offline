# Private park snapshots

The game keeps running on the phone. This optional Worker accepts a copy of one park from your PC and returns an ID for later download. The APK never contacts it. There is no automatic upload, multiplayer, game streaming or in-game restore.

**Status.** A local Wrangler build and Miniflare KV test passed with synthetic data. The downloaded bytes matched the upload and unauthenticated access failed. Live hosting and restoring a downloaded snapshot into a playable park remain unverified. Keep the original park. An export can contain server defaults if the game has not saved yet. A single snapshot may omit map slots, settings and unsaved changes.

## Export locally

From the repository root, open the game on a compatible Android device, wait for an in-game save and close the diagnostics app. With USB debugging enabled, run the following commands. Replace SERIAL with the device ID.

```powershell
adb devices
py -3 backup.py export --serial SERIAL
```

The command reads the state returned by `v3PullState` through a temporary ADB port forward. It writes a new JSON file in `backups/`. Verify the park name and building data locally before relying on the file. This step works without a cloud account.

## Recover a park in a fresh Android emulator

This procedure uses a **new disposable Android 17 emulator** running Armbat 0.2.2. The game must never have run in this emulator. Armbat keeps preferences outside the game folder. Removing that folder from a used emulator can leave a different park active. Keep the source device and its original export intact.

1. Inspect your local JSON export with `py -3 debug.py --snapshot backups/park-EXAMPLE.json`. Confirm the first park, XP, balances, ride count and track length.
2. In the new emulator, open Armbat and finish its storage setup. Place your locally built game at `/sdcard/armbat/RCT4-Offline.apk`. Leave the game closed. Turn on airplane mode and disable both Wi-Fi and mobile data.
3. Run `adb devices` and use the new emulator's exact serial below. The first command closes only the test launcher. The second prepares a local copy in a unique `backups/restore-…` directory. It checks the emulator, running processes and shared storage, uploads the two files into a temporary folder and publishes the folder after both checksums match.

```powershell
adb -s emulator-5554 shell am force-stop dev.armbat
py -3 restore_armbat.py backups/park-EXAMPLE.json --serial emulator-5554
```

4. Launch RCT4 Offline in Armbat. Wait until the game shows your park and saves automatically. Compare it with the source export before collecting coins or building anything.

```powershell
py -3 debug.py --serial emulator-5554 --armbat --baseline backups/park-EXAMPLE.json --capture
```

5. Play briefly, wait for another save and export again. Close the guest completely, open the park again, then compare with that second export. The initial import has no previous local offline clock. Subsequent cold launches can award coins.

The script refuses an existing game directory. It cannot detect every previous installation, so always start with a new emulator. If a check fails, keep both backups and retry on a new test profile. Do not clear data on the source device. These files contain private game data. Never commit or share them.

For local preparation alone, run `py -3 backup.py prepare-restore backups/park-EXAMPLE.json`. This writes `rct4m_park_1.json` and `rct4m_state_1.txt` to a new directory on your PC. It never contacts ADB or a cloud service. Only the first park slot has been tested. Additional parks, phone migration and merging saves remain unverified.

## Test a restore locally

Use a fresh, disposable Android emulator with **Server-Test.apk** built from the current source. Keep the game off this emulator. The smoke test writes its own park, so use a separate fresh emulator for recovery. This test accepts a local export or a previously downloaded snapshot. The Worker is never contacted.

Replace the example serial and filename. Start the diagnostics app and wait for its server screen.

```powershell
adb -s emulator-5554 install build/Server-Test.apk
adb -s emulator-5554 shell am start -n dev.park.localtest/.Probe
py -3 backup.py restore-test backups/park-EXAMPLE.json --serial emulator-5554
```

The command checks the first park's structure, the emulator, the app package and the absence of a saved park. Both the snapshot and its encoded request must fit in 8 MiB. The command saves the starter park in a new local file and verifies that file before prompting. Type `RESTORE emulator-5554` with the selected serial to confirm. Any other response cancels the write.

After checking the destination again, the tool sends one `v3PushState` request and reads the park back. The server refreshes two synchronization timestamps and the daily reward timestamp on each read. The comparison ignores those values. The untouched starter park also creates a new free-slots timer on each read. The restored park must preserve its saved free-slots timer.

To check persistence after restarting the diagnostics app, wait for its server screen and run a read-only comparison.

```powershell
adb -s emulator-5554 shell am force-stop dev.park.localtest
adb -s emulator-5554 shell am start -n dev.park.localtest/.Probe
py -3 backup.py restore-test backups/park-EXAMPLE.json --serial emulator-5554 --verify-only
```

On Android 7.1.1 ARM32, an export from the playable park matched after one write and a diagnostics app restart. The original comparison flagged the regenerated daily reward timestamp. The read-only check confirmed the remaining fields, including 41 objects, eight rail entries, 95,270 coins, level 3, 108 XP and 1,000 tickets. Recovery in the native game still needs a separate test.

If a request times out or the comparison fails, keep both local JSON files. The tool leaves the emulator untouched after the attempted write because a lost reply can still mean the save succeeded. Start over on a fresh emulator using the original export. Never clear a player's app data to run this test.

## Optional hosting

[Cloudflare Workers Free](https://www.cloudflare.com/products/workers/) offers a no-card signup. Check [Workers limits](https://developers.cloudflare.com/workers/platform/limits/) and [KV limits](https://developers.cloudflare.com/kv/platform/limits/) before deploying. At the time of testing the free plan listed 100,000 Worker requests per day, 1,000 KV writes per day and 1 GB of KV storage. The Worker limits each snapshot to 8 MiB and expires it after 30 days. One daily export at the maximum size uses about 240 MiB in a month. Large saves may hit the free CPU limit.

Each upload sends the park data over HTTPS to your Cloudflare account. Anyone with your private token and a backup ID can retrieve that copy. Keep the token in a password manager and the IDs private. The service does not encrypt the snapshot on the client. Never upload APKs, credentials, logs or game assets.

Use a free Cloudflare account and Node.js 24. Run these commands from the repository root.

```powershell
cd cloud
node --test worker.test.mjs
npx wrangler login
npx wrangler kv namespace create PARKS
Copy-Item wrangler.example.json wrangler.jsonc
```

Replace the placeholder in `wrangler.jsonc` with the namespace ID printed by Wrangler. Choose a unique Worker name if needed. Generate a random token of at least 32 characters with your password manager. Deploy, then paste the token into Wrangler's secret prompt. Requests fail until the secret is set.

```powershell
npx wrangler deploy
npx wrangler secret put PARK_TOKEN
cd ..
```

Use your own Worker hostname, the exported file path and the UUID returned by the upload. Enter the token at the prompt. Test first with a disposable park. The download creates a separate local file. Compare both files before relying on the service. KV changes can take time to propagate.

```powershell
py -3 backup.py upload park-backup.example.workers.dev backups/park-EXAMPLE.json
py -3 backup.py download park-backup.example.workers.dev BACKUP-UUID
```

To stop using the service, keep your local exports, then remove the Worker and its dedicated KV namespace through the Cloudflare dashboard. Never expose the game's port 8192 to the internet.
