const nf = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });
const cf = new Intl.NumberFormat("id-ID", {
  notation: "compact",
  maximumFractionDigits: 1,
});
const pf = new Intl.NumberFormat("id-ID", {
  style: "percent",
  maximumFractionDigits: 1,
});

export const fmt = (v: number | null | undefined) =>
  v == null ? "-" : nf.format(v);
export const fmtCompact = (v: number | null | undefined) =>
  v == null ? "-" : cf.format(v);
export const fmtPct = (v: number | null | undefined) =>
  v == null ? "-" : pf.format(v);
export const fmt3 = (v: number | null | undefined) =>
  v == null ? "-" : v.toLocaleString("id-ID", { maximumFractionDigits: 3 });

export const MONTHS = [
  "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
  "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
];

export function monthLabel(iso: string) {
  const [y, m] = iso.split("-");
  return `${MONTHS[Number(m) - 1]} ${y}`;
}

export function dateTimeLabel(iso: string) {
  return new Date(iso).toLocaleString("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}
