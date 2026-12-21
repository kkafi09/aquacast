import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Loader2,
  LogIn,
  LogOut,
  RefreshCw,
  Upload,
} from "lucide-react";
import {
  ImportApiError,
  importerApi,
  type CatalogItem,
  type ImportJob,
} from "@/api/importer";
import { Panel } from "@/components/common/panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
import { dateTimeLabel, fmtBytes } from "@/lib/format";

const AIRFLOW_URL = "http://localhost:8080";
const ACTIVE = new Set(["queued", "running", "retrying"]);

const STAGE_LABEL: Record<string, string> = {
  antrean: "Antrean",
  pemeriksaan: "Pemeriksaan",
  pengolahan: "Pengolahan",
  profil: "Profil",
  agregasi: "Agregasi",
  verifikasi: "Verifikasi",
  publikasi: "Publikasi",
  prediksi: "Prediksi",
};

function StateBadge({ state }: { state: string }) {
  if (state === "succeeded") {
    return (
      <Badge variant="outline" className="border-success/60 text-success">
        <CheckCircle2 className="mr-1 size-3" /> Selesai
      </Badge>
    );
  }
  if (state === "failed") {
    return (
      <Badge variant="outline" className="border-destructive/60 text-destructive">
        <AlertCircle className="mr-1 size-3" /> Gagal
      </Badge>
    );
  }
  if (ACTIVE.has(state)) {
    return (
      <Badge variant="outline" className="border-primary/60 text-primary">
        <Loader2 className="mr-1 size-3 animate-spin" /> {state}
      </Badge>
    );
  }
  return <Badge variant="outline">{state}</Badge>;
}

export function ImportManager() {
  const qc = useQueryClient();
  const [loginOpen, setLoginOpen] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginErr, setLoginErr] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const [uploadPct, setUploadPct] = useState<{ loaded: number; total: number } | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const meQ = useQuery({
    queryKey: ["importer.me"],
    queryFn: importerApi.me,
    retry: false,
    staleTime: 30_000,
  });

  const authed = Boolean(meQ.data?.authenticated && meQ.data?.csrf_token);
  const csrf = meQ.data?.csrf_token ?? "";

  const catalogQ = useQuery({
    queryKey: ["importer.catalog"],
    queryFn: importerApi.catalog,
    enabled: authed,
  });
  const jobsQ = useQuery({
    queryKey: ["importer.jobs"],
    queryFn: importerApi.jobs,
    enabled: authed,
    refetchInterval: (q) => {
      const busy = q.state.data?.items.some((j) => ACTIVE.has(j.state));
      return busy ? 3_000 : 15_000;
    },
  });
  const activeJobId = selectedJobId ?? jobsQ.data?.items[0]?.job_id ?? null;
  const detailQ = useQuery({
    queryKey: ["importer.job", activeJobId],
    queryFn: () => importerApi.job(activeJobId!),
    enabled: authed && Boolean(activeJobId),
    refetchInterval: (q) => {
      const j = q.state.data;
      return j && ACTIVE.has(j.state) ? 3_000 : 15_000;
    },
  });

  const refreshAll = () => {
    qc.invalidateQueries({ queryKey: ["importer.catalog"] });
    qc.invalidateQueries({ queryKey: ["importer.jobs"] });
    qc.invalidateQueries({ queryKey: ["importer.job"] });
    qc.invalidateQueries({ queryKey: ["pipelineStatus"] });
  };

  const loginMut = useMutation({
    mutationFn: () => importerApi.login(username, password),
    onSuccess: () => {
      setLoginErr(null);
      setPassword("");
      setLoginOpen(false);
      qc.invalidateQueries({ queryKey: ["importer.me"] });
    },
    onError: (e) => {
      setLoginErr(e instanceof ImportApiError ? e.message : "Gagal masuk sebagai operator.");
    },
  });

  const logoutMut = useMutation({
    mutationFn: importerApi.logout,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["importer.me"] });
      qc.removeQueries({ queryKey: ["importer.catalog"] });
      qc.removeQueries({ queryKey: ["importer.jobs"] });
    },
  });

  const catalogMut = useMutation({
    mutationFn: (item: CatalogItem) => importerApi.createFromCatalog(item.archive_id, csrf),
    onSuccess: (res) => {
      setActionErr(null);
      if ("status" in res && res.status === "already_available") {
        setActionMsg(res.message);
      } else {
        const job = res as ImportJob;
        setActionMsg(`Data ${job.year} masuk antrean (${job.job_id}).`);
        setSelectedJobId(job.job_id);
        setAddOpen(false);
      }
      refreshAll();
    },
    onError: (e) => {
      setActionMsg(null);
      setActionErr(e instanceof ImportApiError ? e.message : "Gagal memulai impor arsip.");
    },
  });

  const retryMut = useMutation({
    mutationFn: (jobId: string) => importerApi.retry(jobId, csrf),
    onSuccess: () => {
      setActionErr(null);
      setActionMsg("Job dijadwalkan ulang.");
      refreshAll();
    },
    onError: (e) => {
      setActionErr(e instanceof ImportApiError ? e.message : "Gagal mengulang job.");
    },
  });

  const retryMlMut = useMutation({
    mutationFn: (jobId: string) => importerApi.retryMl(jobId, csrf),
    onSuccess: () => {
      setActionErr(null);
      setActionMsg("Pelatihan ulang ML dijadwalkan.");
      refreshAll();
    },
    onError: (e) => {
      setActionErr(e instanceof ImportApiError ? e.message : "Gagal mengulang ML.");
    },
  });

  const handleLogin = (e: FormEvent) => {
    e.preventDefault();
    loginMut.mutate();
  };

  const handleFileUpload = async () => {
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    setActionErr(null);
    setActionMsg(null);
    setUploadPct({ loaded: 0, total: file.size });
    try {
      const res = await importerApi.uploadZip(file, undefined, csrf, (loaded, total) => {
        setUploadPct({ loaded, total });
      });
      if ("status" in res && res.status === "already_available") {
        setActionMsg(res.message);
      } else {
        const job = res as ImportJob;
        setActionMsg(`Unggahan ${job.year} diterima (${job.job_id}).`);
        setSelectedJobId(job.job_id);
        setAddOpen(false);
      }
      if (fileRef.current) fileRef.current.value = "";
      refreshAll();
    } catch (err) {
      setActionErr(err instanceof ImportApiError ? err.message : "Gagal mengunggah ZIP.");
    } finally {
      setUploadPct(null);
    }
  };

  if (meQ.isError || (meQ.data && !meQ.data.enabled)) {
    return (
      <Panel
        title="Kelola data (Operator)"
        description="Impor otomatis hanya tersedia pada lingkungan lokal dengan layanan importer dan autentikasi operator aktif."
      >
        <p className="text-sm text-muted-foreground">
          {meQ.isError
            ? "Layanan impor lokal tidak terhubung saat ini. Dashboard pembaca tetap berfungsi normal."
            : "Autentikasi operator belum dikonfigurasi di server lokal (impor dinonaktifkan)."}
        </p>
      </Panel>
    );
  }

  return (
    <Panel
      title="Kelola data (Operator)"
      description={
        authed
          ? `Masuk sebagai ${meQ.data?.operator_name}. Unggah ZIP GFW v3 tahunan atau pilih dari katalog lokal.`
          : "Tindakan impor, riwayat job, dan tautan Airflow dibatasi khusus operator terautentikasi."
      }
      actions={
        <div className="flex flex-wrap items-center gap-2">
          {!authed ? (
            <Dialog open={loginOpen} onOpenChange={setLoginOpen}>
              <DialogTrigger asChild>
                <Button variant="outline" size="sm">
                  <LogIn className="size-3.5" /> Masuk operator
                </Button>
              </DialogTrigger>
              <DialogContent>
                <DialogHeader>
                  <DialogTitle>Masuk operator lokal</DialogTitle>
                  <DialogDescription>
                    Gunakan akun operator yang dikonfigurasi pada berkas .env lokal.
                  </DialogDescription>
                </DialogHeader>
                <form onSubmit={handleLogin} className="space-y-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="op-user">Nama pengguna</Label>
                    <Input
                      id="op-user"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      autoComplete="username"
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="op-pass">Kata sandi</Label>
                    <Input
                      id="op-pass"
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      autoComplete="current-password"
                      required
                    />
                  </div>
                  {loginErr && (
                    <p role="alert" className="text-xs text-destructive">
                      {loginErr}
                    </p>
                  )}
                  <DialogFooter>
                    <Button type="submit" disabled={loginMut.isPending}>
                      {loginMut.isPending && <Loader2 className="size-3.5 animate-spin" />}
                      Masuk
                    </Button>
                  </DialogFooter>
                </form>
              </DialogContent>
            </Dialog>
          ) : (
            <>
              <Dialog open={addOpen} onOpenChange={setAddOpen}>
                <DialogTrigger asChild>
                  <Button size="sm">
                    <Upload className="size-3.5" /> Tambah tahun
                  </Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-xl">
                  <DialogHeader>
                    <DialogTitle>Tambah tahun data GFW v3</DialogTitle>
                    <DialogDescription>
                      Unggah arsip ZIP resmi atau pilih arsip lokal yang sudah tersedia. Setelah
                      diterima, proses Airflow berjalan otomatis di latar belakang.
                    </DialogDescription>
                  </DialogHeader>
                  <div className="space-y-4">
                    <div className="space-y-2 rounded-lg border p-3">
                      <Label htmlFor="zip-file">Unggah berkas ZIP (maks 250 MiB)</Label>
                      <div className="flex flex-wrap items-center gap-2">
                        <Input
                          id="zip-file"
                          ref={fileRef}
                          type="file"
                          accept=".zip"
                          className="max-w-xs"
                        />
                        <Button
                          size="sm"
                          type="button"
                          onClick={handleFileUpload}
                          disabled={uploadPct !== null}
                        >
                          Unggah
                        </Button>
                      </div>
                      {uploadPct && (
                        <div className="space-y-1">
                          <Progress
                            value={
                              uploadPct.total > 0 ? (uploadPct.loaded / uploadPct.total) * 100 : 0
                            }
                            aria-label="Progres unggahan"
                          />
                          <p className="text-xs text-muted-foreground tabular-nums">
                            Mengunggah {fmtBytes(uploadPct.loaded)} dari {fmtBytes(uploadPct.total)}
                          </p>
                        </div>
                      )}
                    </div>

                    <div className="space-y-2">
                      <p className="text-xs font-medium text-muted-foreground">
                        Katalog arsip lokal (2012–2024)
                      </p>
                      <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
                        {catalogQ.data?.items.map((item) => (
                          <div
                            key={item.archive_id}
                            className="flex items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs"
                          >
                            <div>
                              <span className="font-semibold">{item.year}</span>
                              {item.provisional && (
                                <Badge variant="outline" className="ml-1.5 text-[10px]">
                                  provisional
                                </Badge>
                              )}
                              <p className="text-muted-foreground tabular-nums">
                                {item.filename} · {fmtBytes(item.size_bytes)}
                              </p>
                            </div>
                            {item.status === "available" ? (
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={catalogMut.isPending}
                                onClick={() => catalogMut.mutate(item)}
                              >
                                Proses
                              </Button>
                            ) : (
                              <Badge variant="outline" className="capitalize">
                                {item.status === "active"
                                  ? "Sudah aktif"
                                  : item.status === "processing"
                                    ? "Diproses"
                                    : "Tidak ada lokal"}
                              </Badge>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </DialogContent>
              </Dialog>

              <AlertDialog>
                <AlertDialogTrigger asChild>
                  <Button variant="outline" size="sm">
                    <ExternalLink className="size-3.5" /> Airflow
                  </Button>
                </AlertDialogTrigger>
                <AlertDialogContent>
                  <AlertDialogHeader>
                    <AlertDialogTitle>Buka UI Airflow?</AlertDialogTitle>
                    <AlertDialogDescription>
                      UI Airflow berjalan di {AIRFLOW_URL} pada mesin lokal (khusus operator saat
                      stack Airflow aktif).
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

              <Button
                variant="ghost"
                size="sm"
                onClick={() => logoutMut.mutate()}
                disabled={logoutMut.isPending}
              >
                <LogOut className="size-3.5" /> Keluar
              </Button>
            </>
          )}
        </div>
      }
    >
      {actionMsg && (
        <p role="status" className="mb-3 rounded-lg border border-success/40 bg-success/10 px-3 py-2 text-xs">
          {actionMsg}
        </p>
      )}
      {actionErr && (
        <p role="alert" className="mb-3 rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
          {actionErr}
        </p>
      )}

      {!authed ? (
        <p className="text-sm text-muted-foreground">
          Masuk sebagai operator untuk menambahkan arsip tahun baru, melihat riwayat langkah impor,
          atau mengulang pekerjaan gagal.
        </p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="space-y-2 lg:col-span-5">
            <p className="text-xs font-medium text-muted-foreground">Riwayat job impor</p>
            {jobsQ.data?.items.length ? (
              <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
                {jobsQ.data.items.map((j) => (
                  <button
                    key={j.job_id}
                    type="button"
                    onClick={() => setSelectedJobId(j.job_id)}
                    className={`flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-xs transition-colors ${
                      activeJobId === j.job_id
                        ? "border-primary bg-accent/50"
                        : "bg-background hover:bg-muted/60"
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="font-semibold">
                        Tahun {j.year} · {STAGE_LABEL[j.stage] ?? j.stage}
                      </p>
                      <p className="truncate text-muted-foreground">
                        {j.job_id} · {dateTimeLabel(j.created_at)}
                      </p>
                    </div>
                    <StateBadge state={j.state} />
                  </button>
                ))}
              </div>
            ) : (
              <p className="rounded-lg border border-dashed p-4 text-xs text-muted-foreground">
                Belum ada job impor.
              </p>
            )}
          </div>

          <div className="space-y-3 lg:col-span-7">
            {detailQ.data ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-background p-3 text-xs">
                  <div>
                    <p className="font-semibold">
                      Job {detailQ.data.job_id} · Tahun {detailQ.data.year}
                    </p>
                    <p className="text-muted-foreground">
                      Percobaan {detailQ.data.attempt} · Gold keluar:{" "}
                      {detailQ.data.output_gold_version ? `#${detailQ.data.output_gold_version}` : "-"} ·
                      ML:{" "}
                      {detailQ.data.output_ml_version ? `#${detailQ.data.output_ml_version}` : "-"}
                    </p>
                  </div>
                  <div className="flex gap-1.5">
                    {detailQ.data.state === "failed" && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => retryMut.mutate(detailQ.data.job_id)}
                        disabled={retryMut.isPending}
                      >
                        <RefreshCw className="size-3.5" /> Coba lagi
                      </Button>
                    )}
                    {detailQ.data.state === "succeeded" && !detailQ.data.output_ml_version && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => retryMlMut.mutate(detailQ.data.job_id)}
                        disabled={retryMlMut.isPending}
                      >
                        <RefreshCw className="size-3.5" /> Ulangi ML
                      </Button>
                    )}
                  </div>
                </div>
                {detailQ.data.error_message && (
                  <p role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                    {detailQ.data.error_message}
                  </p>
                )}
                <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
                  {(detailQ.data.events ?? []).map((ev) => (
                    <div
                      key={ev.id}
                      className="flex items-start justify-between gap-2 rounded-md border px-3 py-1.5 text-xs"
                    >
                      <div>
                        <p className="font-medium">
                          {STAGE_LABEL[ev.stage] ?? ev.stage} · {ev.state}
                          {ev.completed_steps != null && ev.total_steps != null && (
                            <span className="ml-1.5 font-normal text-muted-foreground tabular-nums">
                              ({ev.completed_steps}/{ev.total_steps})
                            </span>
                          )}
                        </p>
                        {ev.message && <p className="text-muted-foreground">{ev.message}</p>}
                      </div>
                      <span className="shrink-0 text-[11px] text-muted-foreground tabular-nums">
                        {dateTimeLabel(ev.created_at)}
                      </span>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <p className="rounded-lg border border-dashed p-4 text-xs text-muted-foreground">
                Pilih satu job impor untuk melihat riwayat langkah dan bukti progres.
              </p>
            )}
          </div>
        </div>
      )}
    </Panel>
  );
}
