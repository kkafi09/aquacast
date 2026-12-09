import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { EmptyState, ErrorState, QueryBoundary, BlockSkeleton } from "@/components/common/states";
import { FilterSelect } from "@/components/common/filter-select";
import { MonthDatePicker } from "@/components/common/date-picker";
import { ProvisionalBadge } from "@/components/common/provisional";
import { PredictionChart } from "@/components/charts/prediction-chart";
import { HeatMap, type MapCell } from "@/components/map/heat-map";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMeta } from "@/hooks/use-meta";
import { fmt, monthLabel } from "@/lib/format";
import { CELL_OPTIONS, optEnum, optMonth, optStr } from "@/lib/search";

const VIEWS = ["actual", "predicted", "error", "forecast"] as const;
const GROUPS = ["all", "low", "mid", "high"] as const;
type View = (typeof VIEWS)[number];

const GROUP_LABEL: Record<(typeof GROUPS)[number], string> = {
  all: "Semua sel",
  low: "Effort rendah",
  mid: "Effort sedang",
  high: "Effort tinggi",
};

export const Route = createFileRoute("/prediksi")({
  validateSearch: (s: Record<string, unknown>) => ({
    model: optStr(s.model),
    cell_group: optEnum(s.cell_group, GROUPS),
    month: optMonth(s.month),
    view: optEnum(s.view, VIEWS),
    cells: CELL_OPTIONS.find((c) => c === Number(s.cells)),
  }),
  component: PrediksiPage,
});

const NOT_TRAINED =
  "Model belum dilatih: jalankan DAG gfw_train di Airflow setelah gfw_pipeline selesai, lalu muat ulang halaman ini.";

function PrediksiPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { data: meta, isPending: metaPending } = useMeta();
  const pred = meta?.predictions;
  const group = search.cell_group ?? "all";
  const view: View = search.view ?? "predicted";
  const [bbox, setBbox] = useState<string>();
  const set = (patch: Partial<typeof search>) =>
    navigate({ search: (p) => ({ ...p, ...patch }), replace: true });

  const series = useQuery({ ...queries.series({ cell_group: group }), enabled: !!pred });
  const month = search.month ?? pred?.last_month ?? undefined;
  const model = search.model ?? pred?.selected_model ?? undefined;
  const max_cells = search.cells ?? 5000;

  const mapQ = useQuery({
    ...queries.predMap({ month: month ?? "", model, max_cells, bbox }),
    enabled: !!pred && !!month && view !== "forecast",
  });
  const fcQ = useQuery({
    ...queries.forecast({ max_cells, bbox }),
    enabled: !!pred && view === "forecast",
  });
  const mq = view === "forecast" ? fcQ : mapQ;
  const md = mq.data;

  const cells: MapCell[] =
    md?.cells.map((c) => ({
      lat: c.lat,
      lon: c.lon,
      v: view === "actual" ? (c.actual ?? 0) : view === "error" ? (c.error ?? 0) : c.predicted,
      props: { actual: c.actual, predicted: c.predicted, error: c.error },
    })) ?? [];

  if (metaPending) {
    return (
      <Page>
        <PageHeader title="Prediksi" />
        <BlockSkeleton className="h-80" />
      </Page>
    );
  }
  if (!pred) {
    return (
      <Page>
        <PageHeader title="Prediksi" description="Prediksi jam fishing bulan berikutnya per sel 0,1°." />
        <EmptyState title="Belum ada hasil prediksi" hint={NOT_TRAINED} />
      </Page>
    );
  }

  const models = series.data?.series ?? [];
  const current = models.find((m) => m.model === model) ?? models[0];
  const modelOptions = models.map((m) => ({
    value: m.model,
    label: `${m.model}${m.is_selected ? " (terpilih)" : m.is_baseline ? " (baseline)" : ""}`,
  }));

  return (
    <Page>
      <PageHeader
        title="Prediksi"
        description={
          <>
            Prediksi jam fishing bulan berikutnya (t+1) per sel 0,1°, dibandingkan dengan nilai aktual. Yang
            diprediksi adalah apparent fishing effort, bukan hasil tangkapan. Bulan dari 2024 bersifat provisional.
          </>
        }
      />

      <Panel
        title="Aktual vs prediksi"
        description={`Agregasi bulanan seluruh sel. Model terpilih: ${pred.selected_model ?? "-"}. Area kuning menandai bulan provisional.`}
        actions={
          <div className="flex flex-wrap items-end gap-3">
            <FilterSelect label="Model" value={current?.model ?? model} options={modelOptions} onChange={(v) => set({ model: v })} className="w-full sm:w-52" />
            <FilterSelect
              label="Kelompok sel"
              value={group}
              options={GROUPS.map((g) => ({ value: g, label: GROUP_LABEL[g] }))}
              onChange={(v) => set({ cell_group: optEnum(v, GROUPS) })}
              className="w-full sm:w-44"
            />
          </div>
        }
      >
        <QueryBoundary
          query={series}
          isEmpty={(d) => d.series.length === 0 || d.series.every((s) => s.points.length === 0)}
          emptyHint={NOT_TRAINED}
          className="h-72"
        >
          {() => (current ? <PredictionChart model={current} /> : <EmptyState title="Model tidak ditemukan" hint="Pilih model lain." />)}
        </QueryBoundary>
      </Panel>

      <Panel
        title="Peta sel 0,1°"
        description={
          <span className="flex flex-wrap items-center gap-2">
            {view === "forecast" ? (
              <>
                <span>Forecast {pred.forecast_month ? monthLabel(pred.forecast_month) : "bulan berikutnya"}, model {md?.model ?? pred.selected_model}.</span>
                <ProvisionalBadge label="Forecast provisional" />
              </>
            ) : (
              <>
                <span>Bulan {month ? monthLabel(month) : "-"}, model {md?.model ?? model}.</span>
                {md?.provisional && <ProvisionalBadge />}
                <span className="text-xs">Galat = prediksi dikurangi aktual (merah: prediksi terlalu tinggi).</span>
              </>
            )}
          </span>
        }
        actions={
          <div className="flex flex-wrap items-end gap-3">
            {view !== "forecast" && (
              <MonthDatePicker
                label="Bulan"
                value={month}
                min={pred.first_month ?? undefined}
                max={pred.last_month ?? undefined}
                onChange={(m) => set({ month: m })}
              />
            )}
            <FilterSelect
              label="Maks. sel"
              value={String(max_cells)}
              options={CELL_OPTIONS.map((c) => ({ value: String(c), label: c.toLocaleString("id-ID") }))}
              onChange={(v) => set({ cells: CELL_OPTIONS.find((c) => c === Number(v)) })}
              className="w-full sm:w-28"
            />
          </div>
        }
      >
        <div className="space-y-3">
          <Tabs value={view} onValueChange={(v) => set({ view: optEnum(v, VIEWS) })}>
            <TabsList className="h-auto flex-wrap">
              <TabsTrigger value="actual">Aktual</TabsTrigger>
              <TabsTrigger value="predicted">Prediksi</TabsTrigger>
              <TabsTrigger value="error">Galat</TabsTrigger>
              <TabsTrigger value="forecast">Forecast bulan berikutnya</TabsTrigger>
            </TabsList>
          </Tabs>
          {mq.isError ? (
            <ErrorState error={mq.error} onRetry={() => mq.refetch()} className="h-[26rem]" />
          ) : mq.isPending ? (
            <BlockSkeleton className="h-[26rem]" />
          ) : (
            <>
              <p className="text-xs text-muted-foreground">
                {fmt(md?.cell_count)} sel, resolusi {md?.resolution_deg}°
                {md?.truncated && (
                  <Badge variant="outline" className="ml-2 border-warning/60">
                    Dipangkas: perbesar peta untuk melihat sel lain
                  </Badge>
                )}
              </p>
              <HeatMap
                className="h-[26rem] sm:h-[32rem]"
                cells={cells}
                resolution={md?.resolution_deg ?? 0.1}
                mode={view === "error" ? "diverging" : "sequential"}
                legendLabel={view === "error" ? "Galat (jam)" : view === "actual" ? "Jam aktual" : "Jam prediksi"}
                onBboxChange={setBbox}
                loading={mq.isFetching}
                empty={
                  md && md.cells.length === 0
                    ? "Tidak ada sel untuk bulan atau area ini. Prediksi per sel hanya tersedia untuk bulan tertentu (test, 2024, dan bulan ke depan)."
                    : undefined
                }
                renderHover={(p) => (
                  <>
                    <p className="font-semibold">{p.lat}°, {p.lon}°</p>
                    <p>Aktual: {fmt(p.actual)}</p>
                    <p>Prediksi: {fmt(p.predicted)}</p>
                    <p>Galat: {fmt(p.error)}</p>
                  </>
                )}
              />
            </>
          )}
        </div>
      </Panel>
    </Page>
  );
}
