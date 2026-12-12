import { useEffect, useState } from "react";

export function ReportPhoto({ id, token }: { id: string; token: string }) {
  const [source, setSource] = useState("");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let url = "";
    fetch(`/api/v1/complaints/${id}/photo`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: controller.signal,
    }).then((response) => {
      if (!response.ok) throw new Error("Photo unavailable");
      return response.blob();
    }).then((blob) => {
      if (controller.signal.aborted) return;
      url = URL.createObjectURL(blob);
      setSource(url);
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true);
    });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, token]);

  if (failed) return <p role="status">Photo unavailable.</p>;
  if (!source) return <p role="status">Loading photo…</p>;
  return <img className="report-photo" src={source} alt="Photo attached to this report" />;
}
