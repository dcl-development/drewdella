import "server-only";
import { neon } from "@neondatabase/serverless";
import crypto from "node:crypto";

function sql() {
  const url = process.env.EDITOR_DATABASE_URL?.trim();
  if (!url) {
    throw new Error("EDITOR_DATABASE_URL is not set");
  }
  return neon(url);
}

export async function listEditorJobs(limit = 30) {
  const q = sql();
  return q`
    SELECT id, status, stage, progress, payload, result, error, created_at, updated_at
    FROM editor_jobs
    ORDER BY created_at DESC
    LIMIT ${limit}
  `;
}

export async function getEditorJob(id) {
  const q = sql();
  const rows = await q`
    SELECT *
    FROM editor_jobs
    WHERE id = ${id}
  `;
  return rows[0] ?? null;
}

export async function createEditorJob(payload, title, id = crypto.randomUUID()) {
  const q = sql();
  const body = { title: title ?? "Untitled cut", ...payload };
  const rows = await q`
    INSERT INTO editor_jobs (id, status, stage, payload)
    VALUES (${id}, 'pending', 'queued', ${JSON.stringify(body)}::jsonb)
    RETURNING *
  `;
  return rows[0];
}

export async function enqueueRevision(id, notes) {
  const q = sql();
  const existing = await getEditorJob(id);
  const hookT0 = existing?.result?.hook_t0;
  const patch = { revision_notes: notes };
  if (hookT0 != null) {
    patch.hook_t0 = hookT0;
  }
  const rows = await q`
    UPDATE editor_jobs
    SET status = 'pending',
        stage = 'revision',
        progress = 0,
        payload = payload || ${JSON.stringify(patch)}::jsonb,
        error = NULL,
        updated_at = NOW()
    WHERE id = ${id}
    RETURNING *
  `;
  return rows[0] ?? null;
}

export async function listJobEvents(jobId, afterId = 0) {
  const q = sql();
  return q`
    SELECT id, level, message, created_at
    FROM editor_job_events
    WHERE job_id = ${jobId} AND id > ${afterId}
    ORDER BY id ASC
    LIMIT 200
  `;
}

export async function appendJobEvent(jobId, message, level = "info") {
  const q = sql();
  await q`
    INSERT INTO editor_job_events (job_id, level, message)
    VALUES (${jobId}, ${level}, ${message})
  `;
}