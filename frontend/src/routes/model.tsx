import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Info } from "lucide-react";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { QueryBoundary } from "@/components/common/states";
import { FilterSelect } from "@/components/common/filter-select";
import { HBarChart } from "@/components/charts/trend-charts";
import { CITATION, LIMITATIONS } from "@/components/layout/footer";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { dateTimeLabel, fmt, fmt3 } from "@/lib/format";
import { optEnum } from "@/lib/search";
import { cn } from "@/lib/utils";

const SPLITS = ["test", "val"] as const;
const SCOPES = ["overall", "year", "cell_group"] as const;
const METHODS = ["gain", "permutation", "coef"] as const;

const SCOPE_LABEL = { overall: "Keseluruhan", year: "Per tahun", cell_group: "Per kelompok sel" };
const GROUP_LABEL: Record<string, string> = { low: "Effort rendah", mid: "Effort sedang", high: "Effort tinggi" };

export const Route = createFileRoute("/model")({
  validateSearch: (s: Record<string, unknown>) => ({
    split: optEnum(s.split, SPLITS),
    scope: optEnum(s.scope, SCOPES),
    method: optEnum(s.method, METHODS),
  }),
  component: ModelPage,
});

function ModelPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const split = search.split ?? "test";
  const scope = search.scope ?? "overall";
  const method = search.method;
  const models = useQuery(queries.models());
  const imp = useQuery(queries.importance({ method, limit: 15 }));
  const set = (patch: Partial<typeof search>) =>
    navigate({ search: (p) => ({ ...p, ...patch }), replace: true });

  return (
    <Page>
      <PageHeader
        title="Model"
        description="Perbandingan model prediksi jam fishing bulan berikutnya terhadap tiga baseline (naif, musiman naif, rata-rata bergerak 3 bulan). Model ML hanya bermakna bila mengalahkan baseline."
      />

      <div role="note" className="flex gap-2 rounded-lg border bg-muted/50 p-3 text-sm">
        <Info className="mt-0.5 size-4 shrink-0 text-primary" />
        <div className="space-y-1">
          <p className="font-semibold">Batasan yang berlaku untuk semua hasil di halaman ini</p>
          <ul className="list-disc space-y-0.5 pl-4 text-muted-foreground">
            {LIMITATIONS.map((l) => (
              <li key={l}>{l}</li>
            ))}
            <li>
              Lisensi data CC BY-NC 4.0. Sitasi: {CITATION}
            </li>
            <li>R² dapat tampak tinggi karena sel besar mendominasi; lihat rincian per kelompok sel dan bandingkan dengan baseline.</li>
          </ul>
        </div>
      </div>

      <Panel
        title="Metrik model"
        description="MAE dan RMSE dalam jam fishing (skala asli); kolom log memakai log1p. Cetak tebal menandai MAE terkecil pada tiap kelompok."
        actions={
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1">
              <span className="text-xs font-medium text-muted-foreground">Split</span>
              <Tabs value={split} onValueChange={(v) => set({ split: optEnum(v, SPLITS) })}>
                <TabsList>
                  <TabsTrigger value="test">Test</TabsTrigger>
                  <TabsTrigger value="val">Validasi</TabsTrigger>
                </TabsList>
              </Tabs>
            </div>
            <FilterSelect
              label="Rincian"
              value={scope}
              options={SCOPES.map((s) => ({ value: s, label: SCOPE_LABEL[s] }))}
              onChange={(v) => set({ scope: optEnum(v, SCOPES) })}
              className="w-full sm:w-48"
            />
          </div>
        }
      >
        <QueryBoundary
          query={models}
          isEmpty={(d) => d.models.length === 0}
          emptyTitle="Belum ada model"
          emptyHint="Model belum dilatih: jalankan DAG gfw_train di Airflow setelah gfw_pipeline selesai."
          className="h-64"
        >
          {(d) => {
            const rows = d.models.flatMap((m) =>
              m.metrics
                .filter((x) => x.split === split && x.scope === scope)
                .map((x) => ({ m, x })),
            );
            if (rows.length === 0)
              return <p className="text-sm text-muted-foreground">Tidak ada metrik untuk split dan rincian ini.</p>;
            const best = new Map<string, number>();
            for (const { x } of rows) {
              if (x.mae == null) continue;
              const cur = best.get(x.scope_value);
              if (cur === undefined || x.mae < cur) best.set(x.scope_value, x.mae);
            }
            rows.sort(
              (a, b) =>
                a.x.scope_value.localeCompare(b.x.scope_value) || (a.x.mae ?? Infinity) - (b.x.mae ?? Infinity),
            );
            return (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Model</TableHead>
                      {scope !== "overall" && <TableHead>{scope === "year" ? "Tahun" : "Kelompok sel"}</TableHead>}
                      <TableHead className="text-right">n</TableHead>
                      <TableHead className="text-right">MAE</TableHead>
                      <TableHead className="text-right">RMSE</TableHead>
                      <TableHead className="text-right">R²</TableHead>
                      <TableHead className="text-right">MAE log</TableHead>
                      <TableHead className="text-right">RMSE log</TableHead>
                      <TableHead className="text-right">R² log</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map(({ m, x }) => {
                      const isBest = x.mae != null && best.get(x.scope_value) === x.mae;
                      return (
                        <TableRow key={`${m.model}-${x.scope_value}`} className={cn(isBest && "bg-accent/40")}>
                          <TableCell className="font-medium">
                            {m.model}
                            {m.is_baseline && <Badge variant="outline" className="ml-2">baseline</Badge>}
                            {m.is_selected && <Badge className="ml-2">terpilih</Badge>}
                          </TableCell>
                          {scope !== "overall" && <TableCell>{GROUP_LABEL[x.scope_value] ?? x.scope_value}</TableCell>}
                          <TableCell className="text-right tabular-nums">{fmt(x.n)}</TableCell>
                          <TableCell className={cn("text-right tabular-nums", isBest && "font-bold")}>{fmt(x.mae)}</TableCell>
                          <TableCell className="text-right tabular-nums">{fmt(x.rmse)}</TableCell>
                          <TableCell className="text-right tabular-nums">{fmt3(x.r2)}</TableCell>
                          <TableCell className="text-right tabular-nums">{fmt3(x.mae_log)}</TableCell>
                          <TableCell className="text-right tabular-nums">{fmt3(x.rmse_log)}</TableCell>
                          <TableCell className="text-right tabular-nums">{fmt3(x.r2_log)}</TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>
            );
          }}
        </QueryBoundary>
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Importansi fitur"
          description={imp.data?.model ? `Model ${imp.data.model}, 15 fitur teratas.` : undefined}
          actions={
            <FilterSelect
              label="Metode"
              allLabel="Otomatis"
              value={method}
              options={[
                { value: "gain", label: "Gain (pohon)" },
                { value: "permutation", label: "Permutation" },
                { value: "coef", label: "Koefisien (linear)" },
              ]}
              onChange={(v) => set({ method: optEnum(v, METHODS) })}
              className="w-full sm:w-44"
            />
          }
        >
          <QueryBoundary
            query={imp}
            isEmpty={(d) => d.items.length === 0}
            emptyHint="Belum ada importansi fitur untuk metode ini, atau model belum dilatih."
            className="h-64"
          >
            {(d) => (
              <HBarChart
                label="Importansi"
                format={(v) => fmt3(v)}
                rows={d.items.map((i) => ({ name: i.feature, value: i.importance }))}
              />
            )}
          </QueryBoundary>
        </Panel>

        <Panel title="Konfigurasi split dan run">
          <QueryBoundary query={models} isEmpty={(d) => !d.run} emptyHint="Belum ada run pelatihan." className="h-64">
            {(d) => {
              const run = d.run!;
              return (
                <div className="space-y-3 text-sm">
                  <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                    <dt className="text-muted-foreground">Run</dt>
                    <dd className="break-all font-medium">{run.run_id}</dd>
                    <dt className="text-muted-foreground">Dibuat</dt>
                    <dd>{dateTimeLabel(run.created_at)}</dd>
                    <dt className="text-muted-foreground">Model terpilih</dt>
                    <dd>{run.selected_model ?? "-"}</dd>
                    <dt className="text-muted-foreground">Versi sumber</dt>
                    <dd>{run.source_version ?? "-"}</dd>
                  </dl>
                  <div>
                    <p className="mb-1 font-medium">Pembagian data (kronologis)</p>
                    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                      {Object.entries(run.split).map(([k, v]) => (
                        <div key={k} className="contents">
                          <dt className="text-muted-foreground">{k === "extra" ? "extra (provisional)" : k}</dt>
                          <dd>{String(v)}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                  <div>
                    <p className="mb-1 font-medium">Hyperparameter</p>
                    <pre className="max-h-48 overflow-auto rounded-md bg-muted p-3 text-xs">
                      {JSON.stringify(run.config, null, 2)}
                    </pre>
                  </div>
                </div>
              );
            }}
          </QueryBoundary>
        </Panel>
      </div>
    </Page>
  );
}
