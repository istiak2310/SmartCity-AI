"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ApiError, errorMessage, request } from "./api";

type Answer = { answer: string; sources: { title: string; excerpt: string }[] };
type Department = { id: string; name: string };
type Doc = { id: string; title: string; department: string };

export function CityAssistant({ token, role, expire }: { token: string; role: string; expire: () => void }) {
  const [answer, setAnswer] = useState<Answer>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [documents, setDocuments] = useState<Doc[]>([]);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (role !== "admin") return;
    const controller = new AbortController();
    Promise.all([
      request<Department[]>("/admin/departments", { token, signal: controller.signal }),
      request<Doc[]>("/admin/department-documents", { token, signal: controller.signal }),
    ]).then(([list, docs]) => {
      if (!controller.signal.aborted) { setDepartments(list); setDocuments(docs); }
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(errorMessage(failure));
    });
    return () => controller.abort();
  }, [token, role, revision]);
  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true); setError(""); setAnswer(undefined);
    try {
      setAnswer(await request<Answer>("/assistant/ask", { token, body: { question: data.get("question") } }));
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    } finally { setBusy(false); }
  }
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = new FormData(form);
    setBusy(true); setError(""); setNotice("");
    try {
      await request("/admin/department-documents", { token, body });
      form.reset();
      setNotice("Document indexed.");
      setRevision((value) => value + 1);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    } finally { setBusy(false); }
  }
  return <div className="overview-content">
    <section className="panel">
      <h2>Ask about city reports</h2>
      <form onSubmit={ask}>
        <label>Question<textarea name="question" rows={3} maxLength={500} required placeholder="How many open reports have exceeded their SLA?" /></label>
        <button className="primary" disabled={busy}>{busy ? "Working…" : "Ask assistant"}</button>
      </form>
      {answer && <div className="category-suggestion">
        <h3>Answer</h3><p>{answer.answer}</p>
        <h3>Sources</h3>
        {answer.sources.length ? <ul className="duplicate-list">{answer.sources.map((source, index) =>
          <li key={index}><strong>{source.title}</strong><p>{source.excerpt}</p></li>)}</ul> : <p>No relevant sources found.</p>}
      </div>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
    {role === "admin" && <section className="panel">
      <h2>Department knowledge</h2>
      <form onSubmit={upload}>
        <label>Department<select name="department_id" required defaultValue="">
          <option value="" disabled>Choose a department</option>
          {departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}
        </select></label>
        <label>Document title<input name="title" required maxLength={200} /></label>
        <label>Document<input name="file" type="file" required accept=".txt,.md,.pdf" /></label>
        <button className="secondary" disabled={busy || departments.length === 0}>Upload and index</button>
      </form>
      {notice && <p className="success" role="status">{notice}</p>}
      <ul className="notification-list">{documents.map((doc) =>
        <li key={doc.id}><div><strong>{doc.title}</strong><p>{doc.department}</p></div></li>)}</ul>
    </section>}
  </div>;
}
