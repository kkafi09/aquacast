import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { MetricStrip } from "@/components/common/metric-strip";
import { EmptyState, ErrorState, QueryBoundary, BlockSkeleton } from "@/components/common/states";
import { FilterSelect } from "@/components/common/filter-select";
import { MonthDatePicker } from "@/components/common/date-picker";
import { ProvisionalBadge } from "@/components/common/provisional";
import { PredictionChart } from "@/components/charts/prediction-chart";
import { HeatMap, type MapCell } from "@/components/map/heat-map";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMeta } from "@/hooks/use-meta";
import { fmt, fmtSignedPct, monthLabel } from "@/lib/format";
import { CELL_OPTIONS, optEnum, optMonth, optStr } from "@/lib/search";

const VIEWS = ["actual", "predicted", "error", "forecast"] as const;
const GROUPS = ["all", "low", "mid", "high"] as const;
type View = (typeof VIEWS)[number];

const GROUP_LABEL: Record<(typeof GROUPS)[number], string> = {
  all: "Semua sel aktif",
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
  "Model belum dilatih: jalankan DAG gfw_train di Airflow setelah gfw_pipeline selesai.";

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
  const seriesModelName = search.model ?? pred?.selected_model ?? undefined;
  const max_cells = search.cells ?? 5000;

  // peta hanya memublikasikan sel untuk model terpilih
  const mapQ = useQuery({
    ...queries.predMap({ month: month ?? "", model: pred?.selected_model ?? undefined, max_cells, bbox }),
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
  const current = models.find((m) => m.model === seriesModelName) ?? models[0];
  const modelOptions = models.map((m) => ({
    value: m.model,
    label: `${m.model}${m.is_selected ? " (terpilih)" : m.is_baseline ? " (baseline)" : ""}`,
  }));

  // hitung bias total hanya dari pasangan bulan test yang sama
  const testPts = (current?.points ?? []).filter((p) => p.split === "test");
  const sumActual = testPts.reduce((s, p) => s + p.actual, 0);
  const sumPred = testPts.reduce((s, p) => s + p.predicted, 0);
  const bias = sumActual > 0 ? sumPred / sumActual - 1 : null;
  const mapDiffersFromSeries = Boolean(current && pred.selected_model && current.model !== pred.selected_model);

  return (
    <Page>
      <PageHeader
        title="Prediksi"
        description="Evaluasi historis aktual versus prediksi bulan berikutnya (t+1) dan ramalan satu bulan ke depan. Yang diprediksi adalah estimasi jam penangkapan AIS pada populasi sel aktif latih."
      />

      <MetricStrip
        columnsClass="grid-cols-2 lg:grid-cols-4"
        items={[
          {
            label: "Model terpilih (peta)",
            value: pred.selected_model ?? "-",
            hint: `Run ${pred.run_id}`,
          },
          {
            label: `Selisih total uji (${current?.model ?? "-"})`,
            value: fmtSignedPct(bias),
            hint:
              testPts.length > 0
                ? `${monthLabel(testPts[0].month)} – ${monthLabel(testPts[testPts.length - 1].month)}`
                : "Pasangan uji belum tersedia",
          },
          {
            label: "Populasi seri evaluasi",
            value: pred.n_active_cells != null ? fmt(pred.n_active_cells) : "-",
            hint: "sel aktif masa latih (0,1°)",
          },
          {
            label: "Subset sel peta publikasi",
            value: pred.published_cell_count != null ? fmt(pred.published_cell_count) : "-",
            hint:
              pred.max_publish_cells != null
                ? `batas ${fmt(pred.max_publish_cells)} sel prioritas`
                : "sel prioritas teratas",
          },
        ]}
      />

      <Panel
        title="Evaluasi historis: aktual vs prediksi"
        description={`Menampilkan agregasi bulanan (${GROUP_LABEL[group]}). Bias dihitung dari Σprediksi / Σaktual − 1 pada periode uji yang sama.`}
        actions={
          <div className="flex flex-wrap items-end gap-3">
            <FilterSelect
              label="Model seri"
              value={current?.model ?? seriesModelName}
              options={modelOptions}
              onChange={(v) => set({ model: v })}
              className="w-full sm:w-52"
            />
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
          {() =>
            current ? (
              <PredictionChart model={current} />
            ) : (
              <EmptyState title="Model tidak ditemukan" hint="Pilih model lain." />
            )
          }
        </QueryBoundary>
      </Panel>

      <Panel
        title={
          <span className="flex flex-wrap items-center gap-2">
            {view === "forecast" ? "Ramalan bulan berikutnya (t+1)" : "Peta evaluasi sel 0,1°"}
            <Badge variant="outline" className="text-[11px] font-normal">
              Model {pred.selected_model}
            </Badge>
            {mapDiffersFromSeries && (
              <Badge variant="outline" className="border-warning/60 text-[11px] text-warning">
                Berbeda dari model seri ({current?.model})
              </Badge>
            )}
          </span>
        }
        description={
          <span className="flex flex-wrap items-center gap-2">
            {view === "forecast" ? (
              <>
                <span>
                  Ramalan {pred.forecast_month ? monthLabel(pred.forecast_month) : "t+1"} belum
                  memiliki nilai aktual; galat disembunyikan.
                </span>
                <ProvisionalBadge label="Ramalan provisional" />
              </>
            ) : (
              <>
                <span>
                  Bulan {month ? monthLabel(month) : "-"}
                  {pred.published_cell_count != null &&
                    ` · subset ${fmt(pred.published_cell_count)} sel prioritas`}
                  .
                </span>
                {md?.provisional && <ProvisionalBadge />}
                <span>Galat = prediksi − aktual (merah: prediksi terlalu tinggi).</span>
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
              label="Batas sel peta"
              value={String(max_cells)}
              options={CELL_OPTIONS.map((c) => ({ value: String(c), label: c.toLocaleString("id-ID") }))}
              onChange={(v) => set({ cells: CELL_OPTIONS.find((c) => c === Number(v)) })}
              className="w-full sm:w-32"
            />
          </div>
        }
      >
        <div className="space-y-3">
          <Tabs value={view} onValueChange={(v) => set({ view: optEnum(v, VIEWS) })}>
            <TabsList className="h-auto flex-wrap">
              <TabsTrigger value="actual">Aktual</TabsTrigger>
              <TabsTrigger value="predicted">Prediksi</TabsTrigger>
              <TabsTrigger value="error">Galat (historis)</TabsTrigger>
              <TabsTrigger value="forecast">Ramalan t+1</TabsTrigger>
            </TabsList>
          </Tabs>
          {mq.isError ? (
            <ErrorState error={mq.error} onRetry={() => mq.refetch()} className="h-[26rem]" />
          ) : mq.isPending ? (
            <BlockSkeleton className="h-[26rem]" />
          ) : (
            <>
              <p className="text-xs text-muted-foreground tabular-nums">
                {fmt(md?.cell_count)} sel ditampilkan · resolusi {md?.resolution_deg}°
                {md?.truncated && (
                  <Badge variant="outline" className="ml-2 border-warning/60 text-warning">
                    Dipangkas: perbesar peta untuk melihat sel lain
                  </Badge>
                )}
              </p>
              <HeatMap
                className="h-[26rem] sm:h-[32rem]"
                cells={cells}
                resolution={md?.resolution_deg ?? 0.1}
                mode={view === "error" ? "diverging" : "sequential"}
                legendLabel={
                  view === "error"
                    ? "Galat (jam)"
                    : view === "actual"
                      ? "Jam aktual"
                      : "Jam prediksi"
                }
                onBboxChange={setBbox}
                loading={mq.isFetching}
                empty={
                  md && md.cells.length === 0
                    ? "Tidak ada sel untuk bulan atau area ini. Prediksi per sel hanya dipublikasikan untuk split uji, 2024, dan ramalan t+1."
                    : undefined
                }
                renderHover={(p) => (
                  <>
                    <p className="font-semibold">
                      Sel {p.lat}°, {p.lon}°
                    </p>
                    {p.actual != null && <p>Aktual: {fmt(p.actual)}</p>}
                    <p>Prediksi: {fmt(p.predicted)}</p>
                    {p.error != null && <p>Galat: {fmt(p.error)}</p>}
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
