"""Exercise the activity-to-worker handoff with a local JVM and synthetic assets."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]

STUBS = {
    "Context": """
package android.content;
import java.io.*;
public class Context {
    private final Thread caller = Thread.currentThread();
    public Context getApplicationContext() { return this; }
    public String getPackageName() { return "test"; }
    public File getFilesDir() {
        // In this fixture only texture recovery and preparation need the cache.
        assert Thread.currentThread() != caller;
        return new File(".").getAbsoluteFile();
    }
    public Context getAssets() { return this; }
    public InputStream open(String name) throws IOException { throw new FileNotFoundException(); }
}""",
    "SystemClock": """
package android.os;
public class SystemClock {
    public static long elapsedRealtime() { return System.nanoTime() / 1000000L; }
}""",
    "Log": """
package android.util;
public class Log {
    public static void i(String tag, String msg) { System.out.println(tag + " " + msg); }
    public static void w(String tag, String msg, Throwable... ex) { i(tag, msg); }
    public static void e(String tag, String msg, Throwable... ex) { throw new AssertionError(msg); }
}""",
    "ErrnoException": "package android.system; public class ErrnoException extends Exception {}",
    "Os": """package android.system; public class Os {
    public static void setenv(String k, String v, boolean overwrite) throws ErrnoException {}
}""",
    "StartupTest": r"""
package com.atari.mobile.rct4m;
import android.content.Context;
import java.io.*;
import java.net.*;
import java.util.Map;

class ParkMusic { static void start(Context ctx) {} static void ready() {} }
class ParkCatalog { static String templates(String raw) { return raw; } }
class ParkWorld {
    static String adapt(String value, File dir) { return value; }
    static String restoreValue(String value) { return value; }
}
class StarterPond { static void enable() {} }
class OfflineProgress {
    static int calls;
    static void start(Context ctx) {
        assert Thread.currentThread() == StartupTest.activity;
        calls++;
    }
    static String health(Context ctx) { return "{}"; }
    static boolean hasSave() { return false; }
}
class Assets {
    static int calls;
    static void unpackInBackground() {
        assert Thread.currentThread() != StartupTest.activity;
        assert OfflineProgress.calls == 1;
        assert new File("Bundle/Tycoon/Textures/buildings/hostel/spritesheet.png").isFile();
        calls++;
        if (StartupTest.fail) throw new IllegalStateException();
        OfflineServer.finishTextures();
    }
    static byte[] synthesize(File files, String name) { return null; }
    static boolean serve(Socket client, String path) { return false; }
}
class Modules {
    static String respond(String name, Map<String,String> fields) {
        assert Assets.calls == 1;
        return "{}";
    }
}
public class StartupTest {
    static Thread activity;
    static boolean fail;
    public static void main(String[] args) throws Exception {
        activity = Thread.currentThread();
        fail = args.length > 0;
        Context ctx = new Context();
        OfflineServer.start(ctx);
        OfflineServer.start(ctx);
        assert OfflineProgress.calls == 1;
        java.lang.reflect.Field field = OfflineServer.class.getDeclaredField("listener");
        field.setAccessible(true);
        ServerSocket listener = (ServerSocket)field.get(null);
        for (int i = 0; i < 2; i++) {
            try (Socket s = new Socket(listener.getInetAddress(), listener.getLocalPort())) {
                s.setSoTimeout(5000);
                s.getOutputStream().write("GET /?module=v3PushState HTTP/1.1\r\n\r\n".getBytes("US-ASCII"));
                BufferedReader reply = new BufferedReader(new InputStreamReader(s.getInputStream()));
                assert "HTTP/1.1 200 OK".equals(reply.readLine());
            }
        }
    }
}""",
}


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK required")
class ServerStartupTests(unittest.TestCase):
    def test_repair_before_first_request_and_survive_unpack_worker_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name, source in STUBS.items():
                (folder / (name + ".java")).write_text(source, encoding="utf-8")
            # Use an ephemeral loopback port so a running game is never involved.
            server = (ROOT / "src/OfflineServer.java").read_text(encoding="utf-8")
            self.assertEqual(server.count("int PORT = 8192;"), 1)
            (folder / "OfflineServer.java").write_text(
                server.replace("int PORT = 8192;", "int PORT = 0;"), encoding="utf-8")
            subprocess.run(["javac", "--release", "8", "-d", tmp, ROOT / "src/TextureCache.java",
                            ROOT / "src/ParkHttp.java", *folder.glob("*.java")], check=True, timeout=40)
            cache = folder / "Bundle/Tycoon/Textures/buildings"
            cache.mkdir(parents=True)
            with ZipFile(cache / "hostel.zip", "w") as archive:
                archive.writestr("hostel/spritesheet.png", b"synthetic")
            for args in ([], ["fail"]):
                with self.subTest(failed_unpack=bool(args)):
                    result = subprocess.check_output(
                        ["java", "-ea", "-cp", tmp, "com.atari.mobile.rct4m.StartupTest", *args],
                        cwd=tmp, timeout=20, text=True)
                    timings = [line for line in result.splitlines() if line.startswith("ParkLocal Startup ")]
                    phases = ["audio", "progress", "listener", "recovery"]
                    if not args:
                        phases.append("textures")
                    self.assertEqual([line.split()[2] for line in timings], phases + ["firstPush"])
                    for line in timings:
                        self.assertRegex(line, r"^ParkLocal Startup \w+ [0-9]+ ms$")
                    self.assertEqual("Could not start texture extraction" in result, bool(args))
                    (cache / "hostel/spritesheet.png").unlink()
