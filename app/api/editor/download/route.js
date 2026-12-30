import { GetObjectCommand, S3Client } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";
import { requireEditorSession } from "@/lib/editor/auth.js";
import { jsonError, jsonOk } from "@/lib/editor/http.js";

function r2Client() {
  const accountId = process.env.R2_ACCOUNT_ID?.trim();
  const accessKeyId = process.env.R2_ACCESS_KEY_ID?.trim();
  const secretAccessKey = process.env.R2_SECRET_ACCESS_KEY?.trim();
  const bucket =
    process.env.R2_EDITOR_BUCKET?.trim() || process.env.R2_BUCKET?.trim();
  if (!accountId || !accessKeyId || !secretAccessKey || !bucket) {
    throw new Error("R2 not configured");
  }
  return {
    bucket,
    client: new S3Client({
      region: "auto",
      endpoint: `https://${accountId}.r2.cloudflarestorage.com`,
      credentials: { accessKeyId, secretAccessKey },
    }),
  };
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
  const key = typeof body.key === "string" ? body.key : "";
  if (!key.startsWith("editor/")) {
    return jsonError(400, "Invalid key");
  }
  try {
    const { client, bucket } = r2Client();
    const url = await getSignedUrl(
      client,
      new GetObjectCommand({ Bucket: bucket, Key: key }),
      { expiresIn: 3600 }
    );
    return jsonOk({ url });
  } catch (error) {
    console.error("editor download:", error);
    return jsonError(500, "Could not sign download");
  }
}