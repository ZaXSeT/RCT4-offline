package com.atari.mobile.rct4m;

import java.io.*;
import java.net.*;
import java.util.*;

/** One local HTTP request per connection. The game uses URL-encoded RPC. */
final class ParkHttp {
    static final int MAX_BODY = 8 * 1024 * 1024;
    static final int MAX_HEAD = 65536;
    final Map<String,String> fields = new HashMap<>();
    String path;
    private int remaining = MAX_HEAD;

    private String line(InputStream input) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        while (--remaining >= 0) {
            int b = input.read();
            if (b < 0) throw new EOFException();
            if (b == 10) return bytes.toString("UTF-8").trim();
            bytes.write(b);
        }
        throw new IOException("Request header too large");
    }

    private void form(String data) throws IOException {
        int offset = 0;
        while (offset < data.length()) {
            int end = data.indexOf('&', offset);
            if (end < 0) end = data.length();
            String pair = data.substring(offset, end);
            int sep = pair.indexOf('=');
            if (sep > 0) {
                if (fields.size() >= 256) throw new IOException("Too many fields");
                fields.put(URLDecoder.decode(pair.substring(0, sep), "UTF-8"),
                           URLDecoder.decode(pair.substring(sep + 1), "UTF-8"));
            }
            offset = end + 1;
        }
    }

    ParkHttp(InputStream source) throws IOException {
        DataInputStream in = new DataInputStream(new BufferedInputStream(source));
        String[] start = line(in).split(" ", 3);
        if (start.length != 3 || !(start[0].equals("GET") || start[0].equals("POST"))
                || !start[1].startsWith("/") || !start[2].startsWith("HTTP/1."))
            throw new IOException("Unsupported request");
        int length = 0;
        boolean hasLength = false;
        for (;;) {
            String header = line(in);
            if (header.isEmpty()) break;
            int colon = header.indexOf(':');
            if (colon <= 0) throw new IOException("Invalid header");
            String key = header.substring(0, colon).trim();
            String value = header.substring(colon + 1).trim();
            if (key.equalsIgnoreCase("Content-Length")) {
                if (hasLength) throw new IOException("Repeated length");
                length = Integer.parseInt(value);
                if (length < 0 || length > MAX_BODY) throw new IOException("Invalid length");
                hasLength = true;
            }
            if (key.equalsIgnoreCase("Transfer-Encoding") || key.equalsIgnoreCase("Origin")
                    || (key.equalsIgnoreCase("Host") && !value.equals("127.0.0.1:8192")
                        && !value.equals("127.0.0.1")))
                throw new IOException("Unsupported header");
        }
        int mark = start[1].indexOf('?');
        path = mark < 0 ? start[1] : start[1].substring(0, mark);
        if (mark >= 0) form(start[1].substring(mark + 1));
        byte[] body = new byte[length];
        in.readFully(body);
        form(new String(body, "UTF-8"));
    }

    static void reply(OutputStream out, String status, String json) throws IOException {
        byte[] bytes = json.getBytes("UTF-8");
        out.write(("HTTP/1.1 " + status + "\r\nContent-Type: application/json\r\n"
                + "Cache-Control: no-store\r\nContent-Length: " + bytes.length
                + "\r\nConnection: close\r\n\r\n").getBytes("US-ASCII"));
        out.write(bytes);
        out.flush();
    }
}
