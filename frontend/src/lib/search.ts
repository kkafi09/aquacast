import type { Meta } from "@/api/queries";

export const ALL = "__all";
export const CELL_OPTIONS = [2000, 5000, 10000, 20000] as const;

export function optInt(v: unknown, min = 1900, max = 2100): number | undefined {
  const n = typeof v === "string" ? Number(v) : v;
  if (typeof n !== "number" || !Number.isInteger(n)) return undefined;
  return n >= min && n <= max ? n : undefined;
}

export function optStr(v: unknown, max = 64): string | undefined {
  return typeof v === "string" && v.length > 0 && v.length <= max ? v : undefined;
}

export function optEnum<T extends string>(
  v: unknown,
  allowed: readonly T[],
): T | undefined {
  return allowed.includes(v as T) ? (v as T) : undefined;
}

export function optMonth(v: unknown): string | undefined {
  return typeof v === "string" && /^\d{4}-\d{2}-01$/.test(v) ? v : undefined;
}

export type YearRangeSearch = { year_from?: number; year_to?: number };

export function yearRange(s: Record<string, unknown>): YearRangeSearch {
  let year_from = optInt(s.year_from);
  let year_to = optInt(s.year_to);
  if (year_from && year_to && year_from > year_to) {
    [year_from, year_to] = [year_to, year_from];
  }
  return { year_from, year_to };
}

export function availableRange(meta: Meta | undefined) {
  return meta?.years ?? null;
}
