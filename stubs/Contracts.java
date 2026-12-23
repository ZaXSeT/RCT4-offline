package com.atari.mobile.rct4m;
import java.net.Socket;
import java.util.Map;

// Compile-time declarations only. Runtime implementations come from the local input.
final class Assets {
    static native void unpackInBackground();
    static native byte[] synthesize(java.io.File textures, String filename);
    static native boolean serve(Socket socket, String path);
}
final class Modules {
    static native String respond(String module, Map<String,String> fields);
    static native boolean unlimited();
}
