import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { queries } from "@/api/queries";

const ACTIVE_STATES = new Set(["queued", "running", "retrying"]);

export function usePipelineStatusMonitor() {
  const qc = useQueryClient();
  const prevGold = useRef<number | null>(null);
  const prevMl = useRef<number | null>(null);
  const [refreshError, setRefreshError] = useState(false);
  const [newYearNotice, setNewYearNotice] = useState<number | null>(null);
  const [visible, setVisible] = useState(() =>
    typeof document === "undefined" ? true : document.visibilityState === "visible",
  );

  useEffect(() => {
    const onVis = () => setVisible(document.visibilityState === "visible");
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  const q = useQuery({
    ...queries.pipelineStatus(),
    refetchInterval: (query) => {
      if (!visible) return false;
      const d = query.state.data;
      const busy =
        d && (ACTIVE_STATES.has(d.state) || ACTIVE_STATES.has(d.ml_state));
      return busy ? 3_000 : 15_000;
    },
    refetchIntervalInBackground: false,
  });

  useEffect(() => {
    const d = q.data;
    if (!d) return;
    const goldChanged =
      prevGold.current !== null &&
      d.gold_version != null &&
      d.gold_version !== prevGold.current;
    const mlChanged =
      prevMl.current !== null &&
      d.ml_version != null &&
      d.ml_version !== prevMl.current;

    if (goldChanged || mlChanged) {
      const latestYear =
        d.active_years && d.active_years.length > 0
          ? Math.max(...d.active_years)
          : null;
      if (goldChanged && latestYear) setNewYearNotice(latestYear);
      const keys = goldChanged
        ? ["meta", "overview", "monthly", "yearly", "seasonality", "anomalies", "flagRanking", "gears", "mapGrid", "pipeline"]
        : ["meta", "models", "series", "predMap", "forecast", "importance", "pipeline"];
      Promise.all(
        keys.map(async (k) => {
          await qc.cancelQueries({ queryKey: [k] });
          await qc.invalidateQueries({ queryKey: [k] });
        }),
      )
        .then(() => setRefreshError(false))
        .catch(() => setRefreshError(true));
    }

    if (d.gold_version != null) prevGold.current = d.gold_version;
    if (d.ml_version != null) prevMl.current = d.ml_version;
  }, [q.data, qc]);

  const busy = Boolean(
    q.data && (ACTIVE_STATES.has(q.data.state) || ACTIVE_STATES.has(q.data.ml_state)),
  );

  return {
    status: q.data,
    isError: q.isError,
    lastUpdatedAt: q.dataUpdatedAt,
    busy,
    refreshError,
    newYearNotice,
    dismissNewYear: () => setNewYearNotice(null),
    refetch: q.refetch,
  };
}
