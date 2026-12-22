"use client";

import { useEffect, useRef, useState } from "react";
import { circleMarker, map, tileLayer, type CircleMarker, type Map } from "leaflet";
import "leaflet/dist/leaflet.css";

type Props = {
  latitude: string;
  longitude: string;
  onSelect: (latitude: string, longitude: string) => void;
};

export default function LocationMap({ latitude, longitude, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<Map>(null);
  const marker = useRef<CircleMarker>(null);
  const [tilesFailed, setTilesFailed] = useState(false);
  const [locationError, setLocationError] = useState("");

  useEffect(() => {
    if (!container.current) return;
    const instance = map(container.current, { scrollWheelZoom: false, maxZoom: 19 })
      .setView([23.8103, 90.4125], 12);
    mapRef.current = instance;
    const tiles = tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    });
    tiles.on("tileerror", () => setTilesFailed(true));
    tiles.on("tileload", () => setTilesFailed(false));
    tiles.addTo(instance);
    instance.on("click", (event) => {
      const point = event.latlng.wrap();
      onSelect(point.lat.toFixed(6), point.lng.toFixed(6));
    });
    return () => {
      instance.remove();
      mapRef.current = null;
      marker.current = null;
    };
  }, [onSelect]);

  useEffect(() => {
    const instance = mapRef.current;
    if (!instance) return;
    const lat = Number(latitude);
    const lng = Number(longitude);
    if (!latitude || !longitude || !Number.isFinite(lat) || !Number.isFinite(lng) ||
      Math.abs(lat) > 90 || Math.abs(lng) > 180) {
      marker.current?.remove();
      marker.current = null;
      return;
    }
    if (marker.current) marker.current.setLatLng([lat, lng]);
    else marker.current = circleMarker([lat, lng], {
      color: "#081118", fillColor: "#60e5bc", fillOpacity: 1, radius: 9, weight: 3, interactive: false,
    }).addTo(instance);
  }, [latitude, longitude, onSelect]);

  return (
    <>
      <p className="field-help" id="map-help">Click the map or enter coordinates below. Use arrow keys to pan when the map has focus.</p>
      <div className="location-map" ref={container} role="region" aria-label="Report location map" aria-describedby="map-help" />
      <button type="button" className="secondary map-center" onClick={() => {
        setLocationError("");
        if (!navigator.geolocation) { setLocationError("Geolocation is unavailable in this browser."); return; }
        navigator.geolocation.getCurrentPosition(({ coords }) => {
          onSelect(coords.latitude.toFixed(6), coords.longitude.toFixed(6));
          mapRef.current?.setView([coords.latitude, coords.longitude], 16);
        }, () => setLocationError("Could not access your location. Select a point on the map or enter coordinates."),
        { timeout: 10000 });
      }}>Use my current location</button>
      {locationError && <p role="status" className="field-help">{locationError}</p>}
      {tilesFailed ? (
        <p className="field-help" role="status">Some map tiles couldn’t load. You can enter coordinates below.</p>
      ) : (
        <button type="button" className="secondary map-center" onClick={() => {
          const point = mapRef.current?.getCenter().wrap();
          if (point) onSelect(point.lat.toFixed(6), point.lng.toFixed(6));
        }}>Use map center</button>
      )}
    </>
  );
}
