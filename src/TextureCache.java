package com.atari.mobile.rct4m;

import java.io.*;
import java.util.zip.CRC32;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** Finish interrupted extraction of cached building sheets, without touching saves. */
final class TextureCache {
    private static final int MAX_BYTES = 16 * 1024 * 1024;

    static int recover(File files) throws IOException {
        File root = new File(files.getCanonicalFile(), "Bundle/Tycoon/Textures/buildings");
        if (!root.equals(root.getCanonicalFile())) return 0;
        int repaired = 0;
        // The starter park downloads these individual archives separately from
        // the versioned, multi-building packs. Never scan or extract other ZIPs.
        long remaining = 48L * 1024 * 1024;
        for (String dir : new String[]{"hostel", "ice_cream_stand", "gift_shop", "road_1"}) {
            File pack = new File(root, dir + ".zip");
            File folder = new File(root, dir);
            try {
                if (!pack.isFile() || pack.length() > MAX_BYTES || !pack.equals(pack.getCanonicalFile())
                        || !folder.equals(folder.getCanonicalFile())) continue;
                try (ZipFile zip = new ZipFile(pack)) {
                    if (zip.size() > 64) continue;
                    java.util.Enumeration<? extends ZipEntry> items = zip.entries();
                    while (items.hasMoreElements()) {
                        ZipEntry item = items.nextElement();
                        String name = item.getName();
                        if (!name.matches(dir + "/(spritesheet[0-9]*\\.png|[a-zA-Z0-9_-]+\\.json)"))
                            continue;
                        File sheet = new File(root, name);
                        if (!sheet.equals(sheet.getCanonicalFile()) || item.getSize() <= sheet.length()
                                || item.getSize() > remaining || item.getSize() > MAX_BYTES) continue;
                        if (!folder.isDirectory() && !folder.mkdir()) break;
                        remaining -= item.getSize();
                        if (repair(sheet, zip, item)) repaired++;
                    }
                }
            } catch (IOException ignored) {
                // An incomplete archive cannot supply a replacement. Leave it alone.
            }
        }
        return repaired;
    }

    private static boolean repair(File file, ZipFile zip, ZipEntry entry) throws IOException {
        long prior = file.length();
        if (entry.getSize() <= prior || entry.getSize() > MAX_BYTES) return false;
        File temp = File.createTempFile("recover-", ".tmp", file.getParentFile());
        try {
            CRC32 crc = new CRC32();
            long total = 0;
            try (InputStream source = zip.getInputStream(entry);
                 DataInputStream existing = prior == 0 ? null : new DataInputStream(new FileInputStream(file));
                 OutputStream out = new FileOutputStream(temp)) {
                byte[] part = new byte[32768];
                byte[] check = new byte[part.length];
                int n;
                while ((n = source.read(part)) != -1) {
                    if (total + n > entry.getSize()) return false;
                    if (total < prior) {
                        int match = (int)Math.min(prior - total, n);
                        existing.readFully(check, 0, match);
                        for (int i = 0; i < match; i++) if (part[i] != check[i]) return false;
                    }
                    out.write(part, 0, n);
                    crc.update(part, 0, n);
                    total += n;
                }
            }
            return total == entry.getSize() && crc.getValue() == entry.getCrc()
                    && file.length() == prior && temp.renameTo(file);
        } finally {
            temp.delete();
        }
    }
}
