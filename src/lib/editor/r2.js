import "server-only";
import {
  S3Client,
  PutObjectCommand,
  CreateMultipartUploadCommand,
  UploadPartCommand,
  CompleteMultipartUploadCommand,
  AbortMultipartUploadCommand,
} from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";
import { R2_PREFIX } from "./constants.js";

function r2Config() {
  const accountId = process.env.R2_ACCOUNT_ID?.trim();
  const accessKeyId = process.env.R2_ACCESS_KEY_ID?.trim();
  const secretAccessKey = process.env.R2_SECRET_ACCESS_KEY?.trim();
  const bucket =
    process.env.R2_EDITOR_BUCKET?.trim() || process.env.R2_BUCKET?.trim();
  if (!accountId || !accessKeyId || !secretAccessKey || !bucket) {
    throw new Error("R2 editor storage is not configured");
  }
  const client = new S3Client({
    region: "auto",
    endpoint: `https://${accountId}.r2.cloudflarestorage.com`,
    credentials: { accessKeyId, secretAccessKey },
  });
  return { client, bucket };
}

export function editorObjectKey(jobId, filename) {
  const safe = filename.replace(/[^a-zA-Z0-9._-]+/g, "_");
  return `${R2_PREFIX}/${jobId}/src/${safe}`;
}

export function editorOutputPrefix(jobId) {
  return `${R2_PREFIX}/${jobId}/out`;
}

export async function presignPut(key, contentType) {
  const { client, bucket } = r2Config();
  const cmd = new PutObjectCommand({
    Bucket: bucket,
    Key: key,
    ContentType: contentType,
  });
  const url = await getSignedUrl(client, cmd, { expiresIn: 3600 });
  return { url, key, method: "PUT" };
}

export async function createMultipartUpload(key, contentType) {
  const { client, bucket } = r2Config();
  const out = await client.send(
    new CreateMultipartUploadCommand({
      Bucket: bucket,
      Key: key,
      ContentType: contentType,
    })
  );
  return { uploadId: out.UploadId, key };
}

export async function presignUploadPart(key, uploadId, partNumber) {
  const { client, bucket } = r2Config();
  const cmd = new UploadPartCommand({
    Bucket: bucket,
    Key: key,
    UploadId: uploadId,
    PartNumber: partNumber,
  });
  const url = await getSignedUrl(client, cmd, { expiresIn: 3600 });
  return { url, partNumber };
}

export async function completeMultipartUpload(key, uploadId, parts) {
  const { client, bucket } = r2Config();
  await client.send(
    new CompleteMultipartUploadCommand({
      Bucket: bucket,
      Key: key,
      UploadId: uploadId,
      MultipartUpload: {
        Parts: parts
          .slice()
          .sort((a, b) => a.PartNumber - b.PartNumber),
      },
    })
  );
}

export async function abortMultipartUpload(key, uploadId) {
  const { client, bucket } = r2Config();
  await client.send(
    new AbortMultipartUploadCommand({
      Bucket: bucket,
      Key: key,
      UploadId: uploadId,
    })
  );
}

export function publicDownloadUrl(key) {
  const base = process.env.R2_EDITOR_PUBLIC_URL?.trim();
  if (!base) return null;
  return `${base.replace(/\/$/, "")}/${key}`;
}