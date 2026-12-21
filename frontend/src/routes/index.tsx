import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Anchor,
  ArrowRight,
  Clock,
  Flag,
  Percent,
} from "lucide-react";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { MetricStrip, type MetricItem } from "@/components/common/metric-strip";
import { QueryBoundary } from "@/components/common/states";
import { MonthlyTrendChart, HBarChart } from "@/components/charts/trend-charts";
import { Button } from "@/components/ui/button";
import { useMeta } from "@/hooks/use-meta";
import {
  dateTimeLabel,
  fmt,
  fmtCompact,
  fmtPct,
  fmtPp,
  fmtSignedPct,
  monthLabel,
} from "@/lib/format";
import { yearRange } from "@/lib/search";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/")({
  validateSearch: (s: Record<string, unknown>) => yearRange(s),
  component: DashboardPage,
});

function DashboardPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { data: meta } = useMeta();
  const y = meta?.years;
  const isSingleYear =
    search.year_from != null &&
    search.year_to != null &&
    search.year_from === search.year_to;
  const canComparePrev = Boolean(isSingleYear && y && search.year_from! > y.min);
  const prevYear = canComparePrev ? search.year_from! - 1 : undefined;

  const range = { year_from: search.year_from, year_to: search.year_to };
  const overview = useQuery(queries.overview(range));
  const prevOverview = useQuery({
    ...queries.overview({ year_from: prevYear, year_to: prevYear }),
    enabled: canComparePrev,
  });
  const monthly = useQuery(queries.monthly(range));
  const gears = useQuery(queries.gears({ ...range, level: "geartype", limit: 8 }));
  const anomalies = useQuery(
    queries.anomalies({ ...range, only_anomalies: true, limit: 5 }),
  );

  const set = (year_from?: number, year_to?: number) =>
    navigate({ search: { year_from, year_to }, replace: true });

  const rawOptions: { label: string; from?: number; to?: number }[] = [];
  if (y) {
    rawOptions.push({ label: `Tahun terbaru (${y.max})`, from: y.max, to: y.max });
    if (y.max - 1 >= y.min) {
      rawOptions.push({
        label: `Tahun sebelumnya (${y.max - 1})`,
        from: y.max - 1,
        to: y.max - 1,
      });
    }
    rawOptions.push({ label: "Semua", from: undefined, to: undefined });
  }
  const seen = new Set<string>();
  const options = rawOptions.filter((o) => {
    const k = `${o.from ?? ""}-${o.to ?? ""}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });

  const o = overview.data;
  const po = canComparePrev ? prevOverview.data : undefined;
  const deltaPct = (cur?: number, prev?: number) =>
    cur != null && prev != null && prev > 0 ? (cur - prev) / prev : null;

  const peakPoint = monthly.data?.points?.reduce(
    (best, p) => (!best || p.fishing_hours > best.fishing_hours ? p : best),
    undefined as { date: string; fishing_hours: number } | undefined,
  );

  const periodLabel =
    search.year_from || search.year_to
      ? search.year_from === search.year_to
        ? String(search.year_from)
        : `${search.year_from ?? y?.min ?? ""}–${search.year_to ?? y?.max ?? ""}`
      : y
        ? `${y.min}–${y.max}`
        : "";

  const kpis: MetricItem[] = [
    {
      label: "Estimasi jam penangkapan",
      icon: Activity,
      value: o ? fmtCompact(o.total_fishing_hours) : "-",
      delta: po ? fmtSignedPct(deltaPct(o?.total_fishing_hours, po.total_fishing_hours)) : undefined,
      deltaNote: po ? `vs ${prevYear}` : undefined,
      hint: o ? `${fmt(o.total_fishing_hours)} jam` : undefined,
    },
    {
      label: "Jam aktivitas AIS",
      icon: Clock,
      value: o ? fmtCompact(o.total_hours) : "-",
      delta: po ? fmtSignedPct(deltaPct(o?.total_hours, po.total_hours)) : undefined,
      deltaNote: po ? `vs ${prevYear}` : undefined,
      hint: "semua jam terdeteksi",
    },
    {
      label: "Rasio penangkapan",
      icon: Percent,
      value: o ? fmtPct(o.fishing_ratio) : "-",
      delta:
        po && o?.fishing_ratio != null && po.fishing_ratio != null
          ? fmtPp(o.fishing_ratio - po.fishing_ratio)
          : undefined,
      deltaNote: po ? `vs ${prevYear}` : undefined,
      hint: "jam fishing / jam aktivitas",
    },
    {
      label: "Bendera teridentifikasi",
      icon: Flag,
      value: o ? fmt(o.active_flag_count) : "-",
      delta:
        po && o
          ? `${o.active_flag_count - po.active_flag_count >= 0 ? "+" : ""}${o.active_flag_count - po.active_flag_count}`
          : undefined,
      deltaNote: po ? `vs ${prevYear}` : undefined,
      hint: "termasuk kelompok UNKNOWN",
    },
    {
      label: "Bendera dominan",
      icon: Flag,
      value: o?.top_flag?.name ?? "-",
      hint: o?.top_flag ? `${fmtCompact(o.top_flag.fishing_hours)} jam` : undefined,
    },
    {
      label: "Alat tangkap dominan",
      icon: Anchor,
      value: o?.top_geartype?.name ?? "-",
      hint: o?.top_geartype ? `${fmtCompact(o.top_geartype.fishing_hours)} jam` : undefined,
    },
  ];

  const anomalyCount = anomalies.data?.items.length ?? 0;

  return (
    <Page>
      <PageHeader
        title="Ringkasan"
        description={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs">
            <span>Periode aktif: {periodLabel || "-"}</span>
            {meta?.last_observed_month && (
              <span>Observasi terakhir: {monthLabel(meta.last_observed_month)}</span>
            )}
            {meta?.gold_published_at && (
              <span>Publikasi: {dateTimeLabel(meta.gold_published_at)}</span>
            )}
          </span>
        }
        actions={
          <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Pilih periode">
            {options.map((opt) => {
              const active = search.year_from === opt.from && search.year_to === opt.to;
              return (
                <button
                  key={opt.label}
                  type="button"
                  aria-pressed={active}
                  onClick={() => set(opt.from, opt.to)}
                  className={cn(
                    "rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    active
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-card text-foreground hover:bg-muted",
                  )}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        }
      />

      <div className="flex flex-col gap-2 rounded-xl border bg-card px-4 py-2.5 text-sm sm:flex-row sm:items-center sm:justify-between">
        <p className="min-w-0 text-foreground">
          {peakPoint ? (
            <>
              Puncak periode <strong>{periodLabel}</strong> terjadi pada{" "}
              <strong>{monthLabel(peakPoint.date)}</strong> dengan{" "}
              <strong className="tabular-nums">{fmt(peakPoint.fishing_hours)} jam</strong> estimasi
              penangkapan AIS.{" "}
              <span className="text-muted-foreground">
                Kenaikan jam dapat dipengaruhi pertumbuhan cakupan AIS.
              </span>
            </>
          ) : (
            <span className="text-muted-foreground">
              Menampilkan ringkasan estimasi jam penangkapan dari sinyal AIS global.
            </span>
          )}
        </p>
        <Button variant="link" size="sm" asChild className="h-auto shrink-0 p-0 text-primary">
          <Link
            to="/tren"
            search={{
              year_from: search.year_from,
              year_to: search.year_to,
              flag: undefined,
              geartype: undefined,
            }}
          >
            Lihat bukti di Tren <ArrowRight className="ml-1 size-3.5" />
          </Link>
        </Button>
      </div>

      <MetricStrip items={kpis} loading={overview.isPending} />
      {overview.isError && (
        <p role="alert" className="text-xs text-destructive">
          Indikator utama gagal dimuat.{" "}
          <button type="button" className="underline" onClick={() => overview.refetch()}>
            Coba lagi
          </button>
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        <Panel
          className="lg:col-span-8"
          title="Tren bulanan estimasi jam penangkapan"
          description={`Periode ${periodLabel || "-"} · Estimasi dari sinyal AIS, bukan hasil tangkapan.`}
        >
          <QueryBoundary
            query={monthly}
            isEmpty={(d) => d.points.length === 0}
            emptyHint="Pipeline belum dijalankan atau tidak ada data pada rentang ini."
            className="h-64"
          >
            {(d) => <MonthlyTrendChart points={d.points} height={240} />}
          </QueryBoundary>
        </Panel>
        <Panel
          className="lg:col-span-4"
          title="Distribusi alat tangkap"
          description="8 alat tangkap teratas pada periode terpilih."
        >
          <QueryBoundary
            query={gears}
            isEmpty={(d) => d.items.length === 0}
            emptyHint="Belum ada data alat tangkap."
            className="h-64"
          >
            {(d) => (
              <HBarChart
                label="Jam fishing"
                height={240}
                rows={d.items.map((g) => ({ name: g.name, value: g.fishing_hours }))}
              />
            )}
          </QueryBoundary>
        </Panel>
      </div>

      <Panel
        title="Hal yang perlu ditinjau"
        description="Tautan cepat ke bukti tren, sebaran spasial, prediksi, dan kualitas data."
      >
        <div className="grid gap-3 md:grid-cols-3">
          <Link
            to="/tren"
            search={{
              year_from: search.year_from,
              year_to: search.year_to,
              flag: undefined,
              geartype: undefined,
            }}
            className="flex flex-col gap-1 rounded-lg border bg-background p-3 text-sm transition-colors hover:border-primary/60"
          >
            <span className="font-semibold text-foreground">
              {anomalyCount > 0 ? `${anomalyCount} anomali terdeteksi` : "Tidak ada anomali ekstrem"}
            </span>
            <span className="text-xs text-muted-foreground">
              Periksa deviasi bulanan (|z| &gt; 2) dan pola musiman pada periode {periodLabel || "-"}.
            </span>
          </Link>
          <Link
            to="/peta"
            search={{ year: search.year_to ?? y?.max, geartype: undefined, cells: undefined }}
            className="flex flex-col gap-1 rounded-lg border bg-background p-3 text-sm transition-colors hover:border-primary/60"
          >
            <span className="font-semibold text-foreground">Peta area prioritas</span>
            <span className="text-xs text-muted-foreground">
              Telusuri konsentrasi sel grid 1° dan alat tangkap dominan tahun {search.year_to ?? y?.max ?? "-"}.
            </span>
          </Link>
          <Link
            to="/model"
            search={{ split: undefined, scope: undefined, method: undefined }}
            className="flex flex-col gap-1 rounded-lg border bg-background p-3 text-sm transition-colors hover:border-primary/60"
          >
            <span className="font-semibold text-foreground">
              Model aktif: {meta?.predictions?.selected_model ?? "belum dilatih"}
            </span>
            <span className="text-xs text-muted-foreground">
              Bandingkan MAE validasi/uji terhadap baseline sebelum menafsirkan ramalan.
            </span>
          </Link>
        </div>
      </Panel>
    </Page>
  );
}
