import assert from "node:assert/strict";
import test from "node:test";
import { createDecisionFetch } from "../adapter.mjs";

const endpoint = "https://relay.example/v1beta/decisions";
const url = "https://relay.example/v1beta/systemone";
const questions = { match: { type: "noul", instructions: "Does the media match?" } };
const reply = { answers: { match: { type: "noul", noul: 0.9, confidence: 0.9 } }, usage: { total_input_tokens: 125, total_output_tokens: 0 } };
const request = (extra) => ({ model: "gemini-decision-1", state: "Inspect the supplied media.", questions, ...extra });
const send = (fetch, body) => fetch(url, { method: "POST", body: JSON.stringify(body) });

for (const [type, mime_type] of [["image", "image/png"], ["audio", "audio/wav"], ["video", "video/mp4"], ["document", "application/pdf"]]) {
  for (const source of [{ data: "dGVzdA==" }, { uri: "https://media.example/asset" }]) {
    test(`${type} ${source.data ? "inline bytes" : "HTTPS URI"} reaches Gemini as media, with state preserved`, async () => {
      const media = { type, mime_type, ...source, ...(["image", "video"].includes(type) ? { resolution: "low" } : {}) };
      const f = createDecisionFetch({ endpoint, getAuth: async () => ({ type: "api", key: "test-key" }), fetchImpl: async (target, init) => {
        assert.equal(target, endpoint);
        const body = JSON.parse(init.body);
        assert.deepEqual(body.input, [{ type: "text", text: '{"history":["earlier"],"message":"current"}' }, media]);
        assert.equal("media" in body, false);
        assert.equal("state" in body, false);
        assert.deepEqual(body.questions, questions);
        return Response.json(reply);
      }});
      assert.equal((await send(f, request({ state: { history: ["earlier"], message: "current" }, media: [media] }))).status, 200);
    });
  }
}

test("System One images supports data URLs and HTTPS URLs in the original order", async () => {
  const f = createDecisionFetch({ endpoint, getAuth: async () => ({ type: "api", key: "test-key" }), fetchImpl: async (_target, init) => {
    assert.deepEqual(JSON.parse(init.body).input, [
      { type: "text", text: "Inspect the supplied media." },
      { type: "image", mime_type: "image/png", data: "dGVzdA==" },
      { type: "image", uri: "https://media.example/photo" },
      { type: "audio", mime_type: "audio/wav", data: "dGVzdA==" },
    ]);
    return Response.json(reply);
  }});
  assert.equal((await send(f, request({ images: ["data:image/png;base64,dGVzdA==", "https://media.example/photo"], media: [{ type: "audio", mime_type: "audio/wav", data: "dGVzdA==" }] }))).status, 200);
});

test("media-only input and adjacent text blocks keep their original order", async () => {
  const input = [{ type: "text", text: "First.\n" }, { type: "video", mime_type: "video/mp4", data: "dGVzdA==" }, { type: "text", text: "Then answer." }];
  const f = createDecisionFetch({ endpoint, getAuth: async () => ({ type: "api", key: "test-key" }), fetchImpl: async (_target, init) => {
    assert.deepEqual(JSON.parse(init.body).input, input);
    return Response.json(reply);
  }});
  assert.equal((await send(f, request({ state: "", media: input }))).status, 200);
});

for (const [name, extra] of [
  ["media is not a list", { media: {} }],
  ["unknown type", { media: [{ type: "file", mime_type: "application/pdf", data: "dGVzdA==" }] }],
  ["missing MIME", { media: [{ type: "audio", data: "dGVzdA==" }] }],
  ["wrong MIME", { media: [{ type: "document", mime_type: "image/png", data: "dGVzdA==" }] }],
  ["two sources", { media: [{ type: "image", mime_type: "image/png", data: "dGVzdA==", uri: "https://media.example/asset" }] }],
  ["missing source", { media: [{ type: "image", mime_type: "image/png" }] }],
  ["invalid base64", { media: [{ type: "image", mime_type: "image/png", data: "not-base64" }] }],
  ["HTTP URI", { media: [{ type: "audio", mime_type: "audio/wav", uri: "http://media.example/asset" }] }],
  ["local path", { media: [{ type: "audio", mime_type: "audio/wav", uri: "file:///private/audio.wav" }] }],
  ["credentials in URI", { media: [{ type: "image", mime_type: "image/png", uri: "https://user:secret@media.example/asset" }] }],
  ["image field is not a list", { images: "https://media.example/asset" }],
  ["non-image data URL", { images: ["data:audio/wav;base64,dGVzdA=="] }],
]) {
  test(`invalid media fails before credentials or network: ${name}`, async () => {
    const f = createDecisionFetch({ endpoint, getAuth: async () => assert.fail("invalid input must not request credentials") });
    const res = await send(f, request(extra));
    assert.equal(res.status, 400);
    assert.doesNotMatch(await res.text(), /user:secret|not-base64|private\/audio/);
  });
}

test("modality usage is retained when the upstream reports it", async () => {
  const details = [{ modality: "text", tokens: 25 }, { modality: "image", tokens: 100 }];
  const f = createDecisionFetch({ endpoint, getAuth: async () => ({ type: "api", key: "test-key" }), fetchImpl: async () => Response.json({ ...reply, usage: { ...reply.usage, input_tokens_by_modality: details } }) });
  const res = await send(f, request({ media: [{ type: "image", mime_type: "image/png", data: "dGVzdA==" }] }));
  assert.equal(res.status, 200);
  assert.deepEqual((await res.json()).usage, { input_tokens: 125, output_tokens: 0, input_tokens_by_modality: details });
});

test("business state with type and data fields remains JSON text", async () => {
  const state = { type: "image", data: { assetId: "A100", status: "approved" } };
  const f = createDecisionFetch({ endpoint, getAuth: async () => ({ type: "api", key: "test-key" }), fetchImpl: async (_target, init) => {
    assert.equal(JSON.parse(init.body).input, '{"type":"image","data":{"assetId":"A100","status":"approved"}}');
    return Response.json(reply);
  }});
  assert.equal((await send(f, request({ state }))).status, 200);
});

test("null optional attachment fields preserve text-only compatibility", async () => {
  const f = createDecisionFetch({ endpoint, getAuth: async () => ({ type: "api", key: "test-key" }), fetchImpl: async (_target, init) => {
    assert.equal(JSON.parse(init.body).input, "Inspect the supplied media.");
    return Response.json(reply);
  }});
  assert.equal((await send(f, request({ images: null, media: null }))).status, 200);
});
