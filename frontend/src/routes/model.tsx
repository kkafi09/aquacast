import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Info } from "lucide-react";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { MetricStrip } from "@/components/common/metric-strip";
import { QueryBoundary } from "@/components/common/states";
import { FilterSelect } from "@/components/common/filter-select";
import { HBarChart } from "@/components/charts/trend-charts";
import { CITATION, LIMITATIONS } from "@/components/layout/footer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { dateTimeLabel, fmt, fmt3 } from "@/lib/format";
import { optEnum } from "@/lib/search";
import { cn } from "@/lib/utils";

const SPLITS = ["test", "val"] as const;
const SCOPES = ["overall", "year", "cell_group"] as const;
const METHODS = ["gain", "permutation", "coef"] as const;

const SCOPE_LABEL = { overall: "Keseluruhan", year: "Per tahun", cell_group: "Per kelompok sel" };
const GROUP_LABEL: Record<string, string> = {
  low: "Effort rendah",
  mid: "Effort sedang",
  high: "Effort tinggi",
};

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
  const [showLog, setShowLog] = useState(false);
  const [methodOpen, setMethodOpen] = useState(false);

  const models = useQuery(queries.models());
  const imp = useQuery(queries.importance({ method, limit: 15 }));
  const set = (patch: Partial<typeof search>) =>
    navigate({ search: (p) => ({ ...p, ...patch }), replace: true });

  const overallRows = (models.data?.models ?? []).flatMap((m) =>
    m.metrics
      .filter((x) => x.split === "test" && x.scope === "overall")
      .map((x) => ({ model: m.model, is_baseline: m.is_baseline, is_selected: m.is_selected, ...x })),
  );
  const valRows = (models.data?.models ?? []).flatMap((m) =>
    m.metrics
      .filter((x) => x.split === "val" && x.scope === "overall")
      .map((x) => ({ model: m.model, is_baseline: m.is_baseline, is_selected: m.is_selected, ...x })),
  );
  const selTest = overallRows.find((r) => r.is_selected);
  const selVal = valRows.find((r) => r.is_selected);
  const bestBaseTest = overallRows
    .filter((r) => r.is_baseline && r.mae != null)
    .sort((a, b) => (a.mae ?? Infinity) - (b.mae ?? Infinity))[0];
  const maeDiff =
    selTest?.mae != null && bestBaseTest?.mae != null ? selTest.mae - bestBaseTest.mae : null;
  const maeDiffPct =
    maeDiff != null && bestBaseTest?.mae ? (maeDiff / bestBaseTest.mae) * 100 : null;

  const chartRows = (split === "test" ? overallRows : valRows)
    .filter((r) => r.mae != null)
    .sort((a, b) => (a.mae ?? Infinity) - (b.mae ?? Infinity))
    .map((r) => ({
      name: `${r.model}${r.is_selected ? " *" : r.is_baseline ? " (b)" : ""}`,
      value: r.mae ?? 0,
    }));

  return (
    <Page>
      <PageHeader
        title="Model"
        description="Perbandingan algoritma terhadap tiga baseline (naif, musiman naif, rata-rata 3 bulan). Pemilihan model dilakukan pada split validasi saja."
      />

      {models.data?.run && (
        <MetricStrip
          columnsClass="grid-cols-2 lg:grid-cols-4"
          items={[
            {
              label: "Model terpilih (via validasi)",
              value: models.data.run.selected_model ?? "-",
              hint: selVal?.mae != null ? `MAE validasi: ${fmt3(selVal.mae)}` : undefined,
            },
            {
              label: "MAE uji model terpilih",
              value: selTest?.mae != null ? fmt3(selTest.mae) : "-",
              hint: "jam per sel-bulan",
            },
            {
              label: "Baseline terbaik (uji)",
              value: bestBaseTest ? bestBaseTest.model : "-",
              hint: bestBaseTest?.mae != null ? `MAE uji: ${fmt3(bestBaseTest.mae)}` : undefined,
            },
            {
              label: "Selisih MAE vs baseline",
              value: maeDiff != null ? `${maeDiff > 0 ? "+" : ""}${fmt3(maeDiff)}` : "-",
              hint:
                maeDiffPct != null
                  ? `${maeDiffPct > 0 ? "+" : ""}${maeDiffPct.toLocaleString("id-ID", { maximumFractionDigits: 1 })}% (negatif lebih baik)`
                  : undefined,
            },
          ]}
        />
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        <Panel
          className="lg:col-span-5"
          title={`Peringkat MAE ${split === "test" ? "uji" : "validasi"}`}
          description="Diurutkan dari MAE terkecil. * terpilih, (b) baseline."
        >
          <QueryBoundary
            query={models}
            isEmpty={() => chartRows.length === 0}
            emptyHint="Belum ada metrik model."
            className="h-56"
          >
            {() => <HBarChart label="MAE (jam/sel-bulan)" format={fmt3} rows={chartRows} height={230} />}
          </QueryBoundary>
        </Panel>

        <Panel
          className="lg:col-span-7"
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
            emptyHint="Belum ada importansi fitur untuk metode ini."
            className="h-56"
          >
            {(d) => (
              <HBarChart
                label="Importansi"
                format={fmt3}
                height={230}
                rows={d.items.map((i) => ({ name: i.feature, value: i.importance }))}
              />
            )}
          </QueryBoundary>
        </Panel>
      </div>

      <Panel
        title="Tabel metrik lengkap"
        description="Nilai R² negatif tetap ditampilkan apa adanya. Gunakan rincian kelompok sel agar dominasi sel besar terlihat."
        actions={
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1">
              <span className="text-xs font-medium text-muted-foreground">Split</span>
              <Tabs value={split} onValueChange={(v) => set({ split: optEnum(v, SPLITS) })}>
                <TabsList>
                  <TabsTrigger value="test">Uji (Test)</TabsTrigger>
                  <TabsTrigger value="val">Validasi</TabsTrigger>
                </TabsList>
              </Tabs>
            </div>
            <FilterSelect
              label="Rincian"
              value={scope}
              options={SCOPES.map((s) => ({ value: s, label: SCOPE_LABEL[s] }))}
              onChange={(v) => set({ scope: optEnum(v, SCOPES) })}
              className="w-full sm:w-44"
            />
            <Button
              variant={showLog ? "default" : "outline"}
              size="sm"
              onClick={() => setShowLog((s) => !s)}
            >
              {showLog ? "Sembunyikan metrik log" : "Tampilkan metrik log"}
            </Button>
          </div>
        }
      >
        <QueryBoundary
          query={models}
          isEmpty={(d) => d.models.length === 0}
          emptyTitle="Belum ada model"
          emptyHint="Model belum dilatih: jalankan DAG gfw_train setelah gfw_pipeline selesai."
          className="h-56"
        >
          {(d) => {
            const rows = d.models.flatMap((m) =>
              m.metrics
                .filter((x) => x.split === split && x.scope === scope)
                .map((x) => ({ m, x })),
            );
            if (rows.length === 0) {
              return <p className="text-sm text-muted-foreground">Tidak ada metrik untuk split dan rincian ini.</p>;
            }
            const best = new Map<string, number>();
            for (const { x } of rows) {
              if (x.mae == null) continue;
              const cur = best.get(x.scope_value);
              if (cur === undefined || x.mae < cur) best.set(x.scope_value, x.mae);
            }
            rows.sort(
              (a, b) =>
                a.x.scope_value.localeCompare(b.x.scope_value) ||
                (a.x.mae ?? Infinity) - (b.x.mae ?? Infinity),
            );
            return (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Model</TableHead>
                      {scope !== "overall" && (
                        <TableHead>{scope === "year" ? "Tahun" : "Kelompok sel"}</TableHead>
                      )}
                      <TableHead className="text-right">n</TableHead>
                      <TableHead className="text-right">MAE</TableHead>
                      <TableHead className="text-right">RMSE</TableHead>
                      <TableHead className="text-right">R²</TableHead>
                      {showLog && (
                        <>
                          <TableHead className="text-right">MAE log</TableHead>
                          <TableHead className="text-right">RMSE log</TableHead>
                          <TableHead className="text-right">R² log</TableHead>
                        </>
                      )}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map(({ m, x }) => {
                      const isBest = x.mae != null && best.get(x.scope_value) === x.mae;
                      return (
                        <TableRow
                          key={`${m.model}-${x.scope_value}`}
                          className={cn(isBest && "bg-accent/40")}
                        >
                          <TableCell className="font-medium">
                            {m.model}
                            {m.is_baseline && (
                              <Badge variant="outline" className="ml-2 text-[11px]">
                                baseline
                              </Badge>
                            )}
                            {m.is_selected && <Badge className="ml-2 text-[11px]">terpilih</Badge>}
                          </TableCell>
                          {scope !== "overall" && (
                            <TableCell>{GROUP_LABEL[x.scope_value] ?? x.scope_value}</TableCell>
                          )}
                          <TableCell className="text-right tabular-nums">{fmt(x.n)}</TableCell>
                          <TableCell className={cn("text-right tabular-nums", isBest && "font-bold")}>
                            {fmt3(x.mae)}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">{fmt3(x.rmse)}</TableCell>
                          <TableCell className="text-right tabular-nums">{fmt3(x.r2)}</TableCell>
                          {showLog && (
                            <>
                              <TableCell className="text-right tabular-nums">
                                {fmt3(x.mae_log)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt3(x.rmse_log)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt3(x.r2_log)}
                              </TableCell>
                            </>
                          )}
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

      <Collapsible open={methodOpen} onOpenChange={setMethodOpen}>
        <div className="rounded-xl border bg-card">
          <CollapsibleTrigger className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-semibold hover:bg-muted/40">
            <span className="inline-flex items-center gap-2">
              <Info className="size-4 text-primary" />
              Metode, batasan, dan konfigurasi run
            </span>
            <ChevronDown
              className={cn("size-4 transition-transform", methodOpen && "rotate-180")}
            />
          </CollapsibleTrigger>
          <CollapsibleContent className="space-y-4 border-t px-4 py-4 text-sm">
            <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
              {LIMITATIONS.map((l) => (
                <li key={l}>{l}</li>
              ))}
              <li>
                Pemilihan model dilakukan menggunakan MAE validasi (skala asli). Bila baseline lebih
                akurat pada total agregat bulanan, gunakan hasil model dengan kehati-hatian.
              </li>
              <li>Lisensi CC BY-NC 4.0 · Sitasi: {CITATION}</li>
            </ul>
            {models.data?.run && (
              <div className="grid gap-4 md:grid-cols-2">
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
                  <dt className="text-muted-foreground">Run ML</dt>
                  <dd className="break-all font-medium">{models.data.run.run_id}</dd>
                  <dt className="text-muted-foreground">Dibuat</dt>
                  <dd>{dateTimeLabel(models.data.run.created_at)}</dd>
                  <dt className="text-muted-foreground">Versi sumber</dt>
                  <dd>{models.data.run.source_version ?? "-"}</dd>
                  {Object.entries(models.data.run.split).map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-muted-foreground">{k}</dt>
                      <dd>{String(v)}</dd>
                    </div>
                  ))}
                </dl>
                <pre className="max-h-56 overflow-auto rounded-lg bg-muted p-3 text-xs">
                  {JSON.stringify(models.data.run.config, null, 2)}
                </pre>
              </div>
            )}
          </CollapsibleContent>
        </div>
      </Collapsible>
    </Page>
  );
}
