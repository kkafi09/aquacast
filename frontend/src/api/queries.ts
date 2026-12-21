import { queryOptions } from "@tanstack/react-query";
import { apiGet, type Params, type Res } from "./client";
import type { components } from "./schema";

export type Schemas = components["schemas"];
export type Meta = Res<"/api/meta">;
export type CellGroup = Schemas["CellGroup"];
export type PipelineStatus = Res<"/api/pipeline/status">;

export const queries = {
  meta: () =>
    queryOptions({
      queryKey: ["meta"],
      queryFn: ({ signal }) => apiGet("/api/meta", undefined, signal),
    }),
  overview: (p: Params<"/api/overview">) =>
    queryOptions({
      queryKey: ["overview", p],
      queryFn: ({ signal }) => apiGet("/api/overview", p, signal),
    }),
  monthly: (p: Params<"/api/trends/monthly">) =>
    queryOptions({
      queryKey: ["monthly", p],
      queryFn: ({ signal }) => apiGet("/api/trends/monthly", p, signal),
    }),
  yearly: (p: Params<"/api/trends/yearly">) =>
    queryOptions({
      queryKey: ["yearly", p],
      queryFn: ({ signal }) => apiGet("/api/trends/yearly", p, signal),
    }),
  seasonality: (p: Params<"/api/trends/seasonality">) =>
    queryOptions({
      queryKey: ["seasonality", p],
      queryFn: ({ signal }) => apiGet("/api/trends/seasonality", p, signal),
    }),
  anomalies: (p: Params<"/api/trends/anomalies">) =>
    queryOptions({
      queryKey: ["anomalies", p],
      queryFn: ({ signal }) => apiGet("/api/trends/anomalies", p, signal),
    }),
  flagRanking: (p: Params<"/api/flags/ranking">) =>
    queryOptions({
      queryKey: ["flagRanking", p],
      queryFn: ({ signal }) => apiGet("/api/flags/ranking", p, signal),
    }),
  gears: (p: Params<"/api/gears/distribution">) =>
    queryOptions({
      queryKey: ["gears", p],
      queryFn: ({ signal }) => apiGet("/api/gears/distribution", p, signal),
    }),
  mapGrid: (p: Params<"/api/map/grid">) =>
    queryOptions({
      queryKey: ["mapGrid", p],
      queryFn: ({ signal }) => apiGet("/api/map/grid", p, signal),
      placeholderData: (prev) => prev,
    }),
  models: (p: Params<"/api/predictions/models"> = {}) =>
    queryOptions({
      queryKey: ["models", p],
      queryFn: ({ signal }) => apiGet("/api/predictions/models", p, signal),
    }),
  series: (p: Params<"/api/predictions/series">) =>
    queryOptions({
      queryKey: ["series", p],
      queryFn: ({ signal }) => apiGet("/api/predictions/series", p, signal),
    }),
  predMap: (p: Params<"/api/predictions/map">) =>
    queryOptions({
      queryKey: ["predMap", p],
      queryFn: ({ signal }) => apiGet("/api/predictions/map", p, signal),
      placeholderData: (prev) => prev,
    }),
  forecast: (p: Params<"/api/predictions/forecast">) =>
    queryOptions({
      queryKey: ["forecast", p],
      queryFn: ({ signal }) => apiGet("/api/predictions/forecast", p, signal),
      placeholderData: (prev) => prev,
    }),
  importance: (p: Params<"/api/predictions/importance">) =>
    queryOptions({
      queryKey: ["importance", p],
      queryFn: ({ signal }) => apiGet("/api/predictions/importance", p, signal),
    }),
  pipeline: () =>
    queryOptions({
      queryKey: ["pipeline"],
      queryFn: ({ signal }) => apiGet("/api/pipeline/report", undefined, signal),
    }),
  pipelineStatus: () =>
    queryOptions({
      queryKey: ["pipelineStatus"],
      queryFn: ({ signal }) => apiGet("/api/pipeline/status", undefined, signal),
      staleTime: 0,
    }),
};
