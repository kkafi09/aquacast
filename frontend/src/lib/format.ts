const nf = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });
const cf = new Intl.NumberFormat("id-ID", {
  notation: "compact",
  maximumFractionDigits: 1,
});
const pf = new Intl.NumberFormat("id-ID", {
  style: "percent",
  maximumFractionDigits: 1,
});

export const fmt = (v: number | null | undefined) => (v == null ? "-" : nf.format(v));
export const fmtCompact = (v: number | null | undefined) => (v == null ? "-" : cf.format(v));
export const fmtPct = (v: number | null | undefined) => (v == null ? "-" : pf.format(v));
export const fmt3 = (v: number | null | undefined) =>
  v == null ? "-" : v.toLocaleString("id-ID", { maximumFractionDigits: 3 });

export function fmtSignedPct(v: number | null | undefined, digits = 1) {
  if (v == null || Number.isNaN(v)) return "Tidak terdefinisi";
  const sign = v > 0 ? "+" : "";
  return `${sign}${(v * 100).toLocaleString("id-ID", { maximumFractionDigits: digits })}%`;
}

export function fmtPp(v: number | null | undefined) {
  if (v == null || Number.isNaN(v)) return "-";
  const sign = v > 0 ? "+" : "";
  return `${sign}${(v * 100).toLocaleString("id-ID", { maximumFractionDigits: 1 })} pp`;
}

export function fmtBytes(bytes: number | null | undefined) {
  if (bytes == null) return "-";
  const mib = bytes / (1024 * 1024);
  if (mib >= 1024) return `${(mib / 1024).toLocaleString("id-ID", { maximumFractionDigits: 2 })} GiB`;
  return `${mib.toLocaleString("id-ID", { maximumFractionDigits: 1 })} MiB`;
}

export function fmtDuration(sec: number | null | undefined) {
  if (sec == null) return "-";
  if (sec < 60) return `${sec.toLocaleString("id-ID", { maximumFractionDigits: 1 })} dtk`;
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return `${m} mnt ${s} dtk`;
}

export const MONTHS = [
  "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
  "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
];

export function monthLabel(iso: string) {
  const [y, m] = iso.split("-");
  const idx = Number(m) - 1;
  return `${MONTHS[idx] ?? m} ${y}`;
}

export function dateTimeLabel(iso: string | null | undefined) {
  if (!iso) return "-";
  return new Date(iso).toLocaleString("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function yearsSpanLabel(years: number[] | undefined | null) {
  if (!years || years.length === 0) return "-";
  const sorted = [...years].sort((a, b) => a - b);
  if (sorted.length === 1) return String(sorted[0]);
  const contiguous = sorted.every((y, i) => i === 0 || y === sorted[i - 1] + 1);
  return contiguous ? `${sorted[0]}–${sorted[sorted.length - 1]}` : sorted.join(", ");
}
