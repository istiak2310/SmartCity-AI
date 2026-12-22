"use client";

import { useEffect, useRef, useState } from "react";
import { circle, circleMarker, featureGroup, map, tileLayer } from "leaflet";
import { ApiError, errorMessage, request } from "./api";
import "leaflet/dist/leaflet.css";

type MapData = {
  points: { id: string; title: string; category: string; latitude: number; longitude: number; status: string }[];
  hotspots: { latitude: number; longitude: number; count: number }[];
  truncated: boolean;
};

export default function CityMap({ token, expire }: { token: string; expire: () => void }) {
  const container = useRef<HTMLDivElement>(null);
  const [data, setData] = useState<MapData>();
  const [error, setError] = useState("");
  const [hotspots, setHotspots] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    request<MapData>("/reports/map", { token, signal: controller.signal })
      .then((result) => { if (!controller.signal.aborted) setData(result); })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) expire();
        else setError(errorMessage(failure));
      });
    return () => controller.abort();
  }, [token, expire]);
  useEffect(() => {
    if (!data || !container.current) return;
    const instance = map(container.current, { maxZoom: 18 }).setView([23.81, 90.41], 12);
    tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 18,
    }).addTo(instance);
    const group = featureGroup().addTo(instance);
    if (hotspots) {
      for (const point of data.hotspots) {
        circle([point.latitude, point.longitude], { radius: 130, color: "#f5ae62", fillOpacity: .40 })
          .bindPopup(`${point.count} open reports in this area`).addTo(group);
      }
    } else {
      for (const point of data.points) {
        const popup = document.createElement("div");
        popup.textContent = `${point.title} · ${point.category} · ${point.status.replaceAll("_", " ")}`;
        circleMarker([point.latitude, point.longitude], {
          radius: 7, color: point.status === "resolved" ? "#60e5bc" : "#efbc62", fillOpacity: .9,
        }).bindPopup(popup).addTo(group);
      }
    }
    if (group.getLayers().length) instance.fitBounds(group.getBounds(), { padding: [30, 30], maxZoom: 15 });
    return () => { instance.remove(); };
  }, [data, hotspots]);
  return <section className="panel">
    <div className="panel-heading">
      <h2>{hotspots ? "Open issue hotspots" : "Report locations"}</h2>
      <button className="secondary" onClick={() => setHotspots((value) => !value)}>
        {hotspots ? "Show individual reports" : "Show hotspots"}
      </button>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {!data && !error && <p role="status">Loading map…</p>}
    {data && <>
      <div className="location-map city-map" ref={container} role="region" aria-label="City report map" />
      <p>{data.points.length} visible reports{data.truncated ? " (latest 1,000)" : ""}. {hotspots && "Hotspots group open reports by approximately 0.001-degree cells."}</p>
    </>}
  </section>;
}
