"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, errorMessage, request } from "./api";

type Prediction = {
  category: string | null;
  score: number | null;
  model_version: string;
};

type Props = {
  token: string;
  expire: () => void;
  disabled?: boolean;
} & (
  { title: string; description: string; onApply: (category: string) => void; reportId?: never }
  | { reportId: string; title?: never; description?: never; onApply?: never }
);

export function CategorySuggestion(props: Props) {
  const [prediction, setPrediction] = useState<Prediction>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const activeRequest = useRef<AbortController>(null);
  const { token, expire, reportId, title, description } = props;

  useEffect(() => {
    setPrediction(undefined);
    setError("");
    setBusy(false);
    return () => activeRequest.current?.abort();
  }, [token, reportId, title, description]);

  async function suggest() {
    const controller = new AbortController();
    activeRequest.current?.abort();
    activeRequest.current = controller;
    setPrediction(undefined);
    setError("");
    setBusy(true);
    try {
      const result = reportId
        ? await request<Prediction>(`/ai/complaints/${reportId}/classification`, { token, signal: controller.signal })
        : await request<Prediction>("/ai/classify-text", {
            token, body: { title, description }, signal: controller.signal,
          });
      if (!controller.signal.aborted) setPrediction(result);
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  const missingText = !reportId && (!title?.trim() || !description?.trim());
  return (
    <div className="category-suggestion">
      <button type="button" className="secondary" onClick={suggest} disabled={busy || missingText || props.disabled}>
        {busy ? "Analyzing…" : "Suggest category with AI"}
      </button>
      {missingText && <p className="field-help">Enter a title and description first.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {prediction && <div role="status">
        {prediction.category ? <>
          <p><strong>{prediction.category}</strong> · Model score {Math.round((prediction.score ?? 0) * 100)}%</p>
          {props.onApply && (
            <button type="button" className="secondary" disabled={props.disabled}
              onClick={() => props.onApply?.(prediction.category!)}>Use suggested category</button>
          )}
        </> : <p>No confident category suggestion. Review the report manually.</p>}
        <p className="field-help">English text model. The score is an estimate. Human review required.</p>
      </div>}
    </div>
  );
}
