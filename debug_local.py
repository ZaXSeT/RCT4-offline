"""Local debugger checks. No emulator, credentials or deployment required."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile
import zlib

ROOT = Path(__file__).resolve().parent
REQUIRED = (
    "AndroidManifest.xml", "resources.arsc", "classes.dex", "classes2.dex",
    "classes3.dex", "lib/armeabi/librct.so", "assets/obb/main.168.obb",
    "assets/rct4m_variant.txt",
)


def _commands(name, success, *commands):
    for args in commands:
        try:
            result = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=120)
        except FileNotFoundError:
            return "warn", name, f"{Path(args[0]).name} not found on PATH"
        except subprocess.TimeoutExpired:
            return "fail", name, "Timed out after 120 seconds"
        except OSError as exc:
            return "fail", name, f"Could not start {Path(args[0]).name} ({exc.errno})"
        if result.returncode:
            # Keep local paths, test data and raw tool output out of shared reports.
            return "fail", name, f"{Path(args[0]).name} exited with code {result.returncode}"
    return "pass", name, success


def _apk(path):
    name = "Game APK contents"
    if not path.is_file():
        return "fail", name, "APK file not found"
    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) != len(set(archive.namelist())):
                return "fail", name, "Duplicate archive entries"
            if sum(item.file_size for item in entries) > 512 * 1024 * 1024:
                return "fail", name, "Unpacked APK exceeds the 512 MiB inspection limit"
            for entry in REQUIRED:
                if entry not in archive.NameToInfo or not archive.getinfo(entry).file_size:
                    return "fail", name, f"Missing or empty {entry}"
            if archive.testzip() is not None:
                return "fail", name, "Archive CRC check failed"
            with archive.open("classes3.dex") as dex:
                if b"Lcom/atari/mobile/rct4m/ParkHttp;" not in dex.read(4 * 1024 * 1024):
                    return "fail", name, "Local HTTP server class not found"
            return "pass", name, "Archive CRCs, ARM32 engine, expansion and server entries checked"
    except (OSError, BadZipFile, RuntimeError, EOFError, zlib.error, ValueError):
        return "fail", name, "Unreadable or damaged APK archive"


def run(apk: Path | None = None, tools: Path | None = None,
        json_jar: Path | None = None) -> list[tuple[str, str, str]]:
    from os import pathsep
    with TemporaryDirectory() as classes:
        java = _commands("Java HTTP tests", "Request and response checks passed",
                         ["javac", "-d", classes, "src/ParkHttp.java", "tests/ParkHttpTest.java"],
                         ["java", "-ea", "-cp", classes, "com.atari.mobile.rct4m.ParkHttpTest"])
        economy = ("skip", "Offline economy", "Supply --json-jar to run the Java park tests")
        if json_jar:
            jar = str(json_jar.resolve())
            economy = _commands("Offline economy", "Income, limits, prices, scenarios, goals, pond and save checks passed",
                                ["javac", "-cp", jar, "-d", classes, "src/ParkRules.java",
                                 "src/ParkFiles.java", "src/TextureCache.java", "src/ParkScenarios.java",
                                 "src/OfflineProgress.java", "tests/ParkRulesTest.java", "tests/ParkScenariosTest.java",
                                 "src/ParkCatalog.java", "src/StarterPond.java", "tests/StarterPondTest.java",
                                 "src/ParkWorld.java", "tests/ParkWorldTest.java",
                                 "src/ParkLabels.java", "tests/ParkLabelsTest.java",
                                 "src/ParkGoals.java", "tests/ParkGoalsTest.java",
                                 "preview/MissionPreview.java", "tests/MissionPreviewTest.java",
                                 "preview/MissionTransfer.java", "preview/MissionTemplates.java",
                                 "tests/MissionTemplatesTest.java",
                                 "tests/OfflineProgressTest.java", *sorted((ROOT / "tests/fixtures").rglob("*.java"))],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.ParkRulesTest"],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.OfflineProgressTest"],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.StarterPondTest"],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.ParkWorldTest"],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.ParkLabelsTest"],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.ParkGoalsTest"],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.MissionTemplatesTest"],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.MissionPreviewTest"],
                                ["java", "-ea", "-cp", classes + pathsep + jar,
                                 "com.atari.mobile.rct4m.ParkScenariosTest"])
        labels = _commands("Label buffers", "Reuse, size limits and thread isolation passed",
                           ["javac", "-d", classes, "src/LabelBuffers.java", "tests/LabelBuffersTest.java"],
                           ["java", "-ea", "-cp", classes, "com.atari.mobile.rct4m.LabelBuffersTest"])
    results = [
        java,
        economy,
        labels,
        _commands("Python tests", "Unit tests passed",
                  [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"]),
        _commands("Worker tests", "Simulated snapshot checks passed",
                  ["node", "--test", "cloud/worker.test.mjs"]),
        _commands("Progress chart", "SVG matches the status data",
                  [sys.executable, "scripts/progress.py", "--check"]),
    ]
    if apk is None:
        results.append(("skip", "Game APK contents", "No game APK supplied"))
    else:
        results.append(_apk(apk))
    if results[-1][0] != "pass":
        results.append(("skip", "APK signature", "Requires a readable game build"))
    elif tools is None:
        results.append(("skip", "APK signature", "No Android Build Tools folder supplied"))
    elif not (tools / "lib/apksigner.jar").is_file():
        results.append(("fail", "APK signature", "Build Tools folder lacks lib/apksigner.jar"))
    else:
        results.append(_commands("APK signature", "apksigner verified the package",
                                 ["java", "-jar", (tools / "lib/apksigner.jar").resolve(),
                                  "verify", apk.resolve()]))
    return results
