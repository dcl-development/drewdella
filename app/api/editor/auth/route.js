import {
  clearEditorSession,
  createEditorSession,
  editorPasswordConfigured,
  verifyEditorPassword,
} from "@/lib/editor/auth.js";
import { jsonError, jsonOk } from "@/lib/editor/http.js";

export async function GET() {
  if (!editorPasswordConfigured()) {
    return jsonError(503, "Editor is not configured on this deployment");
  }
  return jsonOk({ configured: true });
}

export async function POST(request) {
  if (!editorPasswordConfigured()) {
    return jsonError(503, "Editor is not configured on this deployment");
  }
  let body;
  try {
    body = await request.json();
  } catch {
    return jsonError(400, "Invalid JSON");
  }
  const password = body?.password ?? "";
  if (!verifyEditorPassword(password)) {
    return jsonError(401, "Wrong password");
  }
  await createEditorSession();
  return jsonOk({ ok: true });
}

export async function DELETE() {
  await clearEditorSession();
  return jsonOk({ ok: true });
}