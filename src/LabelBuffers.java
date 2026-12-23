package com.atari.mobile.rct4m;

import java.nio.Buffer;
import java.nio.ByteBuffer;

/** Reuse alpha masks on the render thread instead of allocating per label. */
public final class LabelBuffers {
    private static final int FIRST = 8;
    private static final int LAST = 17;
    private static final int SLOTS = 8;
    private final ByteBuffer[][] buffers = new ByteBuffer[LAST - FIRST + 1][SLOTS];
    private final int[] next = new int[buffers.length];
    private static final ThreadLocal<LabelBuffers> LOCAL = new ThreadLocal<LabelBuffers>() {
        @Override protected LabelBuffers initialValue() { return new LabelBuffers(); }
    };

    private LabelBuffers() {}

    // The pinned renderer copies the mask synchronously, using width and height.
    // Do not hand these buffers to async consumers or retain them across frames.
    public static ByteBuffer acquire(int bytes) {
        if (bytes <= 0 || bytes > (1 << LAST)) return ByteBuffer.allocateDirect(bytes);
        LabelBuffers pool = LOCAL.get();
        int exponent = Math.max(FIRST, 32 - Integer.numberOfLeadingZeros(bytes - 1));
        int group = exponent - FIRST;
        int slot = pool.next[group];
        pool.next[group] = (slot + 1) % SLOTS;
        ByteBuffer value = pool.buffers[group][slot];
        if (value == null) {
            value = ByteBuffer.allocateDirect(1 << exponent);
            pool.buffers[group][slot] = value;
        }
        // Buffer return types are compatible with the legacy Android APIs.
        ((Buffer)value).clear().limit(bytes);
        return value;
    }
}
