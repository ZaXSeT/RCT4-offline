"""Build the on-device server into a verified, user-supplied offline base."""
import argparse
import hashlib
import os
import re
from pathlib import Path
import secrets
import struct
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
import store
import world_labels

ROOT = Path(__file__).resolve().parent
BASE = "3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915"
ORIGINAL = "ece2e030d3e826d8120309bc6faf88e3ea628f5c36dcd2dc17966395e17e084b"
PACKAGE = Path("com/atari/mobile/rct4m")
MODERN_AUDIO = b"# park-music-v1\n"


def label_resources(data):
    """Change the one shared app and launcher string in the pinned UTF-8 resource pool."""
    old = b"RollerCoaster Tycoon"
    new = b"RCT4 Offline"
    record = bytes([len(old), len(old)]) + old + b"\0"
    if data.count(record) != 1:
        raise ValueError("Unexpected Android app name")
    # Preserve every other string offset and resource ID.
    return data.replace(record, bytes([len(new), len(new)]) + new.ljust(len(old) + 1, b"\0"))


def remove_billing(data):
    """Remove the billing permission node from the pinned compiled Android manifest."""
    if struct.unpack_from("<HHI", data) != (3, 8, len(data)):
        raise ValueError("Unknown binary manifest")
    kind, header, size, count, _, flags, strings = struct.unpack_from("<HHIIIII", data, 8)
    if kind != 1 or header != 28 or flags & 256:
        raise ValueError("Unexpected Android string pool")

    def lookup(index):
        if index >= count:
            return None
        p = 8 + strings + struct.unpack_from("<I", data, 8 + header + index * 4)[0]
        length, = struct.unpack_from("<H", data, p)
        return data[p+2:p+2+2*length].decode("utf-16-le")

    pos = size + 8
    result = bytearray(data[:pos])
    removed = 0
    while pos < len(data):
        token, h, length = struct.unpack_from("<HHI", data, pos)
        if h < 8 or length < h or pos + length > len(data):
            raise ValueError("Invalid manifest node")
        end = pos + length
        if token == 0x102 and lookup(struct.unpack_from("<I", data, pos+h+4)[0]) == "uses-permission":
            start, stride, n = struct.unpack_from("<HHH", data, pos+h+8)
            for i in range(n):
                p = pos + h + start + i*stride
                _, name, _, _, _, tag, value = struct.unpack_from("<IIIHBBI", data, p)
                if tag == 3 and lookup(name) == "name" and lookup(value) == "com.android.vending.BILLING":
                    if (struct.unpack_from("<HHI", data, end) != (0x103, 16, 24)
                            or lookup(struct.unpack_from("<I", data, end+20)[0]) != "uses-permission"):
                        raise ValueError("Unpaired billing node")
                    removed += 1
                    pos = end + 24
                    break
            else:
                result += data[pos:end]
                pos = end
            continue
        result += data[pos:end]
        pos = end
    if removed != 1:
        raise ValueError("Expected one billing permission")
    struct.pack_into("<I", result, 4, len(result))
    return bytes(result)


def run(*args, **kwargs):
    subprocess.run([str(p) for p in args], check=True, **kwargs)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def omit_water_batch(data):
    """Optional ARM emulator workaround for a GLES encoder crash during map drawing."""
    # WaterBatch::Render() in the pinned input is a void Thumb function.
    # Return before binding any buffers, keeping the simulation unchanged.
    offset = 0x4D4738
    if data[offset:offset+8] != bytes.fromhex("4f4bf0b57b441b68"):
        raise ValueError("Unknown water renderer")
    return data[:offset] + bytes.fromhex("7047") + data[offset+2:]


def prefer_null_audio(data):
    """Prefer OpenAL's own null driver when guest env vars are isolated."""
    # Only the pinned ARM32 library. Both backend records have the same
    # relative relocations for their name, init, deinit and probe fields.
    first, second = 0x9B6588, 0x9B65C0
    android = struct.pack("<4I", 0x915978, 0x60137C, 0x6013B4, 0x601444)
    silent = struct.pack("<4I", 0x915980, 0x60200C, 0x602044, 0x602048)
    if (data[first:first+16] != android or data[second:second+16] != silent
            or data[0x915978:0x915985] != b"android\0null\0"):
        raise ValueError("Unexpected OpenAL backend list")
    return data[:first] + silent + data[first+16:second] + android + data[second+16:]


def omit_ambient_audio(data):
    """Skip the old OpenSL ES player without touching the effects mixer."""
    # O5BundleAmbientSound::Load is void. Without a player, Play, Pause,
    # SetVolume and Stop already leave the unloaded instance alone.
    offset = 0x3C1DCC
    if data[offset:offset+8] != bytes.fromhex("f0b56b4ba5b0c469"):
        raise ValueError("Unexpected ambient audio loader")
    return data[:offset] + bytes.fromhex("7047") + data[offset+2:]


def refresh_first_tile(data):
    """Publish the same map change after confirming the first tile as after painting."""
    pos = 0x54ECF4
    original = data[pos:pos+52]
    if hashlib.sha256(original).hexdigest() != "36858d7a5577661ed12beea10d69787d64206be83d17592032f2714b821fd028":
        raise ValueError("Unexpected water placement routine")
    # Keep the null and type checks. Both false returns already have r0 = 0.
    # The shorter exits leave room to call Refresh immediately after BuildOnCell.
    # Restore the original boolean result and adjust the PC-relative type literal.
    revised = (original[:2] + original[10:14] + bytes.fromhex("12d0") + original[6:10]
               + original[14:24] + bytes.fromhex("0ad0") + original[30:40]
               + bytes.fromhex("fff7b3ff301c00f004f8") + original[44:48]
               + struct.pack("<I", struct.unpack_from("<I", original, 48)[0] + 2))
    return data[:pos] + revised + data[pos+52:]


def guard_booth_entrance(data):
    """Let parks with temporarily disconnected roads return no entrance."""
    start = 0x4C156C
    pos = start + 0x2A
    if (data[start+0x14:start+0x18] != bytes.fromhex("081e18d0")
            or data[pos:pos+16] != bytes.fromhex("aa235b00e4586968091b89107ff343f9")):
        raise ValueError("Unexpected ticket booth entrance lookup")
    # r5 already points to the entrance vector. Use it for both bounds.
    # If GetEntrances found no road, branch to the existing null return
    # with r1 == 0 before the random index calculation.
    return data[:pos] + bytes.fromhex("2c686968091b8910efd0c046") + data[pos+12:]


def cache_text_fields(data):
    """Resolve the four process-local TextRender field IDs once per library load."""
    # Armbat 0.2.2 gives each GetFieldID call a new slot, including repeats.
    # Keep the original class reference handling, field reads and buffer lifetime.
    start = 0x3B22D0
    header = 52 + 3 * 32
    segment = struct.pack("<8I", 1, 0x96F1E0, 0x9701E0, 0x9701E0,
                          0x4F9F8, 0x6329C, 6, 0x1000)
    if (data[header:header+32] != segment or
            hashlib.sha256(data[start:start+288]).hexdigest() !=
            "c80ea9648a5995f366559a6bf9a0f91f85a911f865e7dbc00e0ea965c2784aa3"):
        raise ValueError("Unexpected text renderer or writable segment")
    result = bytearray(data)
    # Extend the zero-filled end of the last writable PT_LOAD by four words.
    # No on-disk offset or page boundary changes. Cache only IDs, never jobjects.
    cache = 0x9701E0 + 0x6329C
    struct.pack_into("<I", result, header + 20, 0x6329C + 16)
    # Thumb loop. r7 = cache, r1 = byte offset. Resolve missing entries through
    # the existing GetFieldID and exception helpers. Copy to sp+8..sp+20 for
    # the original field reads. Branch over the table to TextRender+0x8c.
    code = bytes.fromhex(
        "154f7f440021 7858002812d1 0091124a7a440ba3 585c01335b5cd3181218"
        "31466068fff7bcff 009978506068fff77eff0099 04311029e6d1"
        "0fcf02af0fc7c8270de0")
    # Offsets of the field names and signatures from the first field name.
    table = bytes.fromhex("00080000 0a080000 13080000 1f280000")
    literals = struct.pack("<II", cache - (start + 0x34), 0x8E486F - (start + 0x42))
    result[start+0x2E:start+0x8C] = code + table + bytes(4) + literals
    return bytes(result)


def shop_filters(data):
    """Route the three shop comparisons to the independent 'filter' key."""
    result = bytearray(data)
    word = lambda n: struct.pack("<I", n)
    # These are PC-relative literals in PrependFoodstands and the adapter.
    # Demand calculations and road construction keep their original keys.
    key = 0x8EC4A1
    if data[key:key+7] != b"filter\0":
        raise ValueError("Unknown shop filter key")
    for slot, pc, old in ((0x59DAAC, 0x59D9A6, 0x8E761C),
                          (0x59F958, 0x59F8C2, 0x8E761C),
                          (0x59F7A4, 0x59F58C, 0x8F3B6B)):
        if data[slot:slot+4] != word(old-pc):
            raise ValueError("Unknown shop filter lookup")
        result[slot:slot+4] = word(key-pc)
    # Leave out empty Mascots, Flags and Queue Line tabs. Queues belong
    # to a specific ride. Move the Other filter ID next to its new label.
    if (data[0x59DDD4:0x59DDDC] != bytes.fromhex("1649281c7944321c")
            or data[0x59E018:0x59E020] != bytes.fromhex("244904ae301c7944")
            or data[0x9B6278:0x9B6284] != struct.pack("<3I", 0x8F4EBA, 0x8E787F, 0x8E4E8D)):
        raise ValueError("Unknown shop tabs")
    result[0x59DDD4:0x59DDD6] = bytes.fromhex("0be0")
    result[0x59E018:0x59E01A] = bytes.fromhex("1ae0")
    result[0x9B6278:0x9B627C] = word(0x8E4E8D)
    return bytes(result)


def suppress_timed_promotions(data):
    """Skip legacy timed offers, including a pending offer on an older save."""
    result = bytearray(data)
    # IsPromoActive, EnablePromo and Present. Leave rewards and save data alone.
    for address, prologue in ((0x465BA8, "10b5041c6af7"),
                              (0x465CF0, "f8b5041c69f7"),
                              (0x4663B0, "f0b55b4e5b4b")):
        if data[address:address+6] != bytes.fromhex(prologue):
            raise ValueError("Unknown timed promotion controller")
        result[address:address+4] = bytes.fromhex("00207047")  # return false
    return bytes(result)


def offline_world(data):
    """Do not report ship auction failures in the offline world map."""
    # TryShowSocketError checks the saved tutorial flag even when the offline
    # profile has disabled corporations. Do not edit that flag or general errors.
    prompt = 0x46C224
    if (data[prompt:prompt+10] != bytes.fromhex("10b5041cfff7c5fc0028")
            or data[0x8EF6E6:0x8EF6FC] != b"AUCTIONS_SOCKET_ERROR\0"):
        raise ValueError("Unknown world map ship auction prompt")
    return data[:prompt] + bytes.fromhex("7047") + data[prompt+2:]


def drag_new_buildings(data):
    """Let the player drag a new building although offline parks never finish the tutorial."""
    # BuildingMover::TouchMove asks Player::IsTutorialCompleted. The player
    # pointer in r0 is already known to be set, so it can stand for "yes".
    offset = 0x540ACC
    if data[offset:offset+8] != bytes.fromhex("bff710fd00285cd1"):
        raise ValueError("Unexpected building drag")
    return data[:offset] + bytes.fromhex("c046c046") + data[offset+4:]


def hide_car_colors(data):
    """Leave out the Cars button of a coaster, which has no data offline."""
    # The configuration has no car or coaster colors. CarCustomizeController
    # then follows a null item and the game closes. Skip the block that adds
    # the button and set the two registers that the next block expects.
    offset = 0x5AD54A
    if data[offset:offset+8] != bytes.fromhex("24f6fbf9b34912ae"):
        raise ValueError("Unexpected coaster menu")
    return data[:offset] + bytes.fromhex("12ae11af2de0") + data[offset+6:]


def run_goals(data):
    """Run three goals at once and pay a goal when it is completed."""
    result = bytearray(data)
    for offset, old, new in (
            # CQuestSystem::IsTutorialCompleted, only used for the goal list, returns true.
            (0x519D70, "08b5b5f6", "01207047"),
            # CQuestSystem::Update also counted hidden introductions as goals. AddQuest
            # still limits the total weight to three.
            (0x51CC94, "9b1a0b2b", "9b1aff2b"),
            # CQuestSystem::LoadSavedQuests made the same mistake and left saved goals
            # out after a restart. Its loop already skips the active ones.
            (0x51C8E2, "934204d3", "934204e0"),
            # CDefaultQuest::LoadSavedData calls UpdateProgress for the loaded task, so the
            # window shows 1/2 again after a restart. It used to save the same data back.
            (0x52B580, "002f05d0002803d00368391cdb6898472b68281c5b6b9847",
             "002f09d0002807d0041c0368391cdb689847201ceaf7d4fe"),
            # CQuestSystem::CompleteQuest calls ClaimReward right after it has recorded
            # the goal. The engine paid on OK, so closing the game before that lost the
            # reward. It leaves its queue here, so OK has nothing left to pay. The
            # replaced code reported the goal to Google Play Games.
            (0x51A85E, "1cf71fff3ff043fc311c", "13f7d5fa00f0abfc2de0")):
        size = len(old) // 2
        if data[offset:offset+size] != bytes.fromhex(old):
            raise ValueError("Unexpected goal list")
        result[offset:offset+size] = bytes.fromhex(new)
    return bytes(result)


def modern_engine(data):
    """Preserve the native water pass and OpenAL effects on the pinned client."""
    data = omit_ambient_audio(data)
    start = 0x4D4738
    draw = start + 0xEC
    if (data[start:start+8] != bytes.fromhex("4f4bf0b57b441b68")
            or data[draw:draw+16] != bytes.fromhex("0623a96804200a1c5a430023111c194a")):
        raise ValueError("Unexpected water draw call")
    # A zero-quad draw can reach the GLES encoder without an index buffer.
    # Thumb: load count, skip the call when zero, otherwise draw 6 indices
    # per quad as before. Both paths continue through the normal cleanup.
    guard = bytes.fromhex("a968002906d00623594304200023194a")
    result = refresh_first_tile(data[:draw] + guard + data[draw+16:])
    result = shop_filters(cache_text_fields(guard_booth_entrance(result)))
    result = run_goals(hide_car_colors(drag_new_buildings(result)))
    return offline_world(suppress_timed_promotions(result))


def patch_new_park(raw):
    # Only the new park path. The recovery path also calls startingState.
    anchor = """    invoke-static {v0}, Lcom/atari/mobile/rct4m/Modules;->startingState(Ljava/lang/String;)Ljava/lang/String;

    move-result-object v3
"""
    if raw.count(anchor) != 1:
        raise ValueError("Unexpected starter park builder")
    return raw.replace(anchor, anchor + """
    invoke-static {v3}, Lcom/atari/mobile/rct4m/StarterPond;->apply(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v3
""")


def close_extracted_archives(raw):
    """Close both client ZIP readers before the expansion file can be removed."""
    constructor = "    invoke-direct {v3, p1}, Ljava/util/zip/ZipFile;-><init>(Ljava/lang/String;)V"
    release = "    invoke-static {v7}, Lcom/atari/mobile/rct4m/OfflineServer;->closeArchive(Ljava/util/zip/ZipFile;)V"

    def patch(match):
        method = match[0]
        if (any(method.count(anchor) != 1 for anchor in (
                "    .locals 7\n", "    :try_start_0\n", constructor, "    return-void\n"))
                or re.search(r"\bv(?:[7-9]|[1-9]\d+)\b", method)):
            raise ValueError("Unexpected ZIP reader registers")
        # v3 can be uninitialized on a constructor exception. v7 is null until
        # the constructor succeeds and is live on both paths to the common exit.
        return (method.replace("    .locals 7\n", "    .locals 8\n")
                .replace("    :try_start_0\n", "    const/4 v7, 0x0\n    :try_start_0\n")
                .replace(constructor, constructor + "\n    move-object v7, v3")
                .replace("    return-void\n", release + "\n    return-void\n"))

    result, count = re.subn(r"^\.method public unzip\(Ljava/lang/String;Ljava/io/File;Z?\)V\n"
                            r"[\s\S]*?^\.end method", patch, raw, flags=re.MULTILINE)
    if count != 2:
        raise ValueError("Unexpected ZIP reader count")
    return result


def remove_launch_reporting(activity):
    """Keep the activity lifecycle and try blocks, omit the three telemetry calls."""
    sdk = "Lcom/growmobile/GrowMobileSDK;->"
    for method in ("enableLogging(Z)V",
                   "initialize(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;)V",
                   "reportOpen()V"):
        call = r"^    invoke-static \{[^}\n]*\}, " + re.escape(sdk + method) + "$"
        activity, count = re.subn(call, "    nop", activity, flags=re.MULTILINE)
        if count != 1:
            raise ValueError("Unexpected launch reporting method")
    if sdk in activity:
        raise ValueError("Unrecognized launch reporting call")
    return activity


def patch_label_buffers(raw):
    """Only change the allocation and read position of the ALPHA_8 mask."""
    allocate = "invoke-static {v0}, Ljava/nio/ByteBuffer;->allocateDirect(I)Ljava/nio/ByteBuffer;"
    copy = "invoke-virtual {v0, v1}, Landroid/graphics/Bitmap;->copyPixelsToBuffer(Ljava/nio/Buffer;)V"
    if (raw.count(allocate) != 1 or raw.count(copy) != 1 or "->ALPHA_8:" not in raw
            or "mul-int v0, p1, p2" not in raw):
        raise ValueError("Unexpected text bitmap allocation")
    new = allocate.replace("java/nio/ByteBuffer;->allocateDirect", PACKAGE.as_posix() + "/LabelBuffers;->acquire")
    return raw.replace(allocate, new).replace(
        copy, copy + "\n    invoke-virtual {v1}, Ljava/nio/ByteBuffer;->rewind()Ljava/nio/Buffer;")


def patch_scenario_config(raw):
    """Apply local scenario goals before the v2Checksums response is assembled."""
    branch = '    const-string v3, "v2Checksums"'
    config = (f'    invoke-static {{}}, L{PACKAGE.as_posix()}/Modules;->configJson()Ljava/lang/String;\n\n'
              '    move-result-object v2')
    anchor = ('    const-string v0, "Bundle/Tycoon/challenges_config.json"\n\n'
              f'    invoke-static {{v0}}, L{PACKAGE.as_posix()}/Modules;->asset(Ljava/lang/String;)Ljava/lang/String;\n\n'
              '    move-result-object v0')
    if raw.count(branch) != 1 or raw.count(anchor) != 1 or "ParkScenarios;->fresh" in raw:
        raise ValueError("Unexpected scenario loader")
    # The branch predicate in v3 is dead here. Pass the same response's catalog
    # to the adapter without shared state or a second request for the configuration.
    block = raw[raw.index(branch):raw.index(anchor)]
    if block.count(config) != 1 or re.search(r"\bv3\b|^\s*(?:if-|goto|:|\.end method)",
                                             block.split(config)[1], re.MULTILINE):
        raise ValueError("Unexpected scenario configuration registers")
    raw = raw.replace(block, block.replace(config, config + "\n    move-object v3, v2"))
    return raw.replace(anchor, anchor +
                       f"\n    invoke-static {{v0, v3}}, L{PACKAGE.as_posix()}/ParkScenarios;->fresh"
                       "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;"
                       "\n    move-result-object v0")


def server_sources(tmp, preview):
    """Keep experimental maps out of the regular server and installer."""
    sources = {p.name: p for p in sorted((ROOT / "src").glob("*.java"))}
    if preview:
        hooks = {
            "StarterPond.java": ("ParkCatalog.configure(buildings, shop);",
                                 "ParkCatalog.configure(buildings, shop);\n        MissionPreview.configure(config, OfflineServer.filesDir());"),
            "OfflineServer.java": ("String result = Modules.respond(name, req.fields);",
                                   "String result = MissionBridge.respond(name, req.fields);"),
            "ParkScenarios.java": ("boolean trim = standardCatalog(catalog);",
                                   "JSONObject stock = MissionPreview.shopCatalog(catalog);\n"
                                   "            boolean trim = standardCatalog(stock);\n"
                                   "            if (trim) catalog = stock;"),
            "TextureCache.java": ("String[] PACKS = STARTERS;",
                                  "String[] PACKS = MissionPreview.texturePacks(STARTERS);"),
        }
        for name, (anchor, call) in hooks.items():
            text = sources[name].read_text(encoding="utf-8")
            if text.count(anchor) != 1 or "MissionPreview." in text or "MissionBridge." in text:
                raise ValueError("Unexpected preview hook in " + name)
            sources[name] = tmp / name
            sources[name].write_text(text.replace(anchor, call), encoding="utf-8")
        for name in ("MissionPreview.java", "MissionBridge.java", "MissionTransfer.java", "MissionTemplates.java"):
            sources[name] = ROOT / "preview" / name
    return list(sources.values())


def assemble(tmp, base, apktool, tools, android, preview=False):
    classes = tmp / "classes"
    classes.mkdir()
    run("javac", "--release", "8", "-cp", android, "-d", classes,
        ROOT / "stubs/Contracts.java", *server_sources(tmp, preview))
    # Pass only our classes to D8. Never ship the compile-time declarations.
    inputs = [p for p in (classes / PACKAGE).glob("*.class")
              if p.stem not in ("Assets", "Modules")]
    run("java", "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8",
        "--min-api", "21", "--lib", android, "--output", tmp, *inputs)

    def decode(label, data):
        archive = tmp / (label + ".apk")
        with ZipFile(archive, "w") as z:
            z.writestr("classes.dex", data)
        dest = tmp / label
        run("java", "-Xmx900m", "-jar", apktool, "d", "-r", "-o", dest, archive)
        return dest

    # The retired telemetry SDKs read device identifiers and load a legacy NDK
    # crash handler during launch. Keep the activity context, skip their setup.
    main = decode("client", base.read("classes.dex"))
    folder = main / "smali" / PACKAGE
    masks = folder / "text" / "TextContext.smali"
    masks.write_text(patch_label_buffers(masks.read_text(encoding="utf-8")), encoding="utf-8")
    activity = folder / "rct.smali"
    text = remove_launch_reporting(activity.read_text(encoding="utf-8"))
    start = text.index("OfflineServer;->start(")
    end = text.index(".end method", start)
    segment = text[start:end]
    keep = next(line for line in segment.splitlines() if "->instance:" in line)
    first = segment.index("    .line 250")
    window = segment.index("    .line 269")
    finish = segment.index("    .line 261", window)
    if "->startTracking(" not in segment[first:window] or "CrashlyticsNdk;" not in segment[first:window]:
        raise ValueError("Unexpected startup code")
    patched = text[:start] + segment[:first] + keep + "\n" + segment[window:finish] + text[end:]
    activity.write_text("\n".join(line for line in patched.splitlines()
                                   if "Crashlytics;->logException(" not in line) + "\n",
                        encoding="utf-8")
    # JNI still calls these analytics hooks after the player selects a park.
    # Preserve their signatures and the singleton, without invoking Fabric.
    tracker = folder / "EventTracker.smali"
    hooks, count = re.subn(
        r"^(\.method public \w+\(.*?\)V)\n[\s\S]*?^\.end method",
        r"\1\n    .locals 0\n    return-void\n.end method",
        tracker.read_text(encoding="utf-8"), flags=re.MULTILINE)
    if count != 21 or "Lcom/crashlytics/" in hooks:
        raise ValueError(f"Unexpected analytics hooks ({count})")
    # The offline hooks above don't use Facebook analytics. A guest runtime
    # may never initialize its content provider, making newLogger() throw.
    init = re.search(r"^\.method [^\n]* constructor <init>\(\)V\n[\s\S]*?^\.end method",
                     hooks, flags=re.MULTILINE)
    if not init or "AppEventsLogger;->newLogger(" not in init[0] or (
            "Ljava/lang/Object;-><init>()V" not in init[0]):
        raise ValueError("Unexpected event tracker constructor")
    hooks = hooks[:init.start()] + init[0].splitlines()[0] + """
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method""" + hooks[init.end():]
    tracker.write_text(hooks, encoding="utf-8")
    callback = folder / "rct$3.smali"
    lines = callback.read_text(encoding="utf-8").splitlines()
    callback.write_text("\n".join(line for line in lines if "->initCrashlytics()V" not in line)
                        + "\n", encoding="utf-8")
    reader = folder / "ZipHelper.smali"
    reader.write_text(close_extracted_archives(reader.read_text(encoding="utf-8")), encoding="utf-8")
    store.patch_client(folder)
    run("java", "-Xmx900m", "-jar", apktool, "b", main, "-o", tmp / "clean.apk")
    with ZipFile(tmp / "clean.apk") as z:
        client = z.read("classes.dex")

    original = decode("base", base.read("classes3.dex"))
    server = decode("server", (tmp / "classes.dex").read_bytes())
    target = original / "smali" / PACKAGE
    store.remove_adapter_shop(target)
    # Reuse the offline base's own pack generator after its extraction worker
    # finishes. Some guest runtimes retain download flags after cache loss.
    assets = target / "Assets.smali"
    factory = ".method private static synthesize(Ljava/io/File;Ljava/lang/String;)[B"
    raw = assets.read_text(encoding="utf-8")
    if raw.count(factory) != 1:
        raise ValueError("Unexpected offline pack generator")
    assets.write_text(raw.replace(factory, factory.replace("private ", "")), encoding="utf-8")
    worker = target / "Assets$1.smali"
    raw = worker.read_text(encoding="utf-8")
    unpack = "    invoke-static {}, Lcom/atari/mobile/rct4m/Assets;->access$000()V"
    if raw.count(unpack) != 1:
        raise ValueError("Unexpected extraction worker")
    worker.write_text(raw.replace(unpack, unpack +
        "\n    invoke-static {}, Lcom/atari/mobile/rct4m/OfflineServer;->finishTextures()V"), encoding="utf-8")
    state = target / "State.smali"
    raw = state.read_text(encoding="utf-8")
    signature = ".method static declared-synchronized write(Ljava/lang/String;Ljava/lang/String;)V"
    begin = raw.index(signature) + len(signature)
    stop = raw.index(".end method", begin)
    state.write_text(raw[:begin] + """
    .locals 0
    invoke-static {p0, p1}, Lcom/atari/mobile/rct4m/OfflineProgress;->write(Ljava/lang/String;Ljava/lang/String;)V
    return-void
""" + raw[stop:], encoding="utf-8")
    modules = target / "Modules.smali"
    raw = patch_scenario_config(patch_new_park(modules.read_text(encoding="utf-8")))
    raw = world_labels.patch(raw)
    begin = raw.index(".method static configJson()")
    stop = raw.index(".end method", begin)
    anchor = "    :try_end_6"
    if raw[begin:stop].count(anchor + "\n") != 1:
        raise ValueError("Unexpected configuration builder")
    pos = raw.index(anchor, begin)
    modules.write_text(raw[:pos] + """    invoke-static {v1}, Lcom/atari/mobile/rct4m/OfflineProgress;->config(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
""" + raw[pos:], encoding="utf-8")
    for name in ("OfflineServer.smali", "OfflineServer$1.smali"):
        (target / name).unlink()
    for path in (server / "smali").rglob("*.smali"):
        dest = original / path.relative_to(server)
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as f:
            f.write(path.read_bytes())
    run("java", "-jar", apktool, "b", original, "-o", tmp / "combined.apk")
    with ZipFile(tmp / "combined.apk") as z:
        return client, z.read("classes.dex")


def sign(tmp, tools, output):
    folder = ROOT / ".private"
    folder.mkdir(mode=0o700, exist_ok=True)
    key = folder / "park.p12"
    pwd = folder / "password"
    if pwd.exists() and not key.is_file():
        raise SystemExit("Restore the matching .private/park.p12 before building an update.")
    if not key.exists() and not pwd.exists():
        with pwd.open("x", encoding="ascii") as f:
            f.write(secrets.token_hex(24))
        pwd.chmod(0o600)
    if not pwd.is_file():
        raise SystemExit("Restore .private/password for this signing key.")
    env = dict(os.environ, PARK_PASSWORD=pwd.read_text(encoding="ascii").strip())
    if not key.exists():
        run("keytool", "-genkeypair", "-keystore", key, "-storetype", "PKCS12",
            "-storepass:env", "PARK_PASSWORD", "-alias", "park", "-keyalg", "RSA",
            "-keysize", "3072", "-validity", "10000", "-dname", "CN=Local Park", env=env)
    align = tools / ("zipalign.exe" if os.name == "nt" else "zipalign")
    run(align, "4", tmp / "unsigned.apk", tmp / "aligned.apk")
    signer = tools / "lib/apksigner.jar"
    run("java", "-jar", signer, "sign", "--ks", key, "--ks-pass", "env:PARK_PASSWORD",
        "--v4-signing-enabled", "false", "--out", tmp / "signed.apk", tmp / "aligned.apk", env=env)
    run("java", "-jar", signer, "verify", "--verbose", tmp / "signed.apk")
    (tmp / "signed.apk").replace(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--apktool", type=Path, required=True)
    parser.add_argument("--tools", type=Path, required=True, help="Android build-tools folder")
    parser.add_argument("--android-jar", type=Path, required=True)
    parser.add_argument("--unlimited", action="store_true", help="Keep the base sandbox economy")
    parser.add_argument("--silent", action="store_true", help="Request the OpenAL null output backend")
    parser.add_argument("--no-water", action="store_true", help="Skip drawing water on legacy ARM emulators")
    parser.add_argument("--modern", action="store_true", help="Enable park music, effects and water rendering")
    parser.add_argument("--scenario-preview", action="store_true",
                        help="Try early missions on a separate disposable emulator, requires --modern")
    args = parser.parse_args()
    if args.scenario_preview and not args.modern:
        parser.error("--scenario-preview requires --modern")
    if args.modern and (args.silent or args.no_water or args.unlimited):
        parser.error("--modern requires the standard economy, sound and water")
    sha = digest(args.base)
    if sha == ORIGINAL:
        parser.error("Stock 1.13.5 lacks the offline adapter and expansion data. See README.")
    if sha != BASE:
        parser.error("Unknown base SHA-256. No changes made.")
    out = ROOT / "build"
    out.mkdir(exist_ok=True)
    output = out / ("Park-Sandbox.apk" if args.unlimited else "Park-Local.apk")
    if args.silent:
        output = output.with_name(output.stem + "-Silent.apk")
    if args.no_water:
        output = output.with_name(output.stem + "-NoWater.apk")
    if args.modern:
        output = out / ("RCT4-Mission-Preview.apk" if args.scenario_preview else "RCT4-Offline.apk")
    with tempfile.TemporaryDirectory(dir=out) as work:
        tmp = Path(work)
        with ZipFile(args.base) as base:
            client, dex = assemble(tmp, base, args.apktool, args.tools, args.android_jar, args.scenario_preview)
            with ZipFile(tmp / "unsigned.apk", "w") as z:
                if args.scenario_preview:
                    # The installer allowlist deliberately rejects this extra entry.
                    z.writestr("assets/mission-preview.txt", b"Disposable test profile only\n")
                if args.modern:
                    z.writestr("assets/park-audio.conf", MODERN_AUDIO)
                elif args.silent:
                    z.writestr("assets/park-audio.conf", b"[general]\ndrivers = null\n")
                for item in base.infolist():
                    name = item.filename
                    if name.startswith("META-INF/"):
                        continue
                    if name == "classes.dex":
                        data = client
                    elif name == "resources.arsc":
                        data = label_resources(base.read(item))
                    elif name == "AndroidManifest.xml":
                        data = remove_billing(base.read(item))
                    elif name == "classes3.dex":
                        data = dex
                    elif name == "lib/armeabi/librct.so":
                        data = base.read(item)
                        if args.modern:
                            data = modern_engine(data)
                        elif args.silent:
                            data = omit_ambient_audio(prefer_null_audio(data))
                        if args.no_water:
                            data = omit_water_batch(data)
                    elif name == "assets/rct4m_variant.txt" and not args.unlimited:
                        data = b"standard"
                    else:
                        data = base.read(item)
                    data = store.patch_asset(name, data)
                    method = ZIP_STORED if item.compress_type == ZIP_STORED else ZIP_DEFLATED
                    z.writestr(name, data, compress_type=method)
        sign(tmp, args.tools, output)
    print(output, digest(output))


if __name__ == "__main__":
    main()
