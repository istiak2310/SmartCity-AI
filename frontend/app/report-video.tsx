"use client";

import { useEffect, useState } from "react";

export function ReportVideo({ id, token }: { id: string; token: string }) {
  const [source, setSource] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let url = "";
    fetch(`/api/v1/complaints/${id}/video`, {
      headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: controller.signal,
    }).then((response) => {
      if (!response.ok) throw new Error("Video unavailable");
      return response.blob();
    }).then((blob) => {
      if (controller.signal.aborted) return;
      url = URL.createObjectURL(blob);
      setSource(url);
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [id, token]);
  if (failed) return <p role="status">Video unavailable.</p>;
  if (!source) return <p role="status">Loading video…</p>;
  return <video className="report-photo" src={source} controls preload="metadata" />;
}
