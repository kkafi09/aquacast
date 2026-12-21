import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { MetricStrip } from "@/components/common/metric-strip";
import { QueryBoundary } from "@/components/common/states";
import { ImportManager } from "@/components/pipeline/import-manager";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { dateTimeLabel, fmt, fmtDuration, fmtPct, yearsSpanLabel } from "@/lib/format";

export const Route = createFileRoute("/pipeline")({ component: PipelinePage });

type ReconCheck = {
  table?: string;
  ok?: boolean;
  silver_fishing_hours?: number;
  gold_fishing_hours?: number;
  diff_fishing_hours?: number;
  fishing_hours?: number;
  silver?: unknown;
  gold?: unknown;
};

function PipelinePage() {
  const q = useQuery(queries.pipeline());

  return (
    <Page>
      <PageHeader
        title="Pipeline & Kualitas Data"
        description="Memisahkan cakupan data publikasi aktif, hasil run pengolahan terakhir, bukti rekonsiliasi per tabel, statistik deskriptif tahunan, dan pengelolaan impor lokal."
      />

      <QueryBoundary
        query={q}
        isEmpty={(d) => !d.run && !d.data_version && d.quality.length === 0}
        emptyTitle="Pipeline belum dijalankan"
        emptyHint="Belum ada run, versi data, atau laporan kualitas. Jalankan DAG gfw_pipeline terlebih dahulu."
        className="h-64"
      >
        {(d) => {
          const recon = (d.run?.reconciliation ?? {}) as {
            ok?: boolean;
            checks?: ReconCheck[];
            years?: number[];
          };
          const checks = Array.isArray(recon.checks) ? recon.checks : [];
          const yearsCheck = checks.find((c) => c.table === "years");
          const numericChecks = checks.filter((c) => c.table !== "years" && c.table !== "months_complete" && c.table !== "requested_years");
          const yearsSilver = Array.isArray(yearsCheck?.silver) ? (yearsCheck!.silver as number[]) : recon.years ?? [];
          const yearsGold = Array.isArray(yearsCheck?.gold) ? (yearsCheck!.gold as number[]) : d.available_years;
          const gatePassed = d.run?.gate_ok ?? recon.ok;

          return (
            <>
              <MetricStrip
                columnsClass="grid-cols-2 lg:grid-cols-4"
                items={[
                  {
                    label: "Data aktif (publikasi)",
                    value: yearsSpanLabel(d.available_years),
                    hint: d.gold_version
                      ? `Gold #${d.gold_version.id} · ${dateTimeLabel(d.gold_version.created_at)}`
                      : "Belum terbit",
                  },
                  {
                    label: "Versi ML aktif",
                    value: d.ml_version ? `ML #${d.ml_version.id}` : "-",
                    hint: d.ml_version ? d.ml_version.run_id : "Belum dilatih",
                  },
                  {
                    label: "Run pengolahan terakhir",
                    value: d.run?.run_id ?? "-",
                    hint: d.run
                      ? `Memeriksa ${d.run.years_ok.length + d.run.years_failed.length} tahun · ${dateTimeLabel(d.run.finished_at)}`
                      : undefined,
                  },
                  {
                    label: "Status rekonsiliasi gate",
                    value:
                      gatePassed === true
                        ? "Lulus"
                        : gatePassed === false
                          ? "Gagal"
                          : "Belum ada bukti",
                    hint: d.run?.gate_error ?? (recon.ok ? "Total jam dan tahun cocok" : undefined),
                  },
                ]}
              />

              <div className="grid gap-4 md:grid-cols-2">
                <Panel title="Perbandingan cakupan tahun (silver vs gold)">
                  <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                    <dt className="text-muted-foreground">Tahun silver</dt>
                    <dd className="font-medium tabular-nums">
                      {yearsSilver.length ? yearsSilver.join(", ") : "-"}
                    </dd>
                    <dt className="text-muted-foreground">Tahun gold</dt>
                    <dd className="font-medium tabular-nums">
                      {yearsGold.length ? yearsGold.join(", ") : "-"}
                    </dd>
                    <dt className="text-muted-foreground">Tahun diminta (run terakhir)</dt>
                    <dd className="tabular-nums">
                      {d.run?.years_requested?.join(", ") || d.run?.years_ok.join(", ") || "-"}
                    </dd>
                    <dt className="text-muted-foreground">Dipakai ulang</dt>
                    <dd className="tabular-nums">
                      {d.run?.years_reused?.length ? d.run.years_reused.join(", ") : "tidak ada"}
                    </dd>
                    <dt className="text-muted-foreground">Tahun gagal</dt>
                    <dd className="tabular-nums">
                      {d.run?.years_failed.length ? (
                        <span className="font-medium text-destructive">
                          {d.run.years_failed.join(", ")}
                        </span>
                      ) : (
                        "tidak ada"
                      )}
                    </dd>
                  </dl>
                </Panel>

                <Panel
                  title="Rekonsiliasi total jam (silver vs gold)"
                  description="Selisih dihitung antara hasil pembersihan silver dan tabel agregat gold."
                >
                  {numericChecks.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      Bukti rekonsiliasi per tabel belum tersedia.
                    </p>
                  ) : (
                    <div className="overflow-x-auto">
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>Tabel</TableHead>
                            <TableHead className="text-right">Silver</TableHead>
                            <TableHead className="text-right">Gold</TableHead>
                            <TableHead className="text-right">Selisih</TableHead>
                            <TableHead>Status</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {numericChecks.map((c, idx) => {
                            const gVal = c.gold_fishing_hours ?? c.fishing_hours;
                            const sVal = c.silver_fishing_hours;
                            const diff =
                              c.diff_fishing_hours ??
                              (gVal != null && sVal != null ? gVal - sVal : null);
                            return (
                              <TableRow key={c.table ?? idx}>
                                <TableCell className="font-medium">{c.table}</TableCell>
                                <TableCell className="text-right tabular-nums">{fmt(sVal)}</TableCell>
                                <TableCell className="text-right tabular-nums">{fmt(gVal)}</TableCell>
                                <TableCell className="text-right tabular-nums">{fmt(diff)}</TableCell>
                                <TableCell>
                                  {c.ok ? (
                                    <span className="inline-flex items-center gap-1 text-xs text-success">
                                      <CheckCircle2 className="size-3.5" /> Cocok
                                    </span>
                                  ) : (
                                    <span className="inline-flex items-center gap-1 text-xs text-destructive">
                                      <XCircle className="size-3.5" /> Selisih
                                    </span>
                                  )}
                                </TableCell>
                              </TableRow>
                            );
                          })}
                        </TableBody>
                      </Table>
                    </div>
                  )}
                </Panel>
              </div>

              <Panel
                title="Kualitas data per tahun (run terakhir)"
                description="Jumlah baris mentah, lolos validasi silver, ditolak, dan alasan penolakan."
              >
                {d.quality.length === 0 ? (
                  <p className="text-sm text-muted-foreground">Belum ada laporan kualitas.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Tahun</TableHead>
                          <TableHead>Status</TableHead>
                          <TableHead className="text-right">Mentah</TableHead>
                          <TableHead className="text-right">Silver</TableHead>
                          <TableHead className="text-right">Ditolak</TableHead>
                          <TableHead>Rasio ditolak</TableHead>
                          <TableHead>Rincian penolakan</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {d.quality.map((y) => {
                          const ok = y.status === "ok" || y.status === "reused";
                          const rate =
                            y.rows_raw && y.rows_rejected != null
                              ? y.rows_rejected / y.rows_raw
                              : null;
                          return (
                            <TableRow key={y.year}>
                              <TableCell className="font-medium">
                                {y.year}
                                {y.year >= 2024 && (
                                  <Badge variant="outline" className="ml-1.5 text-[11px]">
                                    provisional
                                  </Badge>
                                )}
                              </TableCell>
                              <TableCell>
                                <span className="inline-flex items-center gap-1 text-xs">
                                  {ok ? (
                                    <CheckCircle2 className="size-3.5 text-success" />
                                  ) : (
                                    <XCircle className="size-3.5 text-destructive" />
                                  )}
                                  {y.status}
                                </span>
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt(y.rows_raw)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt(y.rows_silver)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt(y.rows_rejected)}
                              </TableCell>
                              <TableCell>
                                <div className="flex min-w-28 items-center gap-2">
                                  <Progress
                                    value={(rate ?? 0) * 100}
                                    className="h-1.5 w-16"
                                    aria-label={`Rasio ditolak ${y.year}`}
                                  />
                                  <span className="text-xs tabular-nums">{fmtPct(rate)}</span>
                                </div>
                              </TableCell>
                              <TableCell>
                                <div className="flex flex-wrap gap-1">
                                  {Object.entries(y.checks).map(([k, v]) => (
                                    <Badge
                                      key={k}
                                      variant={Number(v) > 0 ? "secondary" : "outline"}
                                      className="font-normal text-[11px]"
                                    >
                                      {k}: {String(v)}
                                    </Badge>
                                  ))}
                                </div>
                              </TableCell>
                            </TableRow>
                          );
                        })}
                      </TableBody>
                    </Table>
                  </div>
                )}
              </Panel>

              {d.yearly_stats && d.yearly_stats.length > 0 && (
                <Panel
                  title="Statistik deskriptif per tahun (sel 0,1°)"
                  description="Distribusi positif (mean, median, std, p95, p99) dan porsi nol panel sel-bulan aktif untuk bukti CPL-5/BK-5."
                >
                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Tahun</TableHead>
                          <TableHead className="text-right">Sel aktif</TableHead>
                          <TableHead className="text-right">Porsi nol</TableHead>
                          <TableHead className="text-right">Mean</TableHead>
                          <TableHead className="text-right">Median</TableHead>
                          <TableHead className="text-right">Std</TableHead>
                          <TableHead className="text-right">p95</TableHead>
                          <TableHead className="text-right">p99</TableHead>
                          <TableHead className="text-right">Bulan puncak</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {d.yearly_stats.map((item) => {
                          const s = item.stats as Record<string, number | null>;
                          return (
                            <TableRow key={item.year}>
                              <TableCell className="font-medium">{item.year}</TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt(s.active_cells)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmtPct(s.zero_share)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt(s.mean)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt(s.median)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">{fmt(s.std)}</TableCell>
                              <TableCell className="text-right tabular-nums">{fmt(s.p95)}</TableCell>
                              <TableCell className="text-right tabular-nums">{fmt(s.p99)}</TableCell>
                              <TableCell className="text-right tabular-nums">
                                {s.peak_month ?? "-"}
                              </TableCell>
                            </TableRow>
                          );
                        })}
                      </TableBody>
                    </Table>
                  </div>
                </Panel>
              )}

              {d.run?.timings && Object.keys(d.run.timings).length > 0 && (
                <Panel title="Profil durasi dan memori run terakhir">
                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Tahap</TableHead>
                          <TableHead className="text-right">Durasi</TableHead>
                          <TableHead className="text-right">Puncak RSS (MiB)</TableHead>
                          <TableHead>Status</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {Object.entries(d.run.timings).map(([stage, info]) => {
                          const t = info as {
                            duration_sec?: number;
                            peak_rss_mb?: number;
                            status?: string;
                          };
                          return (
                            <TableRow key={stage}>
                              <TableCell className="font-medium">{stage}</TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmtDuration(t.duration_sec)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {fmt(t.peak_rss_mb)}
                              </TableCell>
                              <TableCell>{t.status ?? "-"}</TableCell>
                            </TableRow>
                          );
                        })}
                      </TableBody>
                    </Table>
                  </div>
                </Panel>
              )}
            </>
          );
        }}
      </QueryBoundary>

      <ImportManager />
    </Page>
  );
}
