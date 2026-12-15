import { useEffect, useState } from "react";

export function ReportPhoto({
  id, token, kind = "original",
}: { id: string; token: string; kind?: "original" | "resolution" }) {
  const [source, setSource] = useState("");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let url = "";
    fetch(`/api/v1/complaints/${id}/photo?kind=${kind}`, {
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
  }, [id, token, kind]);

  if (failed) return <p role="status">Photo unavailable.</p>;
  if (!source) return <p role="status">Loading photo…</p>;
  const label = kind === "original" ? "Original report photo" : "Resolution photo";
  return <figure className="report-photo-figure">
    <img className="report-photo" src={source} alt={label} />
    <figcaption>{label}</figcaption>
  </figure>;
}
