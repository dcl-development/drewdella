"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import "./EditorClient.css";

const PART_SIZE = 8 * 1024 * 1024;

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    credentials: "same-origin",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

async function uploadFile(jobId, file, onProgress) {
  const useMultipart = file.size > PART_SIZE;
  if (!useMultipart) {
    const { url, key } = await api("/api/editor/presign", {
      method: "POST",
      body: JSON.stringify({
        action: "put",
        jobId,
        filename: file.name,
        contentType: file.type || "application/octet-stream",
      }),
    });
    await fetch(url, {
      method: "PUT",
      body: file,
      headers: { "Content-Type": file.type || "application/octet-stream" },
    });
    onProgress?.(1);
    return key;
  }

  const { uploadId, key } = await api("/api/editor/presign", {
    method: "POST",
    body: JSON.stringify({
      action: "multipart_create",
      jobId,
      filename: file.name,
      contentType: file.type || "application/octet-stream",
    }),
  });

  const parts = [];
  let partNumber = 1;
  let offset = 0;
  while (offset < file.size) {
    const chunk = file.slice(offset, offset + PART_SIZE);
    const { url } = await api("/api/editor/presign", {
      method: "POST",
      body: JSON.stringify({
        action: "multipart_part",
        jobId,
        filename: file.name,
        uploadId,
        partNumber,
      }),
    });
    const putRes = await fetch(url, { method: "PUT", body: chunk });
    const etag = putRes.headers.get("ETag");
    parts.push({ PartNumber: partNumber, ETag: etag?.replace(/"/g, "") });
    offset += PART_SIZE;
    partNumber += 1;
    onProgress?.(Math.min(1, offset / file.size));
  }

  await api("/api/editor/presign", {
    method: "POST",
    body: JSON.stringify({
      action: "multipart_complete",
      jobId,
      filename: file.name,
      uploadId,
      parts,
    }),
  });
  return key;
}

function Login({ onSuccess }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/api/editor/auth", {
        method: "POST",
        body: JSON.stringify({ password }),
      });
      onSuccess();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="editor-card editor-login" onSubmit={submit}>
      <h1 className="editor-title">Music video editor</h1>
      <p className="editor-muted">Private tool for Drew. Enter the studio password.</p>
      <label className="editor-label">
        Password
        <input
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      {error ? <p className="editor-error">{error}</p> : null}
      <button type="submit" className="editor-btn" disabled={busy}>
        {busy ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}

export default function EditorClient({ configured, initialAuthed = false }) {
  const [authed, setAuthed] = useState(initialAuthed ? true : null);
  const [jobs, setJobs] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [uploadMsg, setUploadMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const refreshJobs = useCallback(async () => {
    const data = await api("/api/editor/jobs");
    setJobs(data.jobs || []);
  }, []);

  const refreshDetail = useCallback(async (id) => {
    if (!id) return;
    const data = await api(`/api/editor/jobs/${id}`);
    setDetail(data);
  }, []);

  useEffect(() => {
    if (authed !== true) return;
    refreshJobs().catch(() => {});
    const t = setInterval(() => refreshJobs().catch(() => {}), 8000);
    return () => clearInterval(t);
  }, [authed, refreshJobs]);

  useEffect(() => {
    if (!selectedId || authed !== true) return;
    refreshDetail(selectedId).catch(() => {});
    const t = setInterval(() => refreshDetail(selectedId).catch(() => {}), 5000);
    return () => clearInterval(t);
  }, [selectedId, authed, refreshDetail]);

  const selectedJob = detail?.job;

  const outputKeys = useMemo(() => {
    const r = selectedJob?.result;
    if (!r || !selectedJob?.id) return {};
    const base = `editor/${selectedJob.id}/out`;
    return {
      main: `${base}/main.mp4`,
      hook: `${base}/hook_9x16.mp4`,
      edl: `${base}/edl.json`,
    };
  }, [selectedJob]);

  async function signDownload(key) {
    const { url } = await api("/api/editor/download", {
      method: "POST",
      body: JSON.stringify({ key }),
    });
    window.open(url, "_blank", "noopener,noreferrer");
  }

  async function handleDrop(e) {
    e.preventDefault();
    const files = [...(e.dataTransfer?.files || [])];
    await startUpload(files);
  }

  async function handleFileInput(e) {
    const files = [...(e.target.files || [])];
    await startUpload(files);
  }

  async function startUpload(files) {
    if (!files.length) return;
    setBusy(true);
    setUploadMsg("Preparing upload…");
    try {
      const { jobId } = await api("/api/editor/presign", {
        method: "POST",
        body: JSON.stringify({ action: "new_job_id" }),
      });

      const audio = files.find((f) => /\.(mp3|wav)$/i.test(f.name));
      const clips = files.filter((f) => /\.(mp4|mov|m4v)$/i.test(f.name));
      if (!audio || !clips.length) {
        throw new Error("Drop one song (MP3/WAV) and at least one video clip.");
      }

      setUploadMsg(`Uploading song…`);
      const songKey = await uploadFile(jobId, audio, () => {});

      const clipMeta = [];
      for (let i = 0; i < clips.length; i += 1) {
        setUploadMsg(`Uploading clip ${i + 1} of ${clips.length}…`);
        const key = await uploadFile(jobId, clips[i]);
        clipMeta.push({ name: clips[i].name, key });
      }

      setUploadMsg("Starting render job…");
      const { job } = await api("/api/editor/jobs", {
        method: "POST",
        body: JSON.stringify({
          jobId,
          title: title || audio.name.replace(/\.[^.]+$/, ""),
          songKey,
          songName: audio.name,
          clips: clipMeta,
        }),
      });
      setSelectedId(job.id);
      await refreshJobs();
      setUploadMsg("Job queued. The worker will render when it picks this up.");
    } catch (err) {
      setUploadMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitRevision(e) {
    e.preventDefault();
    if (!selectedId || !notes.trim()) return;
    setBusy(true);
    try {
      await api(`/api/editor/jobs/${selectedId}/revise`, {
        method: "POST",
        body: JSON.stringify({ notes }),
      });
      setNotes("");
      await refreshDetail(selectedId);
      await refreshJobs();
    } catch (err) {
      setUploadMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!configured) {
    return (
      <div className="editor-wrap">
        <div className="editor-card">
          <h1 className="editor-title">Music video editor</h1>
          <p className="editor-muted">
            Not enabled on this deployment yet. Add editor env vars on Vercel Preview
            and run the worker container.
          </p>
        </div>
      </div>
    );
  }

  if (authed !== true) {
    return (
      <div className="editor-wrap">
        <Login onSuccess={() => setAuthed(true)} />
      </div>
    );
  }

  return (
    <div className="editor-wrap">
      <header className="editor-header">
        <h1 className="editor-title">Music video editor</h1>
        <button
          type="button"
          className="editor-link"
          onClick={() => api("/api/editor/auth", { method: "DELETE" }).then(() => setAuthed(false))}
        >
          Sign out
        </button>
      </header>

      <div className="editor-grid">
        <section className="editor-card">
          <h2 className="editor-h2">New cut</h2>
          <label className="editor-label">
            Project title (optional)
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Sorry in advance" />
          </label>
          <div
            className="editor-drop"
            onDragOver={(e) => e.preventDefault()}
            onDrop={handleDrop}
          >
            <p>Drag a folder of clips plus one MP3/WAV here</p>
            <label className="editor-btn editor-btn--secondary">
              Choose files
              <input type="file" multiple hidden onChange={handleFileInput} />
            </label>
          </div>
          {uploadMsg ? <p className="editor-muted">{uploadMsg}</p> : null}
          {busy ? <p className="editor-muted">Working…</p> : null}
        </section>

        <section className="editor-card">
          <h2 className="editor-h2">Jobs</h2>
          <ul className="editor-job-list">
            {jobs.map((job) => (
              <li key={job.id}>
                <button
                  type="button"
                  className={
                    selectedId === job.id ? "editor-job editor-job--active" : "editor-job"
                  }
                  onClick={() => setSelectedId(job.id)}
                >
                  <span className="editor-job-title">
                    {job.payload?.title || job.id.slice(0, 8)}
                  </span>
                  <span className="editor-job-meta">
                    {job.status} · {Math.round((job.progress || 0) * 100)}% · {job.stage}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {selectedJob ? (
        <section className="editor-card editor-detail">
          <h2 className="editor-h2">Preview</h2>
          <p className="editor-muted">
            Status: {selectedJob.status} — {selectedJob.stage} (
            {Math.round((selectedJob.progress || 0) * 100)}%)
          </p>
          {selectedJob.error ? (
            <p className="editor-error">{selectedJob.error}</p>
          ) : null}
          {selectedJob.status === "completed" ? (
            <div className="editor-downloads">
              <button type="button" className="editor-btn" onClick={() => signDownload(outputKeys.main)}>
                Download 16×9 master
              </button>
              <button type="button" className="editor-btn" onClick={() => signDownload(outputKeys.hook)}>
                Download 9×16 hook
              </button>
            </div>
          ) : null}
          {selectedJob.result?.qa_main_pass === false ? (
            <p className="editor-error">QA flagged issues on the master — review notes and revise.</p>
          ) : null}

          <form className="editor-revise" onSubmit={submitRevision}>
            <label className="editor-label">
              Revision notes (plain English)
              <textarea
                rows={4}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="The first clip is too long; lose the guy in the white tee…"
              />
            </label>
            <button type="submit" className="editor-btn" disabled={busy || selectedJob.status === "processing"}>
              Request revision
            </button>
          </form>

          {selectedJob.result?.revision ? (
            <p className="editor-muted">
              Last revision applied {selectedJob.result.revision.rows} EDL rows (
              {selectedJob.result.notes?.slice(0, 80)}…)
            </p>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}