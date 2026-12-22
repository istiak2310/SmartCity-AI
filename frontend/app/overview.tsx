"use client";

import { useEffect, useState } from "react";
import { ApiError, errorMessage, request, type Report } from "./api";

type OverviewData = {
  statuses: Record<string, number>;
  categories: Record<string, number>;
  overdue: number;
  urgent: number;
  recent: Pick<Report, "id" | "title" | "category" | "status" | "created_at">[];
};

const stages = [
  { key: "submitted", label: "Submitted", color: "#82b4fd" },
  { key: "assigned", label: "Assigned", color: "#b69afa" },
  { key: "in_progress", label: "In progress", color: "#efbc62" },
  { key: "resolved", label: "Resolved", color: "#60e5bc" },
];

export function Overview({ token, role, expire, openReports, newReport }: {
  token: string;
  role: string;
  expire: () => void;
  openReports: () => void;
  newReport: () => void;
}) {
  const [data, setData] = useState<OverviewData>();
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    request<OverviewData>("/complaints/overview", { token, signal: controller.signal })
      .then((result) => { if (!controller.signal.aborted) setData(result); })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) expire();
        else setError(errorMessage(failure));
      });
    return () => controller.abort();
  }, [token, expire, reload]);

  if (error) return <section className="panel"><p className="error" role="alert">{error}</p>
    <button className="secondary" onClick={() => { setError(""); setReload((value) => value + 1); }}>Try again</button>
  </section>;
  if (!data) return <p role="status">Loading overview…</p>;

  const total = Object.values(data.statuses).reduce((sum, count) => sum + count, 0);
  const resolved = data.statuses.resolved ?? 0;
  const active = total - resolved;
  const percent = total ? Math.round(resolved / total * 100) : 0;
  const metrics = [
    { label: "Total reports", count: total, color: "#82b4fd", icon: "▤" },
    { label: "Open reports", count: active, color: "#efbc62", icon: "◷" },
    { label: "Resolved", count: resolved, color: "#60e5bc", icon: "✓" },
    { label: "Overdue", count: data.overdue, color: "#f2a0a9", icon: "!" },
    { label: "Urgent", count: data.urgent, color: "#f2a0a9", icon: "!" },
  ];
  const categories = Object.entries(data.categories).sort((a, b) => b[1] - a[1]).slice(0, 5);

  return (
    <div className="overview-content">
      <div className="metric-grid">
        {metrics.map((metric) => <article className="metric-card" key={metric.label}>
          <span className="metric-icon" style={{ color: metric.color, backgroundColor: metric.color + "15" }} aria-hidden="true">{metric.icon}</span>
          <span className="metric-label">{metric.label}</span>
          <strong>{metric.count.toLocaleString()}</strong>
        </article>)}
      </div>
      <div className="insight-grid">
        <section className="panel insight-panel">
          <h2>Resolution progress</h2>
          <div className="resolution-layout">
            <div className="resolution-ring" style={{ background: `conic-gradient(var(--accent) ${percent}%, #263443 ${percent}%)` }}
              role="img" aria-label={`${percent}% of reports resolved`}>
              <div><strong>{percent}%</strong><small>Resolved</small></div>
            </div>
            <div className="stage-list">
              {stages.map((stage) => <div key={stage.key}>
                <span className="stage-label"><i style={{ background: stage.color }} />{stage.label}</span>
                <strong>{data.statuses[stage.key] ?? 0}</strong>
              </div>)}
            </div>
          </div>
        </section>
        <section className="panel insight-panel">
          <h2>Issue categories</h2>
          {categories.length ? <div className="category-chart">
            {categories.map(([name, count]) => <div className="chart-row" key={name}>
              <div><span>{name}</span><strong>{count}</strong></div>
              <div className="chart-track"><span style={{ width: `${count / categories[0][1] * 100}%` }} /></div>
            </div>)}
          </div> : <p className="empty-reports">Category totals will appear when reports are available.</p>}
        </section>
      </div>
      <section className="panel recent-panel">
        <div className="panel-heading">
          <h2>Recent reports</h2>
          <button className="text-button" onClick={openReports}>View all reports <span aria-hidden="true">↗</span></button>
        </div>
        {data.recent.length ? <div className="recent-table">
          <table>
            <thead><tr><th>Issue</th><th>Category</th><th>Status</th><th>Submitted</th></tr></thead>
            <tbody>{data.recent.map((report) => <tr key={report.id}>
              <td><strong>{report.title}</strong></td>
              <td>{report.category}</td>
              <td><span className="status" data-status={report.status}>{report.status.replaceAll("_", " ")}</span></td>
              <td>{new Date(report.created_at).toLocaleDateString()}</td>
            </tr>)}</tbody>
          </table>
        </div> : <div className="empty-reports"><p>No reports yet.</p>{role === "citizen" &&
          <button className="primary" onClick={newReport}>Report an issue</button>}</div>}
      </section>
    </div>
  );
}
