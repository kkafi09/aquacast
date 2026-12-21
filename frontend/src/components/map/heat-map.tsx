import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import * as maplibregl from "maplibre-gl";
import type { Feature, FeatureCollection, Polygon } from "geojson";
import { Globe, Layers, X } from "lucide-react";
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

// palet atlas laut: berurutan teal gelap & divergen berpusat di nol
const SEQ = ["#d8eef0", "#7cc1c9", "#24909b", "#005e6a", "#092635"];
const DIV = ["#005f73", "#8ecae6", "#eef2f5", "#f4a261", "#ae2012"];

function quantile(sorted: number[], q: number) {
  if (!sorted.length) return 0;
  return sorted[Math.min(sorted.length - 1, Math.floor(q * (sorted.length - 1)))];
}

function cssToRgb(color: string) {
  const c = document.createElement("canvas").getContext("2d");
  if (!c) return "#dbe7ed";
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
  const [tileFailed, setTileFailed] = useState(false);
  const [basemap, setBasemap] = useState(true);
  const [hover, setHover] = useState<Record<string, number | null> | null>(null);
  const [selected, setSelected] = useState<Record<string, number | null> | null>(null);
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
        center: [20, 10],
        zoom: 1.3,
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
            { id: "bg", type: "background", paint: { "background-color": "#dbe7ed" } },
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
        paint: { "fill-color": "#24909b", "fill-opacity": 0.85 },
      });
      setReady(true);
    });
    map.on("error", (ev) => {
      if ((ev as { sourceId?: string }).sourceId === "osm") {
        setTileFailed(true);
      }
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
    map.on("click", "cells-fill", (e) => {
      const f = e.features?.[0];
      if (f) setSelected(f.properties as Record<string, number | null>);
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
      map.fitBounds(b, { padding: 36, maxZoom: 6, duration: 0 });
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
    const bg = cssToRgb(
      getComputedStyle(document.documentElement).getPropertyValue("--map-bg").trim() || "#dbe7ed",
    );
    map.setPaintProperty("bg", "background-color", bg);
    map.setPaintProperty("osm", "raster-brightness-max", dark ? 0.45 : 1);
    map.setPaintProperty("osm", "raster-saturation", dark ? -0.6 : -0.3);
    map.setLayoutProperty("osm", "visibility", basemap ? "visible" : "none");
  }, [dark, basemap, ready]);

  const resetWorld = () => {
    setSelected(null);
    bboxCb.current(undefined);
    mapRef.current?.flyTo({ center: [20, 10], zoom: 1.3, duration: 400 });
  };

  const gradient = `linear-gradient(to right, ${scale.colors.join(",")})`;
  const activeDetail = selected ?? hover;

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
      <div className="absolute left-2 top-2 flex flex-wrap gap-1.5">
        <Button
          size="sm"
          variant="secondary"
          className="h-8 text-xs shadow-xs"
          aria-pressed={basemap}
          onClick={() => setBasemap((b) => !b)}
        >
          <Layers className="size-3.5" /> Peta dasar {basemap ? "aktif" : "mati"}
        </Button>
        <Button
          size="sm"
          variant="secondary"
          className="h-8 text-xs shadow-xs"
          onClick={resetWorld}
        >
          <Globe className="size-3.5" /> Kembali ke dunia
        </Button>
      </div>
      {tileFailed && basemap && (
        <div className="pointer-events-none absolute left-2 top-12 rounded-md border border-warning/50 bg-card/95 px-2.5 py-1 text-xs text-warning shadow-xs">
          Peta dasar gagal dimuat; menampilkan lapisan data saja.
        </div>
      )}
      <div className="pointer-events-none absolute bottom-6 left-2 w-56 rounded-md border bg-card/95 p-2.5 text-xs shadow-xs backdrop-blur">
        <p className="mb-1 font-medium text-foreground">{legendLabel}</p>
        <div className="h-2.5 rounded-sm border border-border/50" style={{ background: gradient }} />
        <div className="mt-1 flex justify-between tabular-nums text-muted-foreground">
          <span>{scale.min.toLocaleString("id-ID", { maximumFractionDigits: 1 })}</span>
          {mode === "diverging" && <span>0</span>}
          <span>{scale.max.toLocaleString("id-ID", { maximumFractionDigits: 1 })}+</span>
        </div>
      </div>
      {activeDetail && (
        <div className="absolute right-2 bottom-6 max-w-[15rem] rounded-md border bg-card/95 p-2.5 text-xs shadow-xs backdrop-blur">
          <div className="flex items-start justify-between gap-2">
            <div className="space-y-0.5 tabular-nums">{renderHover(activeDetail)}</div>
            {selected && (
              <button
                type="button"
                aria-label="Tutup detail sel"
                onClick={() => setSelected(null)}
                className="rounded p-0.5 text-muted-foreground hover:text-foreground"
              >
                <X className="size-3.5" />
              </button>
            )}
          </div>
          {!selected && (
            <p className="mt-1 text-[11px] text-muted-foreground">Klik sel untuk menyematkan detail.</p>
          )}
        </div>
      )}
      {empty && (
        <div className="pointer-events-none absolute inset-x-4 top-14 mx-auto max-w-sm rounded-md border bg-card/95 p-3 text-center text-sm shadow-xs">
          {empty}
        </div>
      )}
      {loading && (
        <div
          className="absolute inset-x-0 top-0 h-0.5 animate-pulse bg-primary"
          role="progressbar"
          aria-label="Memuat peta"
        />
      )}
    </div>
  );
}
