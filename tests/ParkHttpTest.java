package com.atari.mobile.rct4m;

import java.io.*;
import java.nio.charset.StandardCharsets;

public final class ParkHttpTest {
    private static ParkHttp parse(String request) throws IOException {
        return new ParkHttp(new ByteArrayInputStream(request.getBytes(StandardCharsets.UTF_8)));
    }

    private static void reject(String input) {
        try {
            parse(input);
            throw new AssertionError("Invalid request accepted");
        } catch (IOException | IllegalArgumentException expected) { }
    }

    public static void main(String[] args) throws Exception {
        String body = "module=v3PushState&park=Kota+Baru&state=A%2BB%26C%3D";
        String base = "POST /?module=Login&id=7 HTTP/1.1\r\nHost: 127.0.0.1:8192\r\n";
        ParkHttp req = parse(base + "Content-Length: " + body.length() + "\r\n\r\n" + body);
        assert req.path.equals("/");
        assert "7".equals(req.fields.get("id"));
        assert "v3PushState".equals(req.fields.get("module"));
        assert "Kota Baru".equals(req.fields.get("park"));
        assert "A+B&C=".equals(req.fields.get("state"));
        assert parse("GET /textures/a.zip?v=2 HTTP/1.0\r\n\r\n").path.equals("/textures/a.zip");
        reject(base + "Origin: https://example.org\r\n\r\n");
        reject(base + "Transfer-Encoding: chunked\r\n\r\n");
        reject(base + "Content-Length: 7\r\n\r\nfoo");
        reject(base + "Content-Length: -1\r\n\r\n");
        reject(base + "Content-Length: 9000000\r\n\r\n");
        reject(base + "Content-Length: 0\r\nContent-Length: 0\r\n\r\n");
        reject("GET /?bad=%xx HTTP/1.1\r\n\r\n");
        reject(base + "X: " + "a".repeat(65536) + "\r\n\r\n");
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        ParkHttp.reply(out, "200 OK", "\"\u2605\"");
        assert out.toString("UTF-8").contains("Content-Length: 5\r\n");
        System.out.println("HTTP tests passed");
    }
}
