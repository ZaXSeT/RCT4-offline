package com.atari.mobile.rct4m;

import java.io.*;
import java.util.ArrayDeque;
import java.util.regex.Pattern;
import java.util.zip.CRC32;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** Finish interrupted extraction of cached building sheets, without touching saves. */
final class TextureCache {
    private static final int MAX_BYTES = 16 * 1024 * 1024;
    private static final Pattern ENTRY = Pattern.compile("spritesheet[0-9]*\\.png|[a-zA-Z0-9_-]+\\.json");

    private static final String[] STARTERS = {"hostel", "ice_cream_stand", "gift_shop", "road_1"};
    private static final String[] PACKS = STARTERS;

    interface Generator {
        byte[] create(File textures, String filename) throws IOException;
    }

    private static boolean complete(ZipFile archive, String dir) {
        if (archive.size() > 64) return false;
        String prefix = dir + "/";
        String id = "road_1".equals(dir) ? "road_1_0" : dir;
        if (!present(archive, prefix + id + ".json")) return false;
        // The starter views use the unnumbered sheet. Some mission rides
        // instead start at sheet 2 and reference more than one atlas.
        boolean found = false;
        java.util.Enumeration<? extends ZipEntry> entries = archive.entries();
        while (entries.hasMoreElements()) {
            String name = entries.nextElement().getName();
            if (!name.startsWith(prefix + "spritesheet")) continue;
            String suffix = name.substring(prefix.length());
            if (!suffix.matches("spritesheet[0-9]*\\.(png|json)")) continue;
            String stem = name.substring(0, name.lastIndexOf('.'));
            if (!present(archive, stem + ".png") || !present(archive, stem + ".json")) return false;
            found = true;
        }
        return found && (!java.util.Arrays.asList(STARTERS).contains(dir)
                || present(archive, prefix + "spritesheet.png"));
    }

    private static boolean present(ZipFile archive, String name) {
        ZipEntry entry = archive.getEntry(name);
        return entry != null && entry.getSize() > 0 && entry.getSize() <= MAX_BYTES;
    }

    // If a guest still has download flags but lost its cache, the client never
    // requests these ZIPs again. Generate only absent packs from local sheets.
    static int prepare(File files, Generator generator) throws IOException {
        File root = new File(files.getCanonicalFile(), "Bundle/Tycoon/Textures/buildings");
        if (!root.equals(root.getCanonicalFile()) || !root.isDirectory()) return 0;
        File source = new File(root, "buildings_0_v16");
        if (!source.equals(source.getCanonicalFile()) || !source.isDirectory()) return 0;
        boolean created = false;
        for (String dir : PACKS) {
            File pack = new File(root, dir + ".zip");
            if (pack.exists() || !pack.equals(pack.getCanonicalFile())) continue;
            try {
                byte[] data = generator.create(root.getParentFile(), dir + "_high.zip");
                if (data == null || data.length == 0 || data.length > MAX_BYTES) continue;
                File temp = File.createTempFile("starter-", ".tmp", root);
                try {
                    try (OutputStream stream = new FileOutputStream(temp)) {
                        stream.write(data);
                    }
                    // Do not publish a partial archive or an unrelated pack.
                    try (ZipFile archive = new ZipFile(temp)) {
                        if (!complete(archive, dir)) continue;
                    }
                    if (!pack.exists() && temp.renameTo(pack)) created = true;
                } finally {
                    temp.delete();
                }
            } catch (IOException ignored) {
                // Allow other starter packs to finish and retry on a later launch.
            }
        }
        return created ? recover(files) : 0;
    }

    static int available(File files) {
        int count = 0;
        File root = new File(files, "Bundle/Tycoon/Textures/buildings");
        for (String dir : STARTERS) {
            File folder = new File(root, dir);
            if (new File(folder, "spritesheet.png").length() > 0
                    && new File(folder, "spritesheet.json").length() > 0) count++;
        }
        return count;
    }

    static int recover(File files) throws IOException {
        File root = new File(files.getCanonicalFile(), "Bundle/Tycoon/Textures/buildings");
        if (!root.equals(root.getCanonicalFile())) return 0;
        int repaired = 0;
        // Only check explicitly selected individual building archives. Never
        // scan versioned packs or accept arbitrary names from a park save.
        long remaining = 48L * 1024 * 1024;
        for (String dir : PACKS) {
            File pack = new File(root, dir + ".zip");
            File folder = new File(root, dir);
            try {
                if (!pack.isFile() || pack.length() > MAX_BYTES || !pack.equals(pack.getCanonicalFile())
                        || !folder.equals(folder.getCanonicalFile())) continue;
                try (ZipFile zip = new ZipFile(pack)) {
                    if (zip.size() > 64) continue;
                    String prefix = dir + "/";
                    ArrayDeque<ZipEntry> pending = new ArrayDeque<>();
                    java.util.Enumeration<? extends ZipEntry> items = zip.entries();
                    while (items.hasMoreElements()) {
                        ZipEntry item = items.nextElement();
                        String name = item.getName();
                        if (!name.startsWith(prefix) || !ENTRY.matcher(name).region(prefix.length(), name.length()).matches())
                            continue;
                        long size = item.getSize();
                        if (size > 0 && size <= new File(root, name).length()) continue;
                        // Some archives list the atlas before its images. Never
                        // expose new descriptors while a sheet is still missing.
                        if (name.endsWith(".png")) pending.addFirst(item);
                        else pending.addLast(item);
                    }
                    boolean imagesReady = true;
                    for (ZipEntry item : pending) {
                        boolean image = item.getName().endsWith(".png");
                        if (!image && !imagesReady) break;
                        File sheet = new File(root, item.getName());
                        long size = item.getSize();
                        if (size <= 0 || size > remaining || size > MAX_BYTES
                                || !sheet.equals(sheet.getCanonicalFile())) {
                            if (image) imagesReady = false;
                            continue;
                        }
                        if (!folder.isDirectory() && !folder.mkdir()) break;
                        remaining -= size;
                        if (repair(sheet, zip, item)) repaired++;
                        else if (image) imagesReady = false;
                    }
                    if (imagesReady && remaining > 0 && !present(zip, prefix + "spritesheet.png")
                            && folder.isDirectory() && complete(zip, dir)) {
                        // The legacy loader starts at the unnumbered descriptor.
                        // Fill missing early indices with descriptors from the
                        // end. Their metadata still points to the original PNGs.
                        int first = 1;
                        while (first <= 8 && !present(zip, prefix + "spritesheet" + first + ".png")) first++;
                        if (first > 8) continue;
                        int end = first;
                        while (end < 8 && present(zip, prefix + "spritesheet" + (end + 1) + ".png")) end++;
                        int count = Math.min(first, end - first + 1);
                        for (int i = count - 1; i >= 0; i--) {
                            String source = prefix + "spritesheet" + (end - count + 1 + i);
                            File image = new File(root, source + ".png");
                            ZipEntry atlas = zip.getEntry(source + ".json");
                            if (atlas.getSize() > remaining || !image.equals(image.getCanonicalFile())
                                    || image.length() != zip.getEntry(source + ".png").getSize()) break;
                            File alias = new File(folder, "spritesheet" + (i == 0 ? "" : i) + ".json");
                            if (alias.exists() || !alias.equals(alias.getCanonicalFile())) continue;
                            remaining -= atlas.getSize();
                            if (repair(alias, zip, atlas)) repaired++;
                            else break;
                        }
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
