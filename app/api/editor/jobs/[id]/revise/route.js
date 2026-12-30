import { requireEditorSession } from "@/lib/editor/auth.js";
import { enqueueRevision, getEditorJob } from "@/lib/editor/db.js";
import { jsonError, jsonOk } from "@/lib/editor/http.js";

export async function POST(request, { params }) {
  if (!(await requireEditorSession())) {
    return jsonError(401, "Sign in required");
  }
  const { id } = await params;
  let body;
  try {
    body = await request.json();
  } catch {
    return jsonError(400, "Invalid JSON");
  }
  const notes = typeof body.notes === "string" ? body.notes.trim() : "";
  if (!notes) {
    return jsonError(400, "Add revision notes");
  }

  try {
    const existing = await getEditorJob(id);
    if (!existing) {
      return jsonError(404, "Job not found");
    }
    if (existing.status === "processing") {
      return jsonError(409, "Job is still rendering");
    }
    const job = await enqueueRevision(id, notes);
    return jsonOk({ job });
  } catch (error) {
    console.error("editor revise:", error);
    return jsonError(500, "Could not queue revision");
  }
}