import test from "node:test";
import assert from "node:assert/strict";
import { assertSelfChat, assertSelfMessage } from "../guard.js";

const OWN = ["5500000000001@c.us", "123456789010001@lid"];

const wid = (user, server, extra = {}) => ({ _serialized: `${user}@${server}`, user, server, isGroup: () => server === "g.us", ...extra });
const chat = (id, extra = {}) => ({ id, ...extra });

test("accepts the own chat in both id forms", () => {
  assert.equal(assertSelfChat(chat(wid("5500000000001", "c.us")), OWN), "5500000000001@c.us");
  assert.equal(assertSelfChat(chat(wid("123456789010001", "lid"), { contact: { isMe: true } }), OWN), "123456789010001@lid");
});

test("rejects another contact", () => {
  assert.throws(() => assertSelfChat(chat(wid("5500000000002", "c.us")), OWN), /not the own account chat/);
  assert.throws(() => assertSelfChat(chat(wid("999999999999999", "lid")), OWN), /not the own account chat/);
});

test("rejects groups, broadcasts, channels and status", () => {
  assert.throws(() => assertSelfChat(chat(wid("120363000000000000", "g.us")), OWN), /not a one-to-one|group/);
  assert.throws(() => assertSelfChat(chat(wid("status", "broadcast")), OWN), /not a one-to-one/);
  assert.throws(() => assertSelfChat(chat(wid("12036300000", "newsletter")), OWN), /not a one-to-one/);
  assert.throws(() => assertSelfChat({ id: wid("5500000000001", "c.us"), isGroup: true }, OWN), /group/);
});

test("rejects a group even if its id string is forged to look like the own id", () => {
  const forged = { _serialized: "5500000000001@c.us", user: "5500000000001", server: "c.us", isGroup: () => true };
  assert.throws(() => assertSelfChat(chat(forged), OWN), /group/);
});

test("rejects inconsistent id fields", () => {
  const odd = { _serialized: "5500000000001@c.us", user: "5500000000002", server: "c.us", isGroup: () => false };
  assert.throws(() => assertSelfChat(chat(odd), OWN), /inconsistent/);
});

test("rejects a contact that says it is not me", () => {
  assert.throws(() => assertSelfChat(chat(wid("5500000000001", "c.us"), { contact: { isMe: false } }), OWN), /contact is not/);
});

test("rejects missing data", () => {
  assert.throws(() => assertSelfChat(null, OWN), /missing/);
  assert.throws(() => assertSelfChat({}, OWN), /missing/);
  assert.throws(() => assertSelfChat(chat(wid("5500000000001", "c.us")), []), /unavailable/);
  assert.throws(() => assertSelfChat(chat(wid("5500000000001", "c.us")), undefined), /unavailable/);
  assert.throws(() => assertSelfChat(chat(wid("5500000000001", "c.us")), [""]), /unavailable/);
  assert.throws(() => assertSelfChat(chat({ _serialized: "", user: "", server: "c.us" }), OWN), /missing/);
});

test("post-send audit accepts only the own chat", () => {
  assert.equal(assertSelfMessage({ id: { remote: wid("123456789010001", "lid") } }, OWN), "123456789010001@lid");
  assert.throws(() => assertSelfMessage({ id: { remote: wid("5500000000002", "c.us") } }, OWN), /not the own account/);
  assert.throws(() => assertSelfMessage(null, OWN), /not the own account/);
});
