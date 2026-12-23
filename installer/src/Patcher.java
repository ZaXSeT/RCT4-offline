package dev.zaxset.rct4offline.installer;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FilterOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.Set;
import java.util.zip.CRC32;
import java.util.zip.GZIPInputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipOutputStream;

/** Apply a bundled RCTP1001 patch to the caller's verified base APK. */
public final class Patcher {
    private static final int MAX_ENTRY = 20 * 1024 * 1024;
    private static final int BUFFER = 64 * 1024;
    private static final String AUDIO = "assets/park-audio.conf";

    private Patcher() {}

    /** The output is a disposable staging file. This method closes the patch stream. */
    public static void apply(File base, InputStream delta, File unsigned) throws IOException {
        if (base.getCanonicalFile().equals(unsigned.getCanonicalFile())) {
            throw new IOException("The patch output must be separate from the base APK");
        }
        boolean complete = false;
        try {
            try (ZipFile source = new ZipFile(base);
                 DataInputStream patch = new DataInputStream(new BufferedInputStream(
                         new GZIPInputStream(delta, BUFFER), BUFFER));
                 CountingStream bytes = new CountingStream(new BufferedOutputStream(
                         new FileOutputStream(unsigned), BUFFER));
                 ZipOutputStream zip = new ZipOutputStream(bytes)) {
                byte[] magic = new byte[8];
                patch.readFully(magic);
                if (!Arrays.equals(magic, "RCTP1001".getBytes(StandardCharsets.US_ASCII))) {
                    throw new IOException("Unknown patch format");
                }
                int count = patch.readInt();
                if (count < 0 || count > source.size() + 1) {
                    throw new IOException("Invalid patch count");
                }

                // Emit each change immediately so only one pair of entry buffers is live.
                Set<String> changed = new HashSet<>();
                for (int i = 0; i < count; i++) {
                    String name = patch.readUTF();
                    ZipEntry old = source.getEntry(name);
                    if (name.startsWith("META-INF/") || !changed.add(name)
                            || (old == null ? !AUDIO.equals(name) : old.isDirectory())) {
                        throw new IOException("Unexpected patch entry: " + name);
                    }
                    byte[] data = reconstruct(source, old, patch, name);
                    CRC32 crc = new CRC32();
                    crc.update(data);
                    int method = old == null ? ZipEntry.STORED : old.getMethod();
                    zip.putNextEntry(entry(name, method, data.length, crc.getValue(), bytes.count));
                    zip.write(data);
                    zip.closeEntry();
                }
                // Reading through EOF also verifies the gzip trailer.
                if (patch.read() != -1) {
                    throw new IOException("Unexpected data after patch records");
                }

                byte[] buffer = new byte[BUFFER];
                Enumeration<? extends ZipEntry> entries = source.entries();
                while (entries.hasMoreElements()) {
                    ZipEntry old = entries.nextElement();
                    String name = old.getName();
                    if (name.startsWith("META-INF/") || changed.contains(name)) {
                        continue;
                    }
                    zip.putNextEntry(entry(name, old.getMethod(), old.getSize(),
                            old.getCrc(), bytes.count));
                    try (InputStream in = source.getInputStream(old)) {
                        int length;
                        while ((length = in.read(buffer)) != -1) {
                            zip.write(buffer, 0, length);
                        }
                    }
                    zip.closeEntry();
                }
            }
            complete = true;
        } finally {
            if (!complete) {
                unsigned.delete();
            }
        }
    }

    private static byte[] reconstruct(ZipFile source, ZipEntry old, DataInputStream patch,
                                      String name) throws IOException {
        long oldLength = old == null ? 0 : old.getSize();
        int length = patch.readInt();
        if (oldLength < 0 || oldLength > MAX_ENTRY || length < 0 || length > MAX_ENTRY) {
            throw new IOException("Invalid patch size for " + name);
        }
        byte[] expected = new byte[32];
        patch.readFully(expected);
        int controls = patch.readInt();
        if (controls < 0 || controls > 1_000_000) {
            throw new IOException("Invalid control count for " + name);
        }
        byte[] original = new byte[(int) oldLength];
        if (old != null) {
            try (DataInputStream in = new DataInputStream(source.getInputStream(old))) {
                in.readFully(original);
            }
        }
        byte[] output = new byte[length];
        int pos = 0;
        long from = 0;
        for (int i = 0; i < controls; i++) {
            int diff = patch.readInt();
            int literal = patch.readInt();
            int seek = patch.readInt();
            if (diff < 0 || diff > length - pos || literal < 0 || literal > length - pos - diff) {
                throw new IOException("Invalid patch control for " + name);
            }
            patch.readFully(output, pos, diff);
            // bsdiff treats the source as zero outside its bounds. Byte addition wraps.
            for (int j = 0; j < diff; j++, from++) {
                if (from >= 0 && from < original.length) {
                    output[pos + j] += original[(int) from];
                }
            }
            pos += diff;
            patch.readFully(output, pos, literal);
            pos += literal;
            from += seek;
        }
        if (pos != length || !MessageDigest.isEqual(expected, sha256(output))) {
            throw new IOException("Patch verification failed for " + name);
        }
        return output;
    }

    private static byte[] sha256(byte[] data) throws IOException {
        try {
            return MessageDigest.getInstance("SHA-256").digest(data);
        } catch (NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
    }

    private static ZipEntry entry(String name, int method, long size, long crc, long offset) {
        ZipEntry result = new ZipEntry(name);
        result.setMethod(method);
        if (method == ZipEntry.STORED) {
            result.setSize(size);
            result.setCompressedSize(size);
            result.setCrc(crc);
            // Local ZIP header, UTF-8 name, then Android's 0xd935 alignment extra field.
            long start = offset + 30 + name.getBytes(StandardCharsets.UTF_8).length;
            if ((start & 3) != 0) {
                int padding = (int) (-(start + 6) & 3);
                byte[] extra = new byte[6 + padding];
                extra[0] = 0x35;
                extra[1] = (byte) 0xd9;
                extra[2] = (byte) (2 + padding);
                extra[4] = 4;
                result.setExtra(extra);
            }
        }
        return result;
    }

    private static final class CountingStream extends FilterOutputStream {
        long count;

        CountingStream(OutputStream out) {
            super(out);
        }

        @Override public void write(int value) throws IOException {
            out.write(value);
            count++;
        }

        @Override public void write(byte[] data, int offset, int length) throws IOException {
            out.write(data, offset, length);
            count += length;
        }
    }
}
