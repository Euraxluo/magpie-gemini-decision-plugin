import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { settings } from "../adapter.mjs";
import { GeminiDecisionPlugin } from "../index.mjs";

const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));

test("package metadata passes Magpie's OpenCode provider discovery filter", () => {
  // Magpie 0.1.4587 internal/plugin/market.go searches names and keywords,
  // not descriptions. This is the host's discovery contract.
  const searchable = [pkg.name, ...(pkg.keywords ?? [])].join(" ").toLowerCase();
  assert(searchable.includes("opencode"));
  assert(["auth", "plugin", "provider"].some((term) => searchable.includes(term)));
});

test("a fresh installation exposes a usable Options template matching runtime defaults", async () => {
  // Without saved options, Magpie shows Options only when package metadata
  // supplies magpie.options (internal/plugin/middleware.go OptionsExample).
  const options = pkg.magpie?.options;
  assert(options && typeof options === "object" && !Array.isArray(options));
  assert(Object.keys(options).length > 0);
  assert.deepEqual(settings(options), settings());

  const plugin = await GeminiDecisionPlugin({}, options);
  const config = {};
  await plugin.config(config);
  assert.equal(config.provider[plugin.auth.provider].api, settings().baseURL);
});
