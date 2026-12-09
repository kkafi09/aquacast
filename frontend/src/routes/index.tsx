import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Anchor,
  CheckCircle2,
  Clock,
  Flag,
  Percent,
  TriangleAlert,
  Waves,
  Wrench,
} from "lucide-react";
import { queries } from "@/api/queries";
import { Page } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { KpiCard } from "@/components/common/kpi-card";
import { QueryBoundary } from "@/components/common/states";
import { MonthlyTrendChart, HBarChart } from "@/components/charts/trend-charts";
import { NAV } from "@/components/layout/nav";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useMeta } from "@/hooks/use-meta";
import { dateTimeLabel, fmt, fmtCompact, fmtPct } from "@/lib/format";
import { yearRange } from "@/lib/search";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/")({
  validateSearch: (s: Record<string, unknown>) => yearRange(s),
  component: DashboardPage,
});

function PipelineBanner() {
  const q = useQuery(queries.pipeline());
  if (q.isPending) return <Skeleton className="h-12 w-full" />;
  if (q.isError)
    return (
      <div role="alert" className="flex items-center gap-2 rounded-lg border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm">
        <TriangleAlert className="size-4 text-destructive" />
        Status pipeline tidak dapat dimuat.
        <Button variant="link" size="sm" onClick={() => q.refetch()}>
          Coba lagi
        </Button>
      </div>
    );
  const run = q.data.run;
  if (!run)
    return (
      <div className="flex items-center gap-2 rounded-lg border border-warning/50 bg-warning/10 px-3 py-2 text-sm">
        <Wrench className="size-4 text-warning" />
        Pipeline belum dijalankan: belum ada run yang tercatat.
      </div>
    );
  const failed = run.years_failed.length > 0;
  return (
    <div
      className={cn(
        "flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border px-3 py-2 text-sm",
        failed ? "border-warning/50 bg-warning/10" : "border-success/40 bg-success/10",
      )}
    >
      {failed ? <TriangleAlert className="size-4 text-warning" /> : <CheckCircle2 className="size-4 text-success" />}
      <span className="font-semibold">{failed ? "Run terakhir ada tahun gagal" : "Pipeline sehat"}</span>
      <span className="text-muted-foreground">
        <Clock className="mr-1 inline size-3.5" />
        {dateTimeLabel(run.finished_at)}
      </span>
      <span className="text-muted-foreground">
        {run.years_ok.length} tahun berhasil
        {failed && `, gagal: ${run.years_failed.join(", ")}`}
      </span>
      {q.data.data_version && (
        <span className="text-muted-foreground">versi data #{q.data.data_version.id}</span>
      )}
      <Link to="/pipeline" className="ml-auto text-primary underline-offset-2 hover:underline">
        Detail
      </Link>
    </div>
  );
}

function DashboardPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { data: meta } = useMeta();
  const range = { year_from: search.year_from, year_to: search.year_to };
  const overview = useQuery(queries.overview(range));
  const monthly = useQuery(queries.monthly(range));
  const gears = useQuery(queries.gears({ ...range, level: "geartype", limit: 8 }));

  const y = meta?.years;
  const years = y ? Array.from({ length: y.max - y.min + 1 }, (_, i) => y.min + i) : [];
  const set = (year_from?: number, year_to?: number) =>
    navigate({ search: { year_from, year_to }, replace: true });
  const pills: { label: string; from?: number; to?: number }[] = [
    { label: "Semua", from: undefined, to: undefined },
    ...(y && y.max - y.min >= 4 ? [{ label: "5 tahun terakhir", from: y.max - 4, to: y.max }] : []),
    ...years.map((yr) => ({ label: String(yr), from: yr, to: yr })),
  ];
  const o = overview.data;
  const rangeLabel =
    search.year_from || search.year_to
      ? `${search.year_from ?? y?.min ?? ""} sampai ${search.year_to ?? y?.max ?? ""}`
      : y
        ? `${y.min} sampai ${y.max}`
        : "";

  return (
    <Page>
      <section className="overflow-hidden rounded-2xl bg-gradient-to-br from-primary to-primary/60 p-5 text-primary-foreground sm:p-7">
        <div className="flex items-center gap-2 text-sm opacity-90">
          <Waves className="size-4" /> Aquatic Activity Forecasting
        </div>
        <h1 className="mt-1 text-3xl font-extrabold tracking-tight sm:text-4xl">AquaCast</h1>
        <p className="mt-2 max-w-2xl text-sm opacity-90">
          Pantau apparent fishing effort global dari sinyal AIS, lihat tren dan pola musiman, serta prediksi
          effort bulan berikutnya per sel 0,1°.
        </p>
        <div className="mt-4 flex gap-2 overflow-x-auto pb-1" role="group" aria-label="Rentang tahun">
          {pills.map((p) => {
            const active = search.year_from === p.from && search.year_to === p.to;
            return (
              <button
                key={p.label}
                type="button"
                aria-pressed={active}
                onClick={() => set(p.from, p.to)}
                className={cn(
                  "shrink-0 rounded-full border border-white/30 px-3 py-1 text-xs font-semibold transition-colors",
                  active ? "bg-white text-slate-900" : "hover:bg-white/15",
                )}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </section>

      <PipelineBanner />

      <section aria-label="Indikator utama" className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        <KpiCard icon={Activity} label="Jam fishing" loading={overview.isPending} value={o ? fmtCompact(o.total_fishing_hours) : "-"} hint={o ? `${fmt(o.total_fishing_hours)} jam` : undefined} />
        <KpiCard icon={Clock} label="Jam aktivitas" loading={overview.isPending} value={o ? fmtCompact(o.total_hours) : "-"} hint="semua jam terdeteksi" />
        <KpiCard icon={Percent} label="Rasio fishing" loading={overview.isPending} value={o ? fmtPct(o.fishing_ratio) : "-"} hint="jam fishing / jam aktivitas" />
        <KpiCard icon={Flag} label="Negara bendera aktif" loading={overview.isPending} value={o ? fmt(o.active_flag_count) : "-"} hint="termasuk UNKNOWN" />
        <KpiCard icon={Flag} label="Flag teratas" loading={overview.isPending} value={o?.top_flag?.name ?? "-"} hint={o?.top_flag ? `${fmtCompact(o.top_flag.fishing_hours)} jam fishing` : undefined} />
        <KpiCard icon={Anchor} label="Geartype teratas" loading={overview.isPending} value={o?.top_geartype?.name ?? "-"} hint={o?.top_geartype ? `${fmtCompact(o.top_geartype.fishing_hours)} jam fishing` : undefined} />
      </section>
      {overview.isError && (
        <p role="alert" className="text-sm text-destructive">
          KPI gagal dimuat.{" "}
          <button className="underline" onClick={() => overview.refetch()}>
            Coba lagi
          </button>
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        <Panel
          className="lg:col-span-8"
          title="Tren bulanan jam fishing"
          description={rangeLabel && `Periode ${rangeLabel}. Apparent fishing effort, bukan hasil tangkapan.`}
        >
          <QueryBoundary
            query={monthly}
            isEmpty={(d) => d.points.length === 0}
            emptyHint="Pipeline belum dijalankan atau tidak ada data pada rentang ini."
          >
            {(d) => <MonthlyTrendChart points={d.points} />}
          </QueryBoundary>
        </Panel>
        <Panel className="lg:col-span-4" title="Distribusi geartype" description="Jam fishing per tipe alat (8 teratas).">
          <QueryBoundary
            query={gears}
            isEmpty={(d) => d.items.length === 0}
            emptyHint="Belum ada data geartype."
          >
            {(d) => (
              <HBarChart
                label="Jam fishing"
                rows={d.items.map((g) => ({ name: g.name, value: g.fishing_hours }))}
              />
            )}
          </QueryBoundary>
        </Panel>
      </div>

      <section aria-label="Modul" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {NAV.filter((n) => n.to !== "/").map((n) => (
          <Link
            key={n.to}
            to={n.to}
            className="group flex items-center gap-3 rounded-xl border bg-card p-4 transition-colors hover:border-primary/60"
          >
            <span className="grid size-10 place-items-center rounded-lg bg-accent text-accent-foreground">
              <n.icon className="size-5" />
            </span>
            <span className="min-w-0">
              <span className="block font-semibold group-hover:text-primary">{n.label}</span>
              <span className="block truncate text-xs text-muted-foreground">{n.desc}</span>
            </span>
          </Link>
        ))}
      </section>
    </Page>
  );
}
