import { requireEditorSession } from "@/lib/editor/auth.js";
import { createEditorJob, listEditorJobs } from "@/lib/editor/db.js";
import { editorOutputPrefix } from "@/lib/editor/r2.js";
import { R2_PREFIX } from "@/lib/editor/constants.js";
import { jsonError, jsonOk } from "@/lib/editor/http.js";

export async function GET() {
  if (!(await requireEditorSession())) {
    return jsonError(401, "Sign in required");
  }
  try {
    const jobs = await listEditorJobs();
    return jsonOk({ jobs });
  } catch (error) {
    console.error("editor jobs list:", error);
    return jsonError(500, "Could not load jobs");
  }
}

export async function POST(request) {
  if (!(await requireEditorSession())) {
    return jsonError(401, "Sign in required");
  }
  let body;
  try {
    body = await request.json();
  } catch {
    return jsonError(400, "Invalid JSON");
  }

  const title = typeof body.title === "string" ? body.title.trim() : "";
  const songKey = typeof body.songKey === "string" ? body.songKey : "";
  const songName =
    typeof body.songName === "string" ? body.songName : "audio.mp3";
  const clips = Array.isArray(body.clips) ? body.clips : [];
  const artistRefKey =
    typeof body.artistRefKey === "string" ? body.artistRefKey : null;

  if (!songKey || !clips.length) {
    return jsonError(400, "Upload the song and at least one clip first");
  }

  const id = body.jobId;
  if (typeof id !== "string" || !id) {
    return jsonError(400, "jobId is required");
  }

  const prefixIn = `${R2_PREFIX}/${id}/src/`;
  const prefixOut = editorOutputPrefix(id);

  const payload = {
    title: title || "New music video",
    r2_prefix_in: prefixIn,
    r2_prefix_out: prefixOut,
    audio: songName,
    clip_pattern: "*.mp4",
    song_key: songKey,
    clips,
    artist_ref_key: artistRefKey,
  };

  try {
    const job = await createEditorJob(
      payload,
      title || "New music video",
      id
    );
    return jsonOk({ job });
  } catch (error) {
    console.error("editor job create:", error);
    return jsonError(500, "Could not create job");
  }
}