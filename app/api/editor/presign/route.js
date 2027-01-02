import crypto from "node:crypto";
import { requireEditorSession } from "@/lib/editor/auth.js";
import {
  abortMultipartUpload,
  completeMultipartUpload,
  createMultipartUpload,
  editorObjectKey,
  presignPut,
  presignUploadPart,
} from "@/lib/editor/r2.js";
import { jsonError, jsonOk } from "@/lib/editor/http.js";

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

  const action = body.action || "put";

  try {
    if (action === "new_job_id") {
      return jsonOk({ jobId: crypto.randomUUID() });
    }

    const jobId = body.jobId;
    const filename = body.filename;
    const contentType = body.contentType || "application/octet-stream";

    if (!jobId || !filename) {
      return jsonError(400, "jobId and filename are required");
    }

    const key = editorObjectKey(jobId, filename);

    if (action === "put") {
      const signed = await presignPut(key, contentType);
      return jsonOk(signed);
    }

    if (action === "multipart_create") {
      const out = await createMultipartUpload(key, contentType);
      return jsonOk(out);
    }

    if (action === "multipart_part") {
      const { uploadId, partNumber } = body;
      if (!uploadId || !partNumber) {
        return jsonError(400, "uploadId and partNumber required");
      }
      const signed = await presignUploadPart(key, uploadId, Number(partNumber));
      return jsonOk({ ...signed, key, uploadId });
    }

    if (action === "multipart_complete") {
      const { uploadId, parts } = body;
      if (!uploadId || !Array.isArray(parts)) {
        return jsonError(400, "uploadId and parts required");
      }
      await completeMultipartUpload(key, uploadId, parts);
      return jsonOk({ key });
    }

    if (action === "multipart_abort") {
      const { uploadId } = body;
      if (!uploadId) {
        return jsonError(400, "uploadId required");
      }
      await abortMultipartUpload(key, uploadId);
      return jsonOk({ aborted: true });
    }

    return jsonError(400, "Unknown action");
  } catch (error) {
    console.error("editor presign:", error);
    return jsonError(500, "Upload signing failed");
  }
}