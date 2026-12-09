import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import * as maplibregl from "maplibre-gl";
import type { Feature, FeatureCollection, Polygon } from "geojson";
import { Layers } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useIsDark } from "@/hooks/use-media";
import { cn } from "@/lib/utils";

maplibregl.setWorkerUrl(`${import.meta.env.BASE_URL}maplibre/maplibre-gl-worker.mjs`);

export type MapCell = {
  lat: number;
  lon: number;
  v: number;
  props: Record<string, number | null>;
};

export type ColorMode = "sequential" | "diverging";

const SEQ = ["#0d0887", "#7e03a8", "#cc4778", "#f89540", "#f0f921"];
const DIV = ["#2563eb", "#93c5fd", "#e5e7eb", "#fca5a5", "#dc2626"];

function quantile(sorted: number[], q: number) {
  if (!sorted.length) return 0;
  return sorted[Math.min(sorted.length - 1, Math.floor(q * (sorted.length - 1)))];
}

// maplibre cannot parse oklch, so resolve any css color to rgb through a canvas
function cssToRgb(color: string) {
  const c = document.createElement("canvas").getContext("2d");
  if (!c) return "#888888";
  c.fillStyle = color;
  c.fillRect(0, 0, 1, 1);
  const [r, g, b] = c.getImageData(0, 0, 1, 1).data;
  return `rgb(${r},${g},${b})`;
}

export function colorScale(values: number[], mode: ColorMode) {
  if (mode === "diverging") {
    const abs = values.map(Math.abs).sort((a, b) => a - b);
    const m = Math.max(quantile(abs, 0.98), 1e-6);
    return { min: -m, max: m, stops: [-m, -m / 2, 0, m / 2, m], colors: DIV };
  }
  const sorted = [...values].sort((a, b) => a - b);
  const max = Math.max(quantile(sorted, 0.98), 1e-6);
  return { min: 0, max, stops: [0, 0.25, 0.5, 0.75, 1].map((t) => t * max), colors: SEQ };
}

function toGeoJson(cells: MapCell[], res: number): FeatureCollection<Polygon> {
  const features: Feature<Polygon>[] = cells.map((c) => ({
    type: "Feature",
    properties: { v: c.v, lat: c.lat, lon: c.lon, ...c.props },
    geometry: {
      type: "Polygon",
      coordinates: [
        [
          [c.lon, c.lat],
          [c.lon + res, c.lat],
          [c.lon + res, c.lat + res],
          [c.lon, c.lat + res],
          [c.lon, c.lat],
        ],
      ],
    },
  }));
  return { type: "FeatureCollection", features };
}

function viewportBbox(map: maplibregl.Map) {
  const b = map.getBounds();
  const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
  const r = (v: number) => Math.round(v * 100) / 100;
  const w = r(clamp(b.getWest(), -180, 180));
  const e = r(clamp(b.getEast(), -180, 180));
  const s = r(clamp(b.getSouth(), -90, 90));
  const n = r(clamp(b.getNorth(), -90, 90));
  if (e - w < 0.05 || n - s < 0.05) return undefined;
  return `${w},${s},${e},${n}`;
}

export function HeatMap({
  cells,
  resolution,
  mode,
  legendLabel,
  onBboxChange,
  renderHover,
  loading,
  empty,
  className,
}: {
  cells: MapCell[];
  resolution: number;
  mode: ColorMode;
  legendLabel: string;
  onBboxChange: (bbox: string | undefined) => void;
  renderHover: (props: Record<string, number | null>) => ReactNode;
  loading?: boolean;
  empty?: ReactNode;
  className?: string;
}) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const bboxCb = useRef(onBboxChange);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [basemap, setBasemap] = useState(true);
  const [hover, setHover] = useState<Record<string, number | null> | null>(null);
  const fitted = useRef(false);
  const dark = useIsDark();

  useEffect(() => {
    bboxCb.current = onBboxChange;
  }, [onBboxChange]);

  const scale = useMemo(() => colorScale(cells.map((c) => c.v), mode), [cells, mode]);

  useEffect(() => {
    if (!container.current) return;
    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: container.current,
        center: [112, 5],
        zoom: 1.6,
        minZoom: 0.5,
        maxZoom: 10,
        renderWorldCopies: false,
        attributionControl: { compact: true },
        style: {
          version: 8,
          sources: {
            osm: {
              type: "raster",
              tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
              tileSize: 256,
              maxzoom: 18,
              attribution:
                '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors',
            },
          },
          layers: [
            { id: "bg", type: "background", paint: { "background-color": "#cbd5e1" } },
            { id: "osm", type: "raster", source: "osm", paint: { "raster-opacity": 0.85 } },
          ],
        },
      });
    } catch {
      queueMicrotask(() => setFailed(true));
      return;
    }
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.once("style.load", () => {
      map.addSource("cells", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({
        id: "cells-fill",
        type: "fill",
        source: "cells",
        paint: { "fill-color": "#cc4778", "fill-opacity": 0.8 },
      });
      setReady(true);
    });
    let timer: number | undefined;
    map.on("moveend", (e) => {
      if (!(e as { originalEvent?: unknown }).originalEvent) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(() => bboxCb.current(viewportBbox(map)), 350);
    });
    map.on("mousemove", "cells-fill", (e) => {
      map.getCanvas().style.cursor = "crosshair";
      const f = e.features?.[0];
      if (f) setHover(f.properties as Record<string, number | null>);
    });
    map.on("mouseleave", "cells-fill", () => {
      map.getCanvas().style.cursor = "";
      setHover(null);
    });
    const ro = new ResizeObserver(() => map.resize());
    ro.observe(container.current);
    return () => {
      window.clearTimeout(timer);
      ro.disconnect();
      map.remove();
      mapRef.current = null;
      setReady(false);
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const src = map.getSource("cells") as maplibregl.GeoJSONSource | undefined;
    src?.setData(toGeoJson(cells, resolution));
    if (!fitted.current && cells.length > 0) {
      fitted.current = true;
      const b = new maplibregl.LngLatBounds();
      for (const c of cells) {
        b.extend([c.lon, c.lat]);
        b.extend([c.lon + resolution, c.lat + resolution]);
      }
      map.fitBounds(b, { padding: 40, maxZoom: 7, duration: 0 });
    }
  }, [cells, resolution, ready]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const expr: unknown[] = ["interpolate", ["linear"], ["get", "v"]];
    scale.stops.forEach((s, i) => expr.push(s, scale.colors[i]));
    map.setPaintProperty("cells-fill", "fill-color", expr as never);
  }, [scale, ready]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const bg = cssToRgb(getComputedStyle(document.documentElement).getPropertyValue("--map-bg").trim() || "#cbd5e1");
    map.setPaintProperty("bg", "background-color", bg);
    map.setPaintProperty("osm", "raster-brightness-max", dark ? 0.45 : 1);
    map.setPaintProperty("osm", "raster-saturation", dark ? -0.6 : -0.3);
    map.setLayoutProperty("osm", "visibility", basemap ? "visible" : "none");
  }, [dark, basemap, ready]);

  const gradient = `linear-gradient(to right, ${scale.colors.join(",")})`;

  return (
    <div className={cn("relative overflow-hidden rounded-lg border bg-map-bg", className)}>
      <div className="absolute inset-0">
        <div ref={container} className="size-full" />
      </div>
      {failed && (
        <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-muted-foreground">
          Peta tidak dapat dirender (WebGL tidak tersedia di peramban ini).
        </div>
      )}
      <Button
        size="sm"
        variant="secondary"
        className="absolute left-2 top-2 shadow"
        aria-pressed={basemap}
        onClick={() => setBasemap((b) => !b)}
      >
        <Layers /> Peta dasar {basemap ? "aktif" : "mati"}
      </Button>
      <div className="pointer-events-none absolute bottom-6 left-2 w-52 rounded-md border bg-card/90 p-2 text-xs shadow backdrop-blur">
        <p className="mb-1 font-medium">{legendLabel}</p>
        <div className="h-2.5 rounded-sm" style={{ background: gradient }} />
        <div className="mt-1 flex justify-between text-muted-foreground">
          <span>{scale.min.toLocaleString("id-ID", { maximumFractionDigits: 1 })}</span>
          <span>{scale.max.toLocaleString("id-ID", { maximumFractionDigits: 1 })}+</span>
        </div>
      </div>
      {hover && (
        <div className="pointer-events-none absolute right-2 bottom-6 max-w-[14rem] rounded-md border bg-card/95 p-2 text-xs shadow backdrop-blur">
          {renderHover(hover)}
        </div>
      )}
      {empty && (
        <div className="pointer-events-none absolute inset-x-4 top-14 mx-auto max-w-sm rounded-md border bg-card/95 p-3 text-center text-sm shadow">
          {empty}
        </div>
      )}
      {loading && (
        <div className="absolute inset-x-0 top-0 h-0.5 animate-pulse bg-primary" role="progressbar" aria-label="Memuat peta" />
      )}
    </div>
  );
}
