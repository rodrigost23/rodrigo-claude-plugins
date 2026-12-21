// MCP server (stdio, no dependencies) that sends stickers through the Karere WhatsApp client.
// It talks to the page over the Chrome DevTools Protocol, which Karere exposes only when it is
// started with --remote-debugging-port. Stickers can only ever be sent to the own account chat.
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, statSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, isAbsolute, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = dirname(HERE);
const MAKE_SCRIPT = join(PLUGIN_ROOT, "skills", "whatsapp-sticker", "scripts", "make_sticker.py");
const GUARD_SOURCE = readFileSync(join(HERE, "guard.js"), "utf8").replace(/^export .*$/gm, "");
const STATUS_HTML = readFileSync(join(HERE, "ui", "status.html"), "utf8");

const PORT = Number(process.env.KARERE_DEBUG_PORT ?? 9222);
const KARERE_BIN = process.env.KARERE_BIN ?? "/usr/bin/karere";
const KARERE_MAIN_BINARY = "/usr/lib/karere/cef/karere";
const STATUS_URI = "ui://karere-sticker/status";
const MAX_STICKER_BYTES = 1_000_000;
const MIN_SECONDS_BETWEEN_SENDS = 3;

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type JsonObject = { [key: string]: Json };
type ToolResult = { content: { type: "text"; text: string }[]; structuredContent?: JsonObject; isError?: boolean };

class PortClosedError extends Error {}

let clientSupportsUi = false;

const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));
const maskId = (id: string): string => id.replace(/\d(?=\d{4})/g, "*");
const textResult = (text: string, structured?: JsonObject, isError = false): ToolResult => ({
  content: [{ type: "text", text }],
  ...(structured ? { structuredContent: structured } : {}),
  ...(isError ? { isError: true } : {}),
});

// ---------------------------------------------------------------- DevTools Protocol client

async function pageTarget(): Promise<{ webSocketDebuggerUrl: string }> {
  let targets: { type: string; url: string; webSocketDebuggerUrl: string }[];
  try {
    const response = await fetch(`http://127.0.0.1:${PORT}/json/list`, { signal: AbortSignal.timeout(2500) });
    targets = (await response.json()) as typeof targets;
  } catch {
    throw new PortClosedError("The Karere debugging port is closed.");
  }
  const page = targets.find((target) => target.type === "page" && target.url.startsWith("https://web.whatsapp.com"));
  if (!page) throw new Error("The WhatsApp page was not found in Karere.");
  return page;
}

async function cdpEval(expression: string, timeoutMs = 60_000): Promise<unknown> {
  const page = await pageTarget();
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise<void>((resolve, reject) => {
    socket.onopen = () => resolve();
    socket.onerror = () => reject(new Error("Could not open the DevTools connection."));
  });
  try {
    const reply = await new Promise<{ result?: { result?: { value?: unknown }; exceptionDetails?: { exception?: { description?: string }; text?: string } } }>(
      (resolve, reject) => {
        const timer = setTimeout(() => reject(new Error("The page did not answer in time.")), timeoutMs);
        socket.onmessage = (event) => {
          const message = JSON.parse(String(event.data));
          if (message.id === 1) {
            clearTimeout(timer);
            resolve(message);
          }
        };
        socket.send(JSON.stringify({
          id: 1,
          method: "Runtime.evaluate",
          params: { expression, awaitPromise: true, returnByValue: true, timeout: timeoutMs },
        }));
      },
    );
    const details = reply.result?.exceptionDetails;
    if (details) throw new Error(details.exception?.description?.split("\n")[0] ?? details.text ?? "Page script failed.");
    return reply.result?.result?.value;
  } finally {
    socket.close();
  }
}

// ---------------------------------------------------------------- Karere process control

function karereMainPids(): number[] {
  let listed = "";
  try {
    listed = execFileSync("pgrep", ["-f", KARERE_MAIN_BINARY], { encoding: "utf8" });
  } catch {
    return [];
  }
  const pids: number[] = [];
  for (const raw of listed.split("\n")) {
    const pid = Number(raw.trim());
    if (!pid || pid === process.pid) continue;
    try {
      const args = readFileSync(`/proc/${pid}/cmdline`, "utf8").split("\0");
      if (args[0] === KARERE_MAIN_BINARY && !args.some((arg) => arg.startsWith("--type="))) pids.push(pid);
    } catch {
      // the process ended while it was being read
    }
  }
  return pids;
}

function desktopEnvironment(): NodeJS.ProcessEnv {
  const env = { ...process.env };
  const uid = process.getuid?.() ?? 1000;
  env.XDG_RUNTIME_DIR ??= `/run/user/${uid}`;
  if (!env.WAYLAND_DISPLAY) {
    try {
      const socket = readdirSync(env.XDG_RUNTIME_DIR).find((name) => /^wayland-\d+$/.test(name));
      if (socket) env.WAYLAND_DISPLAY = socket;
    } catch {
      // no Wayland runtime dir
    }
  }
  env.DISPLAY ??= ":0";
  env.DBUS_SESSION_BUS_ADDRESS ??= `unix:path=${env.XDG_RUNTIME_DIR}/bus`;
  return env;
}

async function portOpen(): Promise<boolean> {
  try {
    await fetch(`http://127.0.0.1:${PORT}/json/version`, { signal: AbortSignal.timeout(1500) });
    return true;
  } catch {
    return false;
  }
}

type Status = { karereRunning: boolean; portOpen: boolean; loggedIn: boolean; port: number; ownIds: string[] };

const OWN_IDS_EXPRESSION = `(() => {
  const Me = window.require("WAWebUserPrefsMeUser");
  const ids = [];
  for (const getter of ["getMaybeMePnUser", "getMaybeMeLidUser"]) {
    try { const wid = Me[getter] && Me[getter](); if (wid) ids.push(String(wid._serialized || wid)); } catch (e) {}
  }
  return { ids, loggedIn: !!document.querySelector("#pane-side") && ids.length > 0 };
})()`;

async function readStatus(): Promise<Status> {
  const status: Status = { karereRunning: karereMainPids().length > 0, portOpen: false, loggedIn: false, port: PORT, ownIds: [] };
  status.portOpen = await portOpen();
  if (!status.portOpen) return status;
  try {
    const value = (await cdpEval(OWN_IDS_EXPRESSION, 15_000)) as { ids: string[]; loggedIn: boolean };
    status.ownIds = value.ids;
    status.loggedIn = value.loggedIn;
  } catch {
    // page not ready yet
  }
  return status;
}

function publicStatus(status: Status): JsonObject {
  return {
    karereRunning: status.karereRunning,
    portOpen: status.portOpen,
    loggedIn: status.loggedIn,
    port: status.port,
    account: status.ownIds.map(maskId),
  };
}

async function restartKarere(mode: "debug" | "normal"): Promise<Status> {
  const pids = karereMainPids();
  for (const pid of pids) {
    try { process.kill(pid, "SIGTERM"); } catch { /* already gone */ }
  }
  for (let waited = 0; waited < 10_000 && karereMainPids().length > 0; waited += 250) await sleep(250);
  for (const pid of karereMainPids()) {
    try { process.kill(pid, "SIGKILL"); } catch { /* already gone */ }
  }
  await sleep(1200);
  const args = mode === "debug" ? [`--remote-debugging-port=${PORT}`] : [];
  const child = spawn(KARERE_BIN, args, { detached: true, stdio: "ignore", env: desktopEnvironment() });
  child.unref();
  const deadline = Date.now() + 40_000;
  let status = await readStatus();
  while (Date.now() < deadline) {
    const ready = mode === "debug" ? status.portOpen && status.loggedIn : status.karereRunning && !status.portOpen;
    if (ready) break;
    await sleep(1000);
    status = await readStatus();
  }
  return status;
}

// ---------------------------------------------------------------- WebP inspection

type WebpInfo = { width: number; height: number; animated: boolean; hasExif: boolean; bytes: number };

function inspectWebp(data: Buffer): WebpInfo {
  if (data.length < 20 || data.toString("latin1", 0, 4) !== "RIFF" || data.toString("latin1", 8, 12) !== "WEBP") {
    throw new Error("The file is not a WebP image.");
  }
  let width = 0;
  let height = 0;
  let animated = false;
  let hasExif = false;
  for (let pos = 12; pos + 8 <= data.length;) {
    const tag = data.toString("latin1", pos, pos + 4);
    const size = data.readUInt32LE(pos + 4);
    const body = pos + 8;
    if (tag === "VP8X") {
      animated = (data[body] & 0x02) !== 0;
      width = (data[body + 4] | (data[body + 5] << 8) | (data[body + 6] << 16)) + 1;
      height = (data[body + 7] | (data[body + 8] << 8) | (data[body + 9] << 16)) + 1;
    } else if (tag === "VP8 " && width === 0) {
      width = data.readUInt16LE(body + 6) & 0x3fff;
      height = data.readUInt16LE(body + 8) & 0x3fff;
    } else if (tag === "VP8L" && width === 0) {
      const bits = data.readUInt32LE(body + 1);
      width = (bits & 0x3fff) + 1;
      height = ((bits >> 14) & 0x3fff) + 1;
    } else if (tag === "EXIF") {
      hasExif = true;
    }
    pos += 8 + size + (size & 1);
  }
  if (!width || !height) throw new Error("Could not read the WebP dimensions.");
  return { width, height, animated, hasExif, bytes: data.length };
}

// ---------------------------------------------------------------- sending

let lastSendAt = 0;

function auditLog(entry: JsonObject): void {
  try {
    const dir = join(process.env.XDG_STATE_HOME ?? join(homedir(), ".local", "state"), "karere-sticker");
    mkdirSync(dir, { recursive: true });
    appendFileSync(join(dir, "audit.log"), JSON.stringify({ time: new Date().toISOString(), ...entry }) + "\n");
  } catch {
    // auditing must never break the tool
  }
}

type AudioPayload = { base64: string; sha256: string; seconds: number; bytes: number };

function sendExpression(base64: string, info: WebpInfo, expectedIds: string[], dryRun: boolean, audio?: AudioPayload): string {
  return `(async () => {
    ${GUARD_SOURCE}
    const req = window.require;
    const def = (name) => { const mod = req(name); return mod && mod.default !== undefined ? mod.default : mod; };
    const Me = req("WAWebUserPrefsMeUser");
    const Collection = req("WAWebChatCollection").ChatCollection;
    const ownIds = [];
    for (const getter of ["getMaybeMePnUser", "getMaybeMeLidUser"]) {
      try { const wid = Me[getter] && Me[getter](); if (wid) ownIds.push(String(wid._serialized || wid)); } catch (e) {}
    }
    const expected = ${JSON.stringify(expectedIds)};
    if (ownIds.length === 0 || ownIds.length !== expected.length || ownIds.some((id) => !expected.includes(id))) {
      throw new Error("guard: own account ids disagree between server and page");
    }
    let chat = null;
    for (const id of ownIds) { const found = Collection.get(id); if (found) { chat = found; break; } }
    const chatId = assertSelfChat(chat, ownIds);
    const MediaPrep = def("WAWebMediaPrep");
    const Opaque = def("WAWebMediaOpaqueData");
    if (typeof MediaPrep !== "function" || !Opaque || typeof Opaque.createFromData !== "function") {
      throw new Error("WhatsApp internals changed: sticker modules were not found");
    }
    const audioPayload = ${JSON.stringify(audio ?? null)};
    if (audioPayload) {
      for (const name of ["WAWebABProps", "WAWebUploadManagerMainThread", "WAWebCreateMediaUploadMetrics", "WAWebMmsMediaTypes",
        "WAWebMediaGetUploadOriginForChat", "WAWebSoundStickerUtils", "WAWebSoundStickerGating"]) {
        if (!req(name)) throw new Error("WhatsApp internals changed: " + name + " was not found");
      }
    }
    if (${JSON.stringify(dryRun)}) return { dryRun: true, recipient: chatId, modulesOk: true, withAudio: !!audioPayload };
    const binary = atob(${JSON.stringify(base64)});
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const blob = new Blob([bytes], { type: "image/webp" });
    const opaque = await Opaque.createFromData(blob, "image/webp");
    const data = { type: "sticker", mediaBlob: opaque, mimetype: "image/webp", size: blob.size,
      fullWidth: ${info.width}, fullHeight: ${info.height}, isAnimated: ${info.animated}, emojis: audioPayload ? ["🔊"] : [] };
    const toB64 = (value) => {
      if (value == null || typeof value === "string") return value;
      const raw = value instanceof ArrayBuffer ? new Uint8Array(value) : new Uint8Array(value.buffer || value);
      let out = "";
      for (const byte of raw) out += String.fromCharCode(byte);
      return btoa(out);
    };
    const soundProps = ["sound_stickers_consumption_enabled", "sound_stickers_creation_enabled", "sound_stickers_audio_playing_enabled"];
    const AB = audioPayload ? req("WAWebABProps") : null;
    const originalAb = AB ? AB.getABPropConfigValue : null;
    const Gating = audioPayload ? req("WAWebSoundStickerGating") : null;
    const originalGating = Gating ? { c: Gating.isSoundStickerCreationEnabled, u: Gating.isSoundStickerConsumptionEnabled, p: Gating.isSoundStickerPlaybackEnabled } : null;
    const restoreFlags = () => {
      if (AB) AB.getABPropConfigValue = originalAb;
      if (Gating && originalGating) {
        Gating.isSoundStickerCreationEnabled = originalGating.c;
        Gating.isSoundStickerConsumptionEnabled = originalGating.u;
        Gating.isSoundStickerPlaybackEnabled = originalGating.p;
      }
    };
    let stickerAudio;
    try {
      if (audioPayload) {
        AB.getABPropConfigValue = function (name) { return soundProps.includes(name) ? true : originalAb.apply(this, arguments); };
        Gating.isSoundStickerCreationEnabled = () => true;
        Gating.isSoundStickerConsumptionEnabled = () => true;
        Gating.isSoundStickerPlaybackEnabled = () => true;
        const audioBinary = atob(audioPayload.base64);
        const audioBytes = new Uint8Array(audioBinary.length);
        for (let i = 0; i < audioBinary.length; i++) audioBytes[i] = audioBinary.charCodeAt(i);
        const audioBlob = new Blob([audioBytes], { type: "audio/ogg; codecs=opus" });
        const mediaTypes = req("WAWebMmsMediaTypes").MEDIA_TYPES;
        let uploadOrigin = 1;
        try { uploadOrigin = def("WAWebMediaGetUploadOriginForChat")(chat); } catch (e) {}
        const noop = new Proxy({}, { get: () => () => undefined });
        const params = { blob: audioBlob, type: mediaTypes.AUDIO, signal: new AbortController().signal, uploadQpl: noop,
          uploadOrigin, fileOrigin: undefined, userUploadAttemptCount: 0, forwardedFromWeb: false, isViewOnce: false, isHdPhoto: false };
        let uploaded;
        try {
          uploaded = await def("WAWebUploadManagerMainThread").encryptAndUpload(params, def("WAWebCreateMediaUploadMetrics")(params));
        } catch (e) {
          uploaded = await def("WAWebUploadManager").encryptAndUpload(params);
        }
        stickerAudio = { deprecatedMms3Url: uploaded.url || undefined, directPath: uploaded.directPath, mediaKey: toB64(uploaded.mediaKey),
          mediaKeyTimestamp: uploaded.mediaKeyTimestamp, filehash: audioPayload.sha256, encFilehash: toB64(uploaded.encFilehash),
          size: audioBytes.length, mimetype: "audio/ogg; codecs=opus", duration: audioPayload.seconds };
        if (req("WAWebSoundStickerUtils").isCompleteStickerAudio(stickerAudio) !== true) throw new Error("WhatsApp did not return a complete audio upload");
      }
    } catch (error) {
      restoreFlags();
      throw error;
    }
    const prep = new MediaPrep("sticker", Promise.resolve(data));
    const proto = MediaPrep.prototype;
    const original = proto.sendToChat;
    proto.sendToChat = function (args) {
      assertSelfChat(args && args.chat, ownIds);
      if (args.chat !== chat) throw new Error("guard: destination changed after validation");
      return original.apply(this, arguments);
    };
    let result;
    try {
      result = await prep.sendToChat({ chat, options: stickerAudio ? { stickerAudio } : {} });
    } finally {
      proto.sendToChat = original;
      restoreFlags();
    }
    const OK = req("WAWebSendMsgResultAction").SendMsgResult.OK;
    const msg = result && result.msg;
    let audit = "ok";
    try { assertSelfMessage(msg, ownIds); } catch (error) { audit = String(error && error.message || error); }
    return { dryRun: false, recipient: chatId, ok: !!result && result.messageSendResult === OK,
      result: result && result.messageSendResult, ack: msg ? msg.ack : null, type: msg ? msg.type : null, audit,
      withAudio: !!stickerAudio, msgHasAudio: msg ? !!(msg.stickerAudio || (msg.attributes && msg.attributes.stickerAudio)) : null };
  })()`;
}

async function stickerSend(args: JsonObject): Promise<ToolResult> {
  const path = String(args.path ?? "");
  const dryRun = args.dry_run === true;
  if (!isAbsolute(path) || !existsSync(path) || !statSync(path).isFile()) {
    return textResult("Pass the absolute path of an existing WebP file on this computer.", undefined, true);
  }
  const bytes = readFileSync(path);
  if (bytes.length > MAX_STICKER_BYTES) {
    return textResult(`The sticker is ${bytes.length} bytes, over the ${MAX_STICKER_BYTES} byte limit. Make it again smaller.`, undefined, true);
  }
  let info: WebpInfo;
  try {
    info = inspectWebp(bytes);
  } catch (error) {
    return textResult(String((error as Error).message), undefined, true);
  }
  const wait = MIN_SECONDS_BETWEEN_SENDS - (Date.now() - lastSendAt) / 1000;
  if (!dryRun && wait > 0) return textResult(`Too many sends in a row. Try again in ${Math.ceil(wait)} seconds.`, undefined, true);

  let status: Status;
  try {
    status = await readStatus();
  } catch (error) {
    return textResult(String((error as Error).message), undefined, true);
  }
  if (!status.portOpen) {
    return textResult("The Karere debugging port is closed. Call karere_restart to reopen Karere with the port open, then try again.", undefined, true);
  }
  if (!status.loggedIn) return textResult("Karere is open but WhatsApp is not logged in.", undefined, true);

  let audio: AudioPayload | undefined;
  if (typeof args.audio_path === "string" && args.audio_path) {
    const audioPath = args.audio_path;
    if (!isAbsolute(audioPath) || !existsSync(audioPath) || !statSync(audioPath).isFile()) {
      return textResult("audio_path must be the absolute path of an existing Ogg Opus file on this computer.", undefined, true);
    }
    const audioBytes = readFileSync(audioPath);
    if (audioBytes.length > MAX_STICKER_BYTES) return textResult(`The audio is ${audioBytes.length} bytes, over the ${MAX_STICKER_BYTES} byte limit.`, undefined, true);
    if (audioBytes.subarray(0, 4).toString("latin1") !== "OggS") return textResult("audio_path must be an Ogg Opus file (sticker_make with audio true writes one).", undefined, true);
    const seconds = Number(args.audio_seconds);
    if (!Number.isFinite(seconds) || seconds <= 0 || seconds > 60) return textResult("Pass audio_seconds, the length of the audio in seconds (sticker_make returns it).", undefined, true);
    audio = { base64: audioBytes.toString("base64"), sha256: createHash("sha256").update(audioBytes).digest("base64"), seconds, bytes: audioBytes.length };
  }

  const sha256 = createHash("sha256").update(bytes).digest("hex");
  try {
    if (!dryRun) lastSendAt = Date.now();
    const outcome = (await cdpEval(sendExpression(bytes.toString("base64"), info, status.ownIds, dryRun, audio))) as JsonObject;
    auditLog({ sha256, bytes: bytes.length, audioBytes: audio?.bytes ?? 0, dryRun, recipient: maskId(String(outcome.recipient)), result: String(outcome.result ?? ""), audit: String(outcome.audit ?? "") });
    if (dryRun) {
      return textResult(`Dry run passed: the destination is the own account chat (${maskId(String(outcome.recipient))}) and the WhatsApp sticker modules are present. Nothing was sent.`, outcome);
    }
    const note = "The debugging port is still open: call karere_close_port when the user is done.";
    if (outcome.ok !== true) return textResult(`WhatsApp did not accept the sticker (result: ${String(outcome.result)}).`, outcome, true);
    return textResult(`Sticker sent to the own account chat (${maskId(String(outcome.recipient))}), ${info.width}x${info.height}${info.animated ? ", animated" : ""}${audio ? ", with sound" : ""}. ${note}`, outcome);
  } catch (error) {
    auditLog({ sha256, bytes: bytes.length, dryRun, error: String((error as Error).message) });
    return textResult(`Sending was blocked or failed: ${(error as Error).message}`, undefined, true);
  }
}

// ---------------------------------------------------------------- sticker creation

function stickerMake(args: JsonObject): ToolResult {
  const input = String(args.input ?? "");
  if (!isAbsolute(input) || !existsSync(input) || !statSync(input).isFile()) {
    return textResult("Pass the absolute path of an existing image, GIF or video on this computer.", undefined, true);
  }
  const outDir = mkdtempSync(join(tmpdir(), "karere-sticker-"));
  const command = ["-I", MAKE_SCRIPT, input, "--outdir", outDir, "--name", "sticker", "--formats", "webp", "--exif",
    "--webp-limit-kb", "900", "--fit", String(args.fit ?? "keep"), "--speed", String(args.speed ?? 1.25),
    "--pack-name", String(args.pack_name ?? "Figurinhas"), "--pack-publisher", String(args.pack_publisher ?? "")];
  const withAudio = args.audio === true;
  if (withAudio) command.push("--audio");
  if (typeof args.text === "string" && args.text) command.push("--text", args.text);
  if (typeof args.start === "number") command.push("--start", String(args.start));
  if (typeof args.end === "number") command.push("--end", String(args.end));
  const run = spawnSync("python3", command, { encoding: "utf8", timeout: 180_000 });
  if (run.status !== 0) return textResult(`Could not make the sticker: ${(run.stderr || run.stdout || "unknown error").trim().split("\n").slice(-3).join(" ")}`, undefined, true);
  const output = join(outDir, "sticker.webp");
  const info = inspectWebp(readFileSync(output));
  const audioPath = join(outDir, "sticker.ogg");
  let audioSeconds = 0;
  if (withAudio) {
    const report = JSON.parse(readFileSync(join(outDir, "report.json"), "utf8")) as { audio?: { seconds?: number } };
    audioSeconds = Number(report.audio?.seconds ?? 0);
  }
  const audioNote = withAudio ? ` Audio: ${audioPath} (${audioSeconds} seconds). Send with sticker_send passing audio_path and audio_seconds.` : "";
  return textResult(
    `Sticker ready at ${output} (${info.width}x${info.height}, ${info.animated ? "animated" : "static"}, ${info.bytes} bytes). Preview: ${join(outDir, "preview.png")}${audioNote}`,
    { path: output, width: info.width, height: info.height, animated: info.animated, bytes: info.bytes, preview: join(outDir, "preview.png"),
      ...(withAudio ? { audioPath, audioSeconds } : {}) },
  );
}

// ---------------------------------------------------------------- MCP plumbing

const STATUS_META = { ui: { resourceUri: STATUS_URI } };
const TOOLS: JsonObject[] = [
  {
    name: "karere_status",
    description: "Shows whether the Karere WhatsApp client is ready to send stickers (debugging port open and logged in). Opens a small panel with buttons when the app supports panels; the text answer always says what to do next. Call it before sticker_send. To change the state without the panel, use karere_restart or karere_close_port.",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false },
    _meta: STATUS_META,
  },
  {
    name: "karere_refresh",
    description: "Panel helper: reads the Karere status again.",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    annotations: { readOnlyHint: true },
    _meta: { ui: { resourceUri: STATUS_URI, visibility: ["app"] } },
  },
  {
    name: "karere_restart",
    description: "Closes Karere and starts it again with the debugging port open, so stickers can be sent. The WhatsApp window closes and reopens for a few seconds. Say so to the user in one line before calling. Pass mode normal to restart without the port (same as karere_close_port). Default mode is debug.",
    inputSchema: { type: "object", properties: { mode: { type: "string", enum: ["debug", "normal"], description: "debug (default) opens the port; normal closes it." } }, additionalProperties: false },
    annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: true, openWorldHint: false },
    _meta: { ui: { resourceUri: STATUS_URI } },
  },
  {
    name: "karere_close_port",
    description: "Closes Karere and starts it again in the normal way, with the debugging port closed. Use it when the user is done sending stickers, or asks to close the port. The WhatsApp window closes and reopens for a few seconds.",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: true, openWorldHint: false },
    _meta: { ui: { resourceUri: STATUS_URI } },
  },
  {
    name: "sticker_make",
    description: "Makes a WhatsApp sticker WebP (with sticker metadata) from an image, GIF or video on this computer. Keeps the original proportions by default, with no black bars. Returns the path of the WebP.",
    inputSchema: {
      type: "object",
      properties: {
        input: { type: "string", description: "Absolute path of the source image, GIF or video." },
        text: { type: "string", description: "Optional caption." },
        fit: { type: "string", enum: ["keep", "contain", "cover"], description: "keep (default): original proportions; contain: square with black bars; cover: square crop." },
        speed: { type: "number", description: "Playback speed for animations (default 1.25)." },
        start: { type: "number", description: "Seconds to cut from the start." },
        end: { type: "number", description: "End time in seconds." },
        pack_name: { type: "string" },
        pack_publisher: { type: "string" },
        audio: { type: "boolean", description: "Also write an Ogg Opus clip from the video's own sound (same cut and speed) and link it to the sticker, to send a sticker with sound. The source must be a video with audio." },
      },
      required: ["input"],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: false },
  },
  {
    name: "sticker_send",
    description: "Sends a sticker WebP (from sticker_make) to the user's OWN WhatsApp chat through Karere. There is no destination parameter: it can only ever send to the logged-in account's own chat, and it refuses anything else. Use dry_run to check without sending. With audio_path it sends a sticker with sound.",
    inputSchema: {
      type: "object",
      properties: {
        path: { type: "string", description: "Absolute path of the sticker WebP." },
        dry_run: { type: "boolean", description: "Run every check but do not send." },
        audio_path: { type: "string", description: "Absolute path of the Ogg Opus file from sticker_make with audio true. Sends a sticker with sound." },
        audio_seconds: { type: "number", description: "Length of that audio in seconds, as sticker_make returned it. Required with audio_path." },
      },
      required: ["path"],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: true },
  },
];

async function callTool(name: string, args: JsonObject): Promise<ToolResult> {
  switch (name) {
    case "karere_status":
    case "karere_refresh": {
      const status = await readStatus();
      let summary: string;
      let next: string;
      if (status.portOpen && status.loggedIn) {
        summary = `Karere is ready: port ${PORT} open and WhatsApp logged in.`;
        next = "Next: sticker_make, then sticker_send. When the user is done, call karere_close_port.";
      } else if (status.portOpen) {
        summary = `Port ${PORT} is open but WhatsApp is not logged in.`;
        next = "Next: ask the user to log in to WhatsApp in the Karere window, then call karere_status again.";
      } else if (status.karereRunning) {
        summary = "Karere is running with the debugging port closed.";
        next = "Next: call karere_restart to reopen it with the port open.";
      } else {
        summary = "Karere is not running.";
        next = "Next: call karere_restart to start it with the port open.";
      }
      const panel = clientSupportsUi ? "The panel has buttons for the same actions." : "This app does not show the panel, so use the tools above.";
      return textResult(`${summary} ${next} ${panel}`, { ...publicStatus(status), uiSupported: clientSupportsUi });
    }
    case "karere_restart":
    case "karere_close_port": {
      const mode = name === "karere_close_port" || args.mode === "normal" ? "normal" : "debug";
      const status = await restartKarere(mode);
      const ok = mode === "debug" ? status.portOpen && status.loggedIn : status.karereRunning && !status.portOpen;
      return textResult(ok ? (mode === "debug" ? "Karere restarted with the port open and WhatsApp is logged in." : "Karere restarted normally, port closed.") : "Karere did not reach the expected state in time. Call karere_status to see where it stands.", publicStatus(status), !ok);
    }
    case "sticker_make":
      return stickerMake(args);
    case "sticker_send":
      return stickerSend(args);
    default:
      return textResult(`Unknown tool: ${name}`, undefined, true);
  }
}

function reply(id: unknown, result: unknown): void {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id, result }) + "\n");
}
function replyError(id: unknown, code: number, message: string): void {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id, error: { code, message } }) + "\n");
}

async function handle(message: { id?: unknown; method?: string; params?: JsonObject }): Promise<void> {
  const { id, method, params } = message;
  if (id === undefined) return; // notifications need no answer
  try {
    switch (method) {
      case "initialize": {
        const caps = (params?.capabilities ?? {}) as JsonObject;
        const extensions = (caps.extensions ?? {}) as JsonObject;
        const experimental = (caps.experimental ?? {}) as JsonObject;
        clientSupportsUi = "io.modelcontextprotocol/ui" in extensions || "io.modelcontextprotocol/ui" in experimental;
        reply(id, {
          protocolVersion: typeof params?.protocolVersion === "string" ? params.protocolVersion : "2025-06-18",
          capabilities: { tools: {}, resources: {} },
          serverInfo: { name: "karere-sticker", version: "0.3.0" },
        });
        return;
      }
      case "ping":
        reply(id, {});
        return;
      case "tools/list":
        reply(id, { tools: TOOLS });
        return;
      case "tools/call":
        reply(id, await callTool(String(params?.name ?? ""), (params?.arguments ?? {}) as JsonObject));
        return;
      case "resources/list":
        reply(id, { resources: [{ uri: STATUS_URI, name: "Karere status", mimeType: "text/html;profile=mcp-app" }] });
        return;
      case "resources/read":
        if (params?.uri !== STATUS_URI) return replyError(id, -32602, "Unknown resource");
        reply(id, { contents: [{ uri: STATUS_URI, mimeType: "text/html;profile=mcp-app", text: STATUS_HTML, _meta: { ui: { prefersBorder: true } } }] });
        return;
      default:
        replyError(id, -32601, `Method not found: ${method}`);
    }
  } catch (error) {
    replyError(id, -32603, String((error as Error).message));
  }
}

const lines = createInterface({ input: process.stdin });
lines.on("line", (line) => {
  if (!line.trim()) return;
  try {
    void handle(JSON.parse(line));
  } catch {
    // ignore malformed input
  }
});
