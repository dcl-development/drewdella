import { requireEditorSession } from "@/lib/editor/auth.js";
import { getEditorJob, listJobEvents } from "@/lib/editor/db.js";
import { jsonError, jsonOk } from "@/lib/editor/http.js";

export async function GET(request, { params }) {
  if (!(await requireEditorSession())) {
    return jsonError(401, "Sign in required");
  }
  const { id } = await params;
  const url = new URL(request.url);
  const after = Number(url.searchParams.get("after") || "0") || 0;

  try {
    const job = await getEditorJob(id);
    if (!job) {
      return jsonError(404, "Job not found");
    }
    const events = await listJobEvents(id, after);
    return jsonOk({ job, events });
  } catch (error) {
    console.error("editor job get:", error);
    return jsonError(500, "Could not load job");
  }
}