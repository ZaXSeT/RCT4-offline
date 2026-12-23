# Roadmap

The first playable milestone is a park that opens, earns income and survives a restart in airplane mode. The next milestone is a complete progression path without real-money purchases.

[Live checklist](https://github.com/ZaXSeT/RCT4-offline/issues/1) · [Build and test instructions](README.md) · [Status data](docs/status.json)

## Status

![Progress and verification notes for each feature](docs/progress.svg)

## 1. Verify the park on an emulator

**Current test.** The Android 7.1.1 ARM32 emulator loaded an interactive park with sound and water disabled. The Ferris wheel and six new road tiles survived a force-stop. The next test is to resolve the wrench icon, verify guests can reach the ride and measure income. The Android 11 emulator crashed during ARM translation. The Android 17 image supports 64-bit apps only.

- [x] Verify the local server independently from native rendering.
- [x] Launch in airplane mode and interact with the park selection dialog on ARM32.
- [x] Capture an interactive park with networking disabled on ARM32.
- [x] Build a Ferris wheel, add road tiles, collect from the ice cream stand and reach level 3.
- [x] Restart offline once. Verify the layout, rotations, 108 XP and 94,750 coins with the [debugger](README.md#debugger).
- [x] Test the eight-hour cap, per-building limits, clock rollback, closed parks and duplicate payments with synthetic saves.
- [x] Compare a cold launch with the previous park. The game displayed 95K and the debugger confirmed a gain of 590 coins in 2,163 seconds.
- [ ] Close the game during construction, return after the timer expires and collect XP exactly once.
- [ ] Test the exact same build on a clean install. Verify guest access, ride operation and income over time.
- [ ] Build, test and edit a custom coaster.
- [ ] Restart twice. Confirm the layout, cash, ride state and coaster track persist.

A server response alone cannot pass this milestone.

## 2. Validate Android compatibility

- [ ] Test direct installation on a physical device with 32-bit ARM support. Record Android version, ABI list, memory page size and build hash.
- [ ] Check touch input, rotation, backgrounding and resume on the physical phone.
- [ ] Evaluate [Armbat and an ARM32 guest](README.md#test-on-an-arm64-only-phone) on a 64-bit-only phone. Repeat the park test with networking disabled.
- [ ] Test browser controls with a running game and report latency separately from direct play.
- [ ] Repeat installation, launch, save and upgrade tests on every new Android release before marking it supported.

## 3. Protect park data

- [x] Confirm that the server can write a test park and reload it after a process restart.
- [x] Add a versioned local snapshot exporter and test a [private backup server](cloud/README.md) locally with synthetic data.
- [x] Verify the exported snapshot against a park modified through game controls.
- [ ] Restore an exported park into an empty test installation and verify gameplay.
- [ ] After offline play works, test an optional owner-hosted backup over HTTPS. Confirm the game still works when the service is unavailable.
- [x] Simulate a failed file replacement. Verify that the old contents remain readable.
- [ ] Interrupt a full two-file save and verify the next launch recovers it.
- [x] Upgrade a populated park using the same signing key. Confirm 41 object positions and rotations, level 3, XP, tickets and the new balance.

## 4. Remove microtransactions

The [store changes](store.py) disable payment requests and selected ad paths during the local build. The remaining tests cover what a player can still see and whether every essential upgrade is attainable.

- [x] Inventory the packaged sample economy. It contains 60 entries including roads and decorations, 15 positive premium prices and three store records.
- [x] Compare the sample with the running park's 127 building entries. Of these, 63 had a positive ticket price.
- [x] Disconnect Google and Amazon billing, the offline purchase adapter and rewarded ad entry points.
- [x] Test price conversion and level rewards in Java. Verify that applying the same prices twice leaves costs stable.
- [x] Check the updated Android cache. All 127 building entries have zero ticket cost and levels 2–60 grant at least five tickets each in the configuration.
- [ ] Check every store button, pack, promotion, payment prompt and rewarded offer in the game.
- [ ] Audit each ticket cost, construction shortcut and exclusive unlock. Provide an earnable route for every progression requirement.
- [ ] Preserve existing balances and purchased unlocks during migration. Verify that no progress requires an external account, ad or payment.

## 5. Balance standard play

The test park started with 100,000 coins and 1,000 tickets. The first tuning pass uses 250 coins per ticket in building prices and a minimum of five tickets per level after level one. The [offline income model](README.md#offline-earnings) uses configured rates and capacities. Repeat each stage in a fresh, standard park. Keep sandbox results separate.

| Stage | Measure | Acceptance check |
| --- | --- | --- |
| Opening | Cash remaining after a ride, path and first business | A new park can earn income before running out of cash |
| Early expansion | Construction time, XP, collection intervals and time to recover costs | Several build orders can reach the next unlock |
| Midgame | Maintenance, net income and idle capacity | A park can recover from an expensive build through normal play |
| Late game | Coaster costs, expansion prices and access to premium items | All essential content is reachable without purchases or unlimited funds |
| Existing parks | Balances, owned items, map layout and level | Updating keeps the park usable and preserves earned progress |

Generate a local spreadsheet-compatible baseline from a supported original or offline input.

```powershell
py -3 economy.py "D:\Input\RCT4Mobile-1.13.5-original.apk"
```

The output is `build/economy-baseline.csv`. Ideal payback divides the coin price by the listed earnings per minute. Ideal time to capacity divides the money cap by the same rate. Blank cells indicate missing or zero values. These estimates exclude demand, downtime, operating costs and ticket prices. Validate them against observed income before changing values.

## 6. Release checks

Rebuild from clean inputs, repeat offline gameplay and save migration, then publish instructions, known issues and the tested device matrix. Keep game data and signing keys local.

## Updating the chart

Edit [docs/status.json](docs/status.json) and its date. Set each entry to `done`, `partial` or `todo` and include a short verification note. Run `py -3 scripts/progress.py` and commit the updated JSON and SVG together. Each section is scored independently, with one point per completed check, half a point per partial check and zero for pending work. Percentages are rounded to the nearest whole number.
