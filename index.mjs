import { createDecisionFetch, settings, apiKeyOf, PROVIDER, MODEL, ALIAS_MODELS } from "./adapter.mjs";

const modelEntry = (id, name) => ({
  id,
  name,
  decides: true,
  tool_call: false,
  reasoning: false,
  limit: { context: 0, output: 0 },
  modalities: { input: ["text", "image", "audio", "video", "pdf"], output: ["text"] },
});
const models = {
  [MODEL]: modelEntry(MODEL, "Gemini Decision 2 · Adapter"),
  // Jev-compatible aliases: other System One clients can point at this provider
  // with a familiar jev-* model name without changing their requests.
  ...Object.fromEntries(ALIAS_MODELS.map((id) => [id, modelEntry(id, `Jev-compatible (${id}) · Adapter`)])),
};

// Magpie invokes every function exported by the entry point as a plugin factory.
export const GeminiDecisionPlugin = async (_input, options = {}) => {
  const config = settings(options);
  return {
    async config(value) {
      value.provider ??= {};
      value.provider[PROVIDER] = {
        name: "Gemini Decision Adapter", npm: "@ai-sdk/openai-compatible",
        api: config.baseURL, decide: true, models,
      };
    },
    auth: {
      provider: PROVIDER,
      methods: [{ type: "api", label: "Gemini Decisions API key" }],
      async loader(getAuth) {
        const apiKey = apiKeyOf(await getAuth());
        if (!apiKey) return {};
        return { baseURL: config.baseURL, apiKey, fetch: createDecisionFetch({ ...config, getAuth }) };
      },
    },
    // Retain the API and capabilities Magpie normalized from the config hook.
    provider: { id: PROVIDER, async models(provider) { return provider.models; } },
  };
};
