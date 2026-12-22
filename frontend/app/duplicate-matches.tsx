"use client";

import { useEffect, useState } from "react";
import { ApiError, errorMessage, request } from "./api";

export type DuplicateResults = {
  matches: { id: string; title: string; category: string; status: string; distance_m: number; similarity: number }[];
  radius_m: number;
  model_version: string;
};

export function DuplicateMatches({ results }: { results: DuplicateResults }) {
  return <>
    {results.matches.length === 0
      ? <p className="field-help">No likely duplicates found within {results.radius_m} m.</p>
      : <ul className="duplicate-list">
        {results.matches.map((match) => <li key={match.id}>
          <strong>{match.title}</strong>
          <p className="report-meta">{match.category} · {match.status.replaceAll("_", " ")} · {match.distance_m} m away</p>
          <p className="field-help">Text similarity {Math.round(match.similarity * 100)}%</p>
        </li>)}
      </ul>}
    <p className="field-help">Review possible matches before deciding whether reports describe the same issue.</p>
  </>;
}

export function DuplicateReview({ reportId, token, expire }: { reportId: string; token: string; expire: () => void }) {
  const [results, setResults] = useState<DuplicateResults>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!attempt) return;
    const controller = new AbortController();
    setBusy(true);
    setError("");
    request<DuplicateResults>(`/ai/complaints/${reportId}/duplicates`, { token, signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setResults(data); })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) expire();
        else setError(errorMessage(failure));
      }).finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, [attempt, reportId, token, expire]);

  return <div className="category-suggestion">
    <button className="secondary" type="button" disabled={busy} onClick={() => {
      setResults(undefined);
      setAttempt((value) => value + 1);
    }}>{busy ? "Checking nearby reports…" : "Check for duplicates"}</button>
    {error && <p className="error" role="alert">{error}</p>}
    {results && <DuplicateMatches results={results} />}
  </div>;
}
