package com.atari.mobile.rct4m;

import java.nio.ByteBuffer;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.Set;
import java.util.concurrent.FutureTask;

public final class LabelBuffersTest {
    public static void main(String[] args) throws Exception {
        Set<ByteBuffer> seen = Collections.newSetFromMap(new IdentityHashMap<>());
        for (int i = 1; i <= 2048; ++i) {
            int width = 1 + (i * 17 % 512);
            int height = 1 + (i * 31 % 256);
            int size = width * height;
            ByteBuffer mask = LabelBuffers.acquire(size);
            assert mask.isDirect() && mask.position() == 0 && mask.limit() == size;
            assert mask.capacity() >= size;
            mask.put(0, (byte)i).put(size - 1, (byte)i);
            mask.position(size);
            seen.add(mask);
        }
        assert seen.size() <= 80 && seen.size() > 1;
        ByteBuffer[] active = new ByteBuffer[8];
        for (int slot = 0; slot < active.length; ++slot)
            active[slot] = LabelBuffers.acquire(300).put((byte)slot);
        for (int i = 0; i < active.length; ++i) assert active[i].get(0) == (byte)i;
        assert LabelBuffers.acquire(301) == active[0];
        assert LabelBuffers.acquire(131073).capacity() == 131073;
        assert LabelBuffers.acquire(0).remaining() == 0;
        FutureTask<ByteBuffer> other = new FutureTask<>(() -> LabelBuffers.acquire(300));
        new Thread(other).start();
        for (ByteBuffer mask : active) assert other.get() != mask;
    }
}
