package android.content;

/** JVM test double. Never included in the APK. */
public class Context {
    public static final int MODE_PRIVATE = 0;
    public final SharedPreferences store = new SharedPreferences();
    public SharedPreferences getSharedPreferences(String name, int mode) {
        assert name.equals("rct") && mode == MODE_PRIVATE;
        return store;
    }
    public java.io.File getFilesDir() {
        return new java.io.File(System.getProperty("java.io.tmpdir"), "absent-test-textures");
    }
    public String getPackageName() { return "com.atari.mobile.rct4m"; }
}
