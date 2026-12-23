// Single-owner, optional backups. This Worker never takes game traffic.
import { timingSafeEqual } from "node:crypto";

const limit = 8 * 1024 * 1024;
const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
const reply = (status, body = {}) => Response.json(body, {
  status, headers: { "Cache-Control": "private, no-store" }
});

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol !== "https:" || url.search) return reply(400);
    if (!env.PARK_TOKEN || env.PARK_TOKEN.length < 32 || !env.PARKS) return reply(503);
    const bytes = new TextEncoder();
    const expected = bytes.encode("Bearer " + env.PARK_TOKEN);
    const provided = bytes.encode(request.headers.get("Authorization") || "");
    if (provided.length !== expected.length || !timingSafeEqual(provided, expected))
      return reply(401);

    if (url.pathname === "/v1/parks" && request.method === "POST") {
      const size = Number(request.headers.get("Content-Length"));
      if (!Number.isInteger(size) || size < 1 || size > limit) return reply(413);
      if (request.headers.get("Content-Type") !== "application/json" ||
          request.headers.has("Content-Encoding")) return reply(415);
      const data = await request.arrayBuffer();
      if (data.byteLength !== size) return reply(400);
      try {
        const snapshot = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(data));
        const park = snapshot?.park;
        if (!isObject(snapshot) || snapshot.format !== 1 || !isObject(park) ||
            !isObject(park.park_info) || !isObject(park.player_data) ||
            !(Array.isArray(park.buildings_data) || isObject(park.buildings_data)))
          return reply(422);
      } catch {
        return reply(400);
      }
      const id = crypto.randomUUID();
      await env.PARKS.put("v1:" + id, data, { expirationTtl: 30 * 86400 });
      return reply(201, { id });
    }
    const path = url.pathname.match(/^\/v1\/parks\/([a-f0-9-]{36})$/);
    if (path && request.method === "GET") {
      const data = await env.PARKS.get("v1:" + path[1], "arrayBuffer");
      if (data) return new Response(data, { headers: {
        "Content-Type": "application/json", "Cache-Control": "private, no-store"
      } });
    }
    return reply(404);
  }
};
