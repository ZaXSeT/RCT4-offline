import test from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.mjs";

test("private snapshot round trip with a simulated namespace", async () => {
  const db = new Map();
  const env = {
    PARK_TOKEN: crypto.randomUUID(),
    PARKS: {
      put(key, data, options) {
        assert.equal(options.expirationTtl, 2592000);
        db.set(key, data);
      },
      get: key => db.get(key)
    }
  };
  const body = JSON.stringify({ format: 1, park: {
    park_info: { park_name: "Sample" }, player_data: {}, buildings_data: []
  } });
  const url = "https://example.org/v1/parks";
  const headers = { Authorization: "Bearer " + env.PARK_TOKEN };
  const send = (path, options) => worker.fetch(new Request(url + path, options), env);
  const post = (value, length = value.length) => send("", { method: "POST", body: value,
    headers: { ...headers, "Content-Type": "application/json", "Content-Length": String(length) } });
  assert.equal((await send("")).status, 401);
  assert.equal((await post("bad")).status, 400);
  assert.equal((await post("{}")).status, 422);
  assert.equal((await post(body, 9000000)).status, 413);
  const { id } = await (await post(body)).json();
  const second = await (await post(body)).json();
  assert.notEqual(second.id, id);
  assert.equal((await send("/" + id)).status, 401);
  const response = await send("/" + id, { headers });
  assert.equal(await response.text(), body);
  assert.equal((await send("/" + id, { headers, method: "DELETE" })).status, 404);
  assert.equal(db.size, 2);
});

test("rejects malformed park fields before writing and accepts both building formats", async () => {
  let writes = 0;
  const env = { PARK_TOKEN: crypto.randomUUID(), PARKS: { put() { writes++; } } };
  const post = async snapshot => {
    const body = JSON.stringify(snapshot);
    const request = new Request("https://example.org/v1/parks", {
      method: "POST", body, headers: {
        Authorization: "Bearer " + env.PARK_TOKEN,
        "Content-Type": "application/json",
        "Content-Length": String(new TextEncoder().encode(body).length)
      }
    });
    return (await worker.fetch(request, env)).status;
  };
  const park = { park_info: {}, player_data: {}, buildings_data: [] };
  for (const invalid of [null, [], { format: true, park }, { format: 1, park: [] }])
    assert.equal(await post(invalid), 422);
  for (const field of Object.keys(park)) {
    const invalid = [null, "text", 1, true, undefined];
    if (field !== "buildings_data") invalid.push([]);
    for (const value of invalid)
      assert.equal(await post({ format: 1, park: { ...park, [field]: value } }), 422);
  }
  assert.equal(writes, 0);
  assert.equal(await post({ format: 1, park }), 201);
  assert.equal(await post({ format: 1, park: { ...park, buildings_data: {} } }), 201);
  assert.equal(writes, 2);
});
