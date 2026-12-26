# RCT4 Offline Installer

[Download the Android installer](https://github.com/ZaXSeT/RCT4-offline/releases/download/v0.2.11/RCT4-Offline-Installer.apk) · [Release notes](../docs/release-0.2.11.md)

The installer builds a private game APK from a compatible copy you supply. It runs on Android 8 or later and requests no network, installation or broad storage permissions. Android's file picker handles both the input and the destination. The game itself still uses the original 32-bit ARM engine.

## Build on a phone

1. Keep about 900 MB free. Use a separate test device or back up your park first.
2. Install **RCT4-Offline-Installer.apk** and tap **Choose base APK**.
3. Select your own authorized copy of the **1.13.5 offline base, unlimited edition**, exactly 206,846,769 bytes. The installer checks its full SHA-256 before opening the archive. The smaller original store APK lacks the expansion files and local adapter.
4. Keep the app open. When the build finishes, tap **Save RCT4-Offline.apk** and choose Downloads. Keep your input unchanged.
5. Use Files to open the saved APK on a compatible Android 7+ ARM32 device, or transfer it to a suitable guest. See [device tests](../README.md#test-results). Turn on airplane mode, switch off Wi-Fi and open **RCT4 Offline**. The first start can take a few minutes.
6. Keep the installer and its app data on the device used to build the game. Use that same installation to make future updates.

**Updating from a previous version** — Install the update over the existing installer. Select the same base again and save the new build locally. An older export stays in its original folder. Check the filename and timestamp before opening it.

**If Armbat closes during extraction**, reopen the game and allow the cache to finish loading. If you see placeholders after the park loads, close the game fully and reopen it once. Preserve your save and avoid clearing app data. See the [guest test notes](../README.md#android-17-with-armbat).

Supported input SHA-256 is `3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915`.

## Music and water

The game plays a local track from your APK. Adjust **Music** and **Sounds** separately in Settings. New parks start with a 12-tile pond. Updating an existing park preserves its terrain.

Tap a pond and choose **Add Water** to expand it, then tap **Done**. To start a pond, open **Build → Decorations → All**, scroll to **Water** at the end and confirm placement. Water is free and the first tile can save on its own. Wait for the next autosave before closing. A new park also gets a ticket booth. Existing layouts stay intact.

Version 0.2.5 addresses disappearing prices and digits in Armbat. If you still see a blank label, let the park save, reopen the game and note which screen triggered it.

## Saves and signing

The game keeps the package ID `com.atari.mobile.rct4m`. Android rejects an update if the installed game was signed with another key. **Do not uninstall an existing game to resolve this error without a verified backup.** Desktop builds, builds made on other phones and the first build after reinstalling the installer use different keys.

The installer signs each output locally with a key in [Android Keystore](https://developer.android.com/privacy-and-security/keystore) using [Android apksig](https://android.googlesource.com/platform/tools/apksig/). An exported APK uses APK Signature Scheme v2. The signing key is private to the installer on that device. The Android file picker can offer cloud providers. Select a local folder for offline use.

## Build the installer from source

Follow the [Windows instructions](../README.md#build-on-windows) to build the standard game with `--modern`. Keep the same PowerShell session for the SDK variables. From the repository root run

```powershell
py -3 -m pip install bsdiff4==1.4.4
py -3 installer/build_installer.py --base "D:\Input\RCT4Mobile-1.13.5-unlimited.apk" --game build/RCT4-Offline.apk --tools $tools --android-jar $android
```

The builder creates `build/RCT4-Offline-Installer.apk` and a SHA-256 sidecar. It uses Android Build Tools 35.0.0 and the apksig library bundled with those tools. The installer contains the Apache 2.0 notice in `assets/NOTICE.txt`. The Python bsdiff4 dependency is used only at build time.

The builder rejects unknown inputs, unexpected entry names and unexpected changes to layouts, resources, audio settings or the native library. The installer carries compressed differences for changed entries. It reconstructs one entry at a time, verifies its SHA-256 and streams unchanged entries from the supplied base. The original signature is excluded from the newly built archive. The installer never extracts archive paths onto the filesystem.

## Check a phone export

Copy the APK saved on the phone to `build/phone.apk` on the PC that built the installer. Compare it with the exact desktop build used to generate the changes.

```powershell
py -3 installer/verify_export.py build/RCT4-Offline.apk build/phone.apk --tools $tools
```

This checks the mobile signature for API 24 and later, ZIP alignment and every uncompressed payload entry. Signatures, ZIP metadata and compression can differ between devices. The desktop APK and the phone export contain game data. Keep both private.
