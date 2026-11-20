// Gemini Decisions content blocks. Remote URIs are forwarded, never fetched locally.
const mimes = {
  image: ["image/png", "image/jpeg", "image/webp", "image/heic", "image/heif", "image/gif", "image/bmp", "image/tiff"],
  audio: ["audio/wav", "audio/mp3", "audio/mpeg", "audio/aiff", "audio/aac", "audio/ogg", "audio/flac", "audio/m4a", "audio/opus", "audio/webm", "audio/l16", "audio/alaw", "audio/mulaw"],
  video: ["video/mp4", "video/mpeg", "video/mov", "video/avi", "video/webm", "video/wmv", "video/x-flv", "video/3gpp"],
  document: ["application/pdf"],
};

function checkURI(uri) {
  let parsed;
  try { parsed = new URL(uri); } catch { throw new Error("media uri must be an HTTPS URL"); }
  if (typeof uri !== "string" || parsed.protocol !== "https:" || parsed.username || parsed.password || parsed.hash) throw new Error("media uri must be an HTTPS URL without embedded credentials or fragment");
}

function checkData(data) {
  if (typeof data !== "string" || !data.length || data.length % 4 !== 0 || !/^[A-Za-z0-9+/]*={0,2}$/.test(data)) throw new Error("media data must contain nonempty base64 bytes");
}

function content(block) {
  if (!block || typeof block !== "object" || Array.isArray(block)) throw new Error("media entries must be content block objects");
  if (block.type === "text") {
    if (typeof block.text !== "string") throw new Error("text blocks require a text string");
    return { ...block };
  }
  if (!Object.hasOwn(mimes, block.type)) throw new Error("media type must be image, audio, video or document");
  if (!mimes[block.type].includes(block.mime_type)) throw new Error("media MIME type does not match its supported block type");
  const data = Object.hasOwn(block, "data"), uri = Object.hasOwn(block, "uri");
  if (data === uri) throw new Error("media blocks require exactly one of data or uri");
  if (data) checkData(block.data);
  else checkURI(block.uri);
  if (block.resolution !== undefined && (!["image", "video"].includes(block.type) || typeof block.resolution !== "string")) throw new Error("resolution is supported only for image or video blocks");
  return { ...block };
}

function image(source) {
  if (typeof source !== "string") throw new Error("images must contain image data URLs or HTTPS URLs");
  if (source.startsWith("data:")) {
    const comma = source.indexOf(",");
    const header = source.slice(0, comma);
    if (comma < 0 || !header.endsWith(";base64")) throw new Error("image data URLs must use base64");
    return content({ type: "image", mime_type: header.slice(5, -7), data: source.slice(comma + 1) });
  }
  checkURI(source);
  // System One's URL shorthand has no MIME field; Gemini determines it from the resource.
  return { type: "image", uri: source };
}

export function mediaInput(state, images = [], media = []) {
  images ??= [];
  media ??= [];
  if (!Array.isArray(images) || !Array.isArray(media)) throw new Error("images and media must be arrays");
  const attachments = [...images.map(image), ...media.map(content)];
  const text = typeof state === "string" ? state : JSON.stringify(state);
  if (!attachments.length) return text;
  // Structured business state remains text, so fields named type/data never become attachments.
  return [...(text ? [{ type: "text", text }] : []), ...attachments];
}
