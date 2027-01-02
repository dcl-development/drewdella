import "server-only";
import crypto from "node:crypto";
import { cookies } from "next/headers";
import { EDITOR_COOKIE } from "./constants.js";

const SESSION_TTL_MS = 7 * 24 * 60 * 60 * 1000;

function sessionSecret() {
  const secret =
    process.env.EDITOR_SESSION_SECRET?.trim() ||
    process.env.EDITOR_PASSWORD?.trim();
  if (!secret) {
    throw new Error("EDITOR_SESSION_SECRET or EDITOR_PASSWORD is required");
  }
  return secret;
}

export function editorPasswordConfigured() {
  return Boolean(process.env.EDITOR_PASSWORD?.trim());
}

function sign(payload) {
  const body = Buffer.from(JSON.stringify(payload)).toString("base64url");
  const sig = crypto
    .createHmac("sha256", sessionSecret())
    .update(body)
    .digest("base64url");
  return `${body}.${sig}`;
}

function verify(token) {
  if (!token || !token.includes(".")) return null;
  const [body, sig] = token.split(".");
  const expect = crypto
    .createHmac("sha256", sessionSecret())
    .update(body)
    .digest("base64url");
  const sigBuf = Buffer.from(sig);
  const expectBuf = Buffer.from(expect);
  if (sigBuf.length !== expectBuf.length) return null;
  if (!crypto.timingSafeEqual(sigBuf, expectBuf)) {
    return null;
  }
  try {
    const payload = JSON.parse(Buffer.from(body, "base64url").toString());
    if (
      !payload.exp ||
      typeof payload.exp !== "number" ||
      Date.now() > payload.exp
    ) {
      return null;
    }
    return payload;
  } catch {
    return null;
  }
}

export async function createEditorSession() {
  const payload = { v: 1, exp: Date.now() + SESSION_TTL_MS };
  const value = sign(payload);
  const jar = await cookies();
  jar.set(EDITOR_COOKIE, value, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: SESSION_TTL_MS / 1000,
  });
}

export async function clearEditorSession() {
  const jar = await cookies();
  jar.set(EDITOR_COOKIE, "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
}

export async function requireEditorSession() {
  const jar = await cookies();
  const token = jar.get(EDITOR_COOKIE)?.value;
  return verify(token);
}

export function verifyEditorPassword(candidate) {
  const expected = process.env.EDITOR_PASSWORD?.trim();
  if (!expected) return false;
  const a = Buffer.from(candidate ?? "");
  const b = Buffer.from(expected);
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}