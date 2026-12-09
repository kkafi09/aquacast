import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink, XCircle } from "lucide-react";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { QueryBoundary } from "@/components/common/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { dateTimeLabel, fmt, fmtPct } from "@/lib/format";

const AIRFLOW_URL = "http://localhost:8080";

export const Route = createFileRoute("/pipeline")({ component: PipelinePage });

function AirflowLink() {
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="outline">
          <ExternalLink /> Buka UI Airflow
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Buka UI Airflow?</AlertDialogTitle>
          <AlertDialogDescription>
            UI Airflow berjalan di {AIRFLOW_URL} pada mesin lokal dan akan dibuka di tab baru. Halaman hanya bisa
            dibuka bila stack Airflow sedang berjalan.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Batal</AlertDialogCancel>
          <AlertDialogAction asChild>
            <a href={AIRFLOW_URL} target="_blank" rel="noreferrer">
              Buka
            </a>
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

function PipelinePage() {
  const q = useQuery(queries.pipeline());
  return (
    <Page>
      <PageHeader
        title="Pipeline"
        description="Laporan kualitas data per tahun, ringkasan run terakhir, dan versi data yang sedang dilayani API."
        actions={<AirflowLink />}
      />
      <QueryBoundary
        query={q}
        isEmpty={(d) => !d.run && !d.data_version && d.quality.length === 0}
        emptyTitle="Pipeline belum dijalankan"
        emptyHint="Belum ada run, versi data, atau laporan kualitas. Jalankan DAG gfw_pipeline di Airflow, lalu muat ulang halaman ini."
        className="h-64"
      >
        {(d) => (
          <>
            <div className="grid gap-4 md:grid-cols-2">
              <Panel title="Versi data">
                {d.data_version ? (
                  <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                    <dt className="text-muted-foreground">Versi</dt>
                    <dd className="font-medium">#{d.data_version.id}</dd>
                    <dt className="text-muted-foreground">Jenis</dt>
                    <dd>{d.data_version.kind}</dd>
                    <dt className="text-muted-foreground">Run</dt>
                    <dd className="break-all">{d.data_version.run_id}</dd>
                    <dt className="text-muted-foreground">Dibuat</dt>
                    <dd>{dateTimeLabel(d.data_version.created_at)}</dd>
                  </dl>
                ) : (
                  <p className="text-sm text-muted-foreground">Belum ada versi data tercatat.</p>
                )}
              </Panel>
              <Panel title="Ringkasan run terakhir">
                {d.run ? (
                  <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                    <dt className="text-muted-foreground">Run</dt>
                    <dd className="break-all font-medium">{d.run.run_id}</dd>
                    <dt className="text-muted-foreground">Selesai</dt>
                    <dd>{dateTimeLabel(d.run.finished_at)}</dd>
                    <dt className="text-muted-foreground">Sumber</dt>
                    <dd>{d.run.source_version ?? "-"}</dd>
                    <dt className="text-muted-foreground">Tahun berhasil</dt>
                    <dd>{d.run.years_ok.join(", ") || "-"}</dd>
                    <dt className="text-muted-foreground">Tahun gagal</dt>
                    <dd>{d.run.years_failed.length ? <span className="font-medium text-destructive">{d.run.years_failed.join(", ")}</span> : "tidak ada"}</dd>
                    {Object.entries(d.run.reconciliation).map(([k, v]) => (
                      <div key={k} className="contents">
                        <dt className="text-muted-foreground">Rekonsiliasi: {k}</dt>
                        <dd className="tabular-nums">{typeof v === "number" ? fmt(v) : String(v)}</dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <p className="text-sm text-muted-foreground">Belum ada run tercatat.</p>
                )}
              </Panel>
            </div>
            <Panel title="Kualitas data per tahun" description="Baris mentah, baris lolos validasi (silver), dan baris ditolak, beserta hasil pengecekan.">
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
                        <TableHead>Pengecekan</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {d.quality.map((y) => {
                        const ok = y.status === "ok";
                        const rate = y.rows_raw && y.rows_rejected != null ? y.rows_rejected / y.rows_raw : null;
                        return (
                          <TableRow key={y.year}>
                            <TableCell className="font-medium">
                              {y.year} {y.year >= 2024 && <Badge variant="outline" className="ml-1">provisional</Badge>}
                            </TableCell>
                            <TableCell>
                              <span className="inline-flex items-center gap-1">
                                {ok ? <CheckCircle2 className="size-4 text-success" /> : <XCircle className="size-4 text-destructive" />}
                                {y.status}
                              </span>
                            </TableCell>
                            <TableCell className="text-right tabular-nums">{fmt(y.rows_raw)}</TableCell>
                            <TableCell className="text-right tabular-nums">{fmt(y.rows_silver)}</TableCell>
                            <TableCell className="text-right tabular-nums">{fmt(y.rows_rejected)}</TableCell>
                            <TableCell>
                              <div className="flex min-w-28 items-center gap-2">
                                <Progress value={(rate ?? 0) * 100} className="h-1.5 w-16" aria-label={`Rasio ditolak ${y.year}`} />
                                <span className="text-xs tabular-nums">{fmtPct(rate)}</span>
                              </div>
                            </TableCell>
                            <TableCell>
                              <div className="flex flex-wrap gap-1">
                                {Object.entries(y.checks).map(([k, v]) => (
                                  <Badge key={k} variant={Number(v) > 0 ? "secondary" : "outline"} className="font-normal">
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
          </>
        )}
      </QueryBoundary>
    </Page>
  );
}
