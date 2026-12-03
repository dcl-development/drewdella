import { createHash } from "node:crypto";
import { createClient } from "@sanity/client";
import { getSanityPublicEnv } from "../sanity/readEnv.js";
import { chatMessagesQuery, chatRateBucketQuery } from "../src/lib/queries.ts";

const SANITY = getSanityPublicEnv();

export const MAX_NAME = 24;
export const MAX_BODY = 280;
export const MESSAGE_LIMIT = 100;
export const POSTS_PER_IP_MINUTE = 8;
/** Site-wide backstop; normal traffic is capped per visitor first. */
export const POSTS_GLOBAL_MINUTE = 500;

function readClient() {
  return createClient({ ...SANITY, useCdn: false });
}

function writeClient() {
  const token = process.env.SANITY_API_TOKEN;
  if (!token) return null;
  return createClient({ ...SANITY, useCdn: false, token });
}

function currentMinute() {
  return Math.floor(Date.now() / 60_000);
}

function chatRateSalt() {
  const salt = process.env.CRON_SECRET?.trim();
  if (!salt) {
    const err = new Error("CRON_SECRET is not configured");
    err.status = 500;
    throw err;
  }
  return salt;
}

function rateBucketId(ip) {
  const salt = chatRateSalt();
  const material = `${salt}|chat|${ip}|${currentMinute()}`;
  const hash = createHash("sha256").update(material).digest("hex").slice(0, 32);
  return `chatRate.${hash}`;
}

async function bumpBucket(client, id, limit) {
  const existing = await client.fetch(chatRateBucketQuery, { id });
  const count = Number(existing?.count) || 0;
  if (count >= limit) {
    return { ok: false, retryAfter: 60 };
  }
  if (!existing) {
    await client.createOrReplace({
      _id: id,
      _type: "chatRateBucket",
      count: 1,
    });
  } else {
    await client.patch(id).inc({ count: 1 }).commit();
  }
  return { ok: true };
}

/** Per-IP and global per-minute caps stored in Sanity. */
export async function consumeChatPostQuota(ip) {
  const client = writeClient();
  if (!client) return { ok: true };

  const perIp = await bumpBucket(
    client,
    rateBucketId(ip || "unknown"),
    POSTS_PER_IP_MINUTE
  );
  if (!perIp.ok) return perIp;

  return bumpBucket(
    client,
    `chatRate.global.${currentMinute()}`,
    POSTS_GLOBAL_MINUTE
  );
}

export function publicMessage(doc) {
  if (!doc?._id) return null;
  return {
    id: doc._id,
    name: String(doc.name || "").trim(),
    body: String(doc.body || "").trim(),
    createdAt: doc._createdAt || null,
  };
}

export function cleanName(raw) {
  return String(raw || "")
    .replace(/<[^>]*>/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, MAX_NAME);
}

export function cleanBody(raw) {
  return String(raw || "")
    .replace(/<[^>]*>/g, "")
    .replace(/\r\n/g, "\n")
    .trim()
    .slice(0, MAX_BODY);
}

export async function listMessages(limit = MESSAGE_LIMIT) {
  const docs = await readClient().fetch(chatMessagesQuery);
  const messages = (docs || []).map(publicMessage).filter(Boolean).reverse();
  const safe = Math.min(Math.max(Number(limit) || MESSAGE_LIMIT, 1), MESSAGE_LIMIT);
  return messages.slice(-safe);
}

export async function createMessage({ name, body }) {
  const client = writeClient();
  if (!client) {
    throw new Error("Missing SANITY_API_TOKEN");
  }

  const cleanedName = cleanName(name);
  const cleanedBody = cleanBody(body);
  if (!cleanedName) {
    const err = new Error("Name is required");
    err.status = 400;
    throw err;
  }
  if (!cleanedBody) {
    const err = new Error("Message is required");
    err.status = 400;
    throw err;
  }

  const doc = await client.create({
    _type: "chatMessage",
    name: cleanedName,
    body: cleanedBody,
  });

  return publicMessage(doc);
}
