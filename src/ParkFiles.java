package com.atari.mobile.rct4m;

import java.io.*;

/** The old adapter deleted the good file on a failed rename. Never do that. */
final class ParkFiles {
    static void replace(File target, String data) throws IOException {
        File temp = File.createTempFile("park-", ".new", target.getParentFile());
        try {
            try (FileOutputStream out = new FileOutputStream(temp)) {
                out.write(data.getBytes("UTF-8"));
                out.getFD().sync();
            }
            // Android's same-directory rename replaces the old file atomically.
            if (!temp.renameTo(target)) throw new IOException("Cannot publish park file");
        } finally {
            if (temp.exists()) temp.delete();
        }
    }
}
