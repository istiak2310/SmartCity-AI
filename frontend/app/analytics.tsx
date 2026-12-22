"use client";

import { useEffect, useState } from "react";
import { ApiError, errorMessage, request } from "./api";

type AnalyticsData = {
  daily: { date: string; count: number }[];
  departments: { name: string; total: number; open: number; overdue: number }[];
  categories: { name: string; count: number }[];
  forecast: { method: string; daily_estimate: number; next_week: number; holdout_mae: number; naive_mae: number; observations: number } | null;
  median_resolution_hours: number | null;
  resolution_samples: number;
  resolution_forecast: { estimate_hours: number; holdout_mae_hours: number; samples: number } | null;
  recurring: { latitude: number; longitude: number; category: string; count: number }[];
  hotspot_forecast: { latitude: number; longitude: number; next_week_estimate: number }[];
  hotspot_holdout_mae: number | null;
};

export function Analytics({ token, expire }: { token: string; expire: () => void }) {
  const [data, setData] = useState<AnalyticsData>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    request<AnalyticsData>("/admin/analytics", { token, signal: controller.signal })
      .then((result) => { if (!controller.signal.aborted) setData(result); })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) expire();
        else setError(errorMessage(failure));
      });
    return () => controller.abort();
  }, [token, expire]);
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!data) return <p role="status">Loading analytics…</p>;
  const max = Math.max(1, ...data.daily.map((day) => day.count));
  return <div className="overview-content">
    <section className="panel">
      <h2>Report volume (last 60 days)</h2>
      <div className="daily-chart" role="img" aria-label="Daily report volume">
        {data.daily.map((day) => <span key={day.date} title={`${day.date}: ${day.count}`}
          style={{ height: `${day.count / max * 100}%` }} />)}
      </div>
      <p>{data.daily[0].date} – {data.daily.at(-1)?.date}</p>
    </section>
    <div className="insight-grid">
      <section className="panel"><h2>Volume forecast</h2>
        {data.forecast ? <><p>Estimated reports next week: <strong>{data.forecast.next_week}</strong></p>
          <p>{data.forecast.method}, {data.forecast.observations} historical days. Holdout MAE {data.forecast.holdout_mae} reports/day.</p></>
          : <p>Forecast unavailable until at least 28 complete historical days and 20 reports are available.</p>}
      </section>
      <section className="panel"><h2>Resolution duration</h2>
        <p>{data.median_resolution_hours === null ? "No completed resolution history." :
          `Historical median ${data.median_resolution_hours} hours across ${data.resolution_samples} resolutions.`}</p>
        {data.resolution_forecast && <p>Baseline estimate: {data.resolution_forecast.estimate_hours} hours; holdout mean absolute error {data.resolution_forecast.holdout_mae_hours} hours.</p>}
      </section>
    </div>
    <section className="panel"><h2>Department workload</h2>
      <div className="recent-table"><table><thead><tr><th>Department</th><th>Total</th><th>Open</th><th>Overdue</th></tr></thead>
        <tbody>{data.departments.map((department) => <tr key={department.name}>
          <td>{department.name}</td><td>{department.total}</td><td>{department.open}</td><td>{department.overdue}</td>
        </tr>)}</tbody></table></div>
    </section>
    <div className="insight-grid">
      <section className="panel"><h2>Recurring issues by area</h2>
        {!data.recurring.length && <p>No repeated category and grid-cell combinations yet.</p>}
        <ul className="notification-list">{data.recurring.map((item) => <li key={`${item.latitude}:${item.longitude}:${item.category}`}>
          <div><strong>{item.category}</strong><p>{item.latitude}, {item.longitude}</p></div>{item.count}
        </li>)}</ul>
      </section>
      <section className="panel"><h2>Potential next-week hotspots</h2>
        {!data.hotspot_forecast.length && <p>Insufficient historical or recent reports.</p>}
        <ul className="notification-list">{data.hotspot_forecast.map((item) => <li key={`${item.latitude}:${item.longitude}`}>
          <div>{item.latitude}, {item.longitude}</div>{item.next_week_estimate}
        </li>)}</ul>
        <p className="field-help">Baseline repeats the previous complete week's count per grid cell.
          {data.hotspot_holdout_mae !== null && ` Holdout MAE: ${data.hotspot_holdout_mae} reports per cell.`}</p>
      </section>
    </div>
  </div>;
}
