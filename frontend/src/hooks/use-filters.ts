import { useMemo } from "react";
import { useMeta } from "./use-meta";
import type { Option } from "@/components/common/filter-select";

export function useYearOptions() {
  const { data } = useMeta();
  return useMemo<Option[]>(() => {
    const y = data?.years;
    if (!y) return [];
    const out: Option[] = [];
    for (let i = y.max; i >= y.min; i--) out.push({ value: String(i), label: String(i) });
    return out;
  }, [data]);
}

export function useFlagOptions() {
  const { data } = useMeta();
  return useMemo<Option[]>(
    () =>
      (data?.flags ?? []).map((f) => ({
        value: f.flag,
        label: f.flag.startsWith("UNKNOWN") ? `${f.flag} (tidak diketahui)` : f.flag,
      })),
    [data],
  );
}

export function useGeartypeOptions() {
  const { data } = useMeta();
  return useMemo<Option[]>(
    () => (data?.geartypes ?? []).map((g) => ({ value: g.geartype, label: g.geartype })),
    [data],
  );
}
