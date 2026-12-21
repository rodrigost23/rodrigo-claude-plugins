// Destination guard. This file is loaded twice: imported by the server for unit tests and read as text
// and evaluated inside the WhatsApp page, so it must stay dependency free and self contained.

/**
 * @typedef {{ _serialized?: string, server?: string, user?: string, isGroup?: () => boolean }} WidLike
 * @typedef {{ id?: WidLike, isGroup?: boolean, contact?: { isMe?: boolean } }} ChatLike
 */

const ALLOWED_SERVERS = ["c.us", "lid"];
const FORBIDDEN_MARKERS = ["@g.us", "@broadcast", "@newsletter", "@status"];

/**
 * Throws unless the chat is exactly the logged-in account's own chat.
 * @param {ChatLike | null | undefined} chat
 * @param {string[]} ownIds serialized ids of the logged-in account (phone and lid forms)
 * @returns {string} the validated serialized chat id
 */
function assertSelfChat(chat, ownIds) {
  if (!Array.isArray(ownIds) || ownIds.length === 0 || ownIds.some((id) => typeof id !== "string" || !id)) {
    throw new Error("guard: own account ids are unavailable");
  }
  if (!chat || !chat.id) throw new Error("guard: chat is missing");
  const chatId = String(chat.id._serialized || "");
  if (!chatId) throw new Error("guard: chat id is missing");
  for (const marker of FORBIDDEN_MARKERS) {
    if (chatId.includes(marker)) throw new Error("guard: destination is not a one-to-one chat");
  }
  if (chat.isGroup === true) throw new Error("guard: destination is a group");
  if (typeof chat.id.isGroup === "function" && chat.id.isGroup()) throw new Error("guard: destination is a group");
  if (!ALLOWED_SERVERS.includes(String(chat.id.server))) throw new Error("guard: unexpected chat server");
  if (!ownIds.includes(chatId)) throw new Error("guard: destination is not the own account chat");
  const [user, server] = chatId.split("@");
  if (String(chat.id.user) !== user || String(chat.id.server) !== server) {
    throw new Error("guard: chat id fields are inconsistent");
  }
  if (chat.contact && chat.contact.isMe === false) throw new Error("guard: contact is not the own account");
  return chatId;
}

/**
 * Throws unless the sent message was addressed to the own account chat (post-send audit).
 * @param {{ id?: { remote?: WidLike }, to?: WidLike } | null | undefined} msg
 * @param {string[]} ownIds
 * @returns {string} the serialized recipient id
 */
function assertSelfMessage(msg, ownIds) {
  const remote = msg && ((msg.id && msg.id.remote) || msg.to);
  const remoteId = remote ? String(remote._serialized || remote) : "";
  if (!remoteId || !ownIds.includes(remoteId)) throw new Error("guard: message recipient is not the own account");
  return remoteId;
}

export { assertSelfChat, assertSelfMessage, ALLOWED_SERVERS };
