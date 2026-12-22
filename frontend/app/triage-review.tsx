"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ApiError, errorMessage, request, type Report } from "./api";

type Prediction = { category: string | null; score: number | null; model_version: string };
type Analysis = {
  state: string;
  attempts: number;
  error: string | null;
  result: { summary: string; suggested_priority: string; priority_reasons: string[]; text: Prediction; image: Prediction | null } | null;
};
type Audit = { id: string; note: string; visibility: string; created_at: string };

export function ImageSuggestion({ photo, token, expire, apply }: {
  photo: File | null; token: string; expire: () => void; apply: (category: string) => void;
}) {
  const [prediction, setPrediction] = useState<Prediction>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    setPrediction(undefined);
    setError("");
    setBusy(false);
    setAttempt(0);
  }, [photo]);
  useEffect(() => {
    if (!attempt || !photo) return;
    const controller = new AbortController();
    const body = new FormData();
    body.set("photo", photo);
    setBusy(true);
    request<Prediction>("/ai/classify-image", { token, body, signal: controller.signal })
      .then((result) => { if (!controller.signal.aborted) setPrediction(result); })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) expire();
        else setError(errorMessage(failure));
      }).finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, [attempt, photo, token, expire]);
  if (!photo) return null;
  return <div className="category-suggestion">
    <button type="button" className="secondary" disabled={busy} onClick={() => setAttempt((value) => value + 1)}>
      {busy ? "Analyzing photo…" : "Suggest category from photo"}
    </button>
    {error && <p className="error" role="alert">{error}</p>}
    {prediction && <p role="status">{prediction.category ? <>
      <strong>{prediction.category}</strong> · Model score {Math.round((prediction.score ?? 0) * 100)}% <button type="button" className="inline-link"
        onClick={() => apply(prediction.category!)}>Use suggestion</button>
    </> : "No confident image suggestion. Choose the category manually."}</p>}
  </div>;
}

export function TriageReview<T extends Report>({ report, token, expire, onUpdate, categories }: {
  report: T; token: string; expire: () => void; onUpdate: (report: T) => void; categories: string[];
}) {
  const [analysis, setAnalysis] = useState<Analysis>();
  const [audit, setAudit] = useState<Audit[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const load = () => Promise.all([
      request<Analysis>(`/ai/complaints/${report.id}/analysis`, { token, signal: controller.signal }),
      request<Audit[]>(`/admin/complaints/${report.id}/audit`, { token, signal: controller.signal }),
    ]).then(([result, history]) => {
      if (!controller.signal.aborted) { setAnalysis(result); setAudit(history); }
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    });
    void load();
    const timer = window.setInterval(load, 10_000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [report.id, token, expire, revision]);

  async function save(event: FormEvent<HTMLFormElement>, note = false) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError("");
    try {
      if (note) {
        await request(`/admin/complaints/${report.id}/notes`, { token, body: { note: data.get("note") } });
        form.reset();
      } else {
        const updated = await request<T>(`/admin/complaints/${report.id}/triage`, {
          token, method: "PATCH", body: { category: data.get("category"), priority: data.get("priority") },
        });
        onUpdate(updated);
      }
      setRevision((value) => value + 1);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    } finally { setBusy(false); }
  }
  async function retry() {
    try {
      await request(`/ai/complaints/${report.id}/analysis/retry`, { token, body: {} });
      setRevision((value) => value + 1);
    } catch (failure) { setError(errorMessage(failure)); }
  }
  return <section className="category-suggestion">
    <h3>AI triage and review</h3>
    {analysis?.state === "pending" && <p role="status">Background analysis pending.</p>}
    {analysis?.state === "failed" && <p>{analysis.error} <button className="secondary" onClick={retry}>Retry analysis</button></p>}
    {analysis?.result && <div>
      <p><strong>Summary</strong> {analysis.result.summary}</p>
      <p>Text category: {analysis.result.text.category ?? "Uncertain"}</p>
      {analysis.result.image && <p>Image category: {analysis.result.image.category ?? "Uncertain"}</p>}
      <p>Suggested priority: {analysis.result.suggested_priority}</p>
      <p className="field-help">{analysis.result.priority_reasons.join(" ")}</p>
    </div>}
    <form onSubmit={save}>
      <label>Reviewed category<select name="category" defaultValue={report.category}>
        {!categories.includes(report.category) && <option>{report.category}</option>}
        {categories.map((category) => <option key={category}>{category}</option>)}
      </select></label>
      <label>Official priority<select name="priority" defaultValue={report.priority ?? "medium"}>
        {["low", "medium", "high", "urgent"].map((priority) => <option key={priority}>{priority}</option>)}
      </select></label>
      <button className="primary" disabled={busy}>Save reviewed triage</button>
    </form>
    <form onSubmit={(event) => save(event, true)}>
      <label>Internal administrative note<textarea name="note" required maxLength={1000} rows={2} /></label>
      <button className="secondary" disabled={busy}>Add internal note</button>
    </form>
    <h3>Activity history</h3>
    <ul className="notification-list">{audit.map((entry) => <li key={entry.id}>
      <div><strong>{entry.note}</strong><p>{entry.visibility} · {new Date(entry.created_at).toLocaleString()}</p></div>
    </li>)}</ul>
    {error && <p className="error" role="alert">{error}</p>}
  </section>;
}
