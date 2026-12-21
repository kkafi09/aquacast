import { Link } from "@tanstack/react-router";
import { AlertCircle, CheckCircle2, Info, Loader2, RefreshCw } from "lucide-react";
import type { PipelineStatus } from "@/api/queries";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useMeta } from "@/hooks/use-meta";
import { dateTimeLabel, yearsSpanLabel } from "@/lib/format";

const ACTIVE = new Set(["queued", "running", "retrying"]);

export function CoverageBar({
  status,
  isError,
  lastUpdatedAt,
  refreshError,
  newYearNotice,
  onDismissNewYear,
  onRetry,
}: {
  status?: PipelineStatus;
  isError: boolean;
  lastUpdatedAt: number;
  refreshError: boolean;
  newYearNotice: number | null;
  onDismissNewYear: () => void;
  onRetry: () => void;
}) {
  const { data: meta } = useMeta();
  const years =
    status?.active_years && status.active_years.length > 0
      ? status.active_years
      : meta?.available_years && meta.available_years.length > 0
        ? meta.available_years
        : meta?.years
          ? Array.from({ length: meta.years.max - meta.years.min + 1 }, (_, i) => meta.years!.min + i)
          : [];
  const span = yearsSpanLabel(years);
  const goldVer = status?.gold_version ?? meta?.gold_version;
  const pubAt = status?.gold_published_at ?? meta?.gold_published_at;
  const hasProvisional = years.some((y) => y >= 2024);
  const isBusy = status ? ACTIVE.has(status.state) : false;
  const mlBusy = status ? ACTIVE.has(status.ml_state) : false;
  const mlStale =
    goldVer != null &&
    status?.ml_source_gold_version != null &&
    status.ml_source_gold_version !== goldVer;

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-lg border bg-card px-3 py-1.5 text-xs text-muted-foreground"
    >
      <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
        {isBusy ? (
          <Loader2 className="size-3.5 animate-spin text-primary" />
        ) : status?.state === "failed" ? (
          <AlertCircle className="size-3.5 text-destructive" />
        ) : (
          <CheckCircle2 className="size-3.5 text-success" />
        )}
        Data tersedia {span}
      </span>

      {goldVer != null && <span>Gold #{goldVer}</span>}
      {pubAt && <span>Publikasi {dateTimeLabel(pubAt)}</span>}
      {hasProvisional && (
        <Badge variant="outline" className="h-5 border-warning/60 px-1.5 text-[11px] text-warning">
          2024 provisional
        </Badge>
      )}

      {isBusy && status && (
        <span className="inline-flex items-center gap-1 font-medium text-primary">
          <Info className="size-3.5" />
          {status.year ? `Data ${status.year} sedang diproses` : status.message || "Impor berjalan"} · Laporan masih mencakup {span}
        </span>
      )}

      {!isBusy && mlBusy && (
        <span className="inline-flex items-center gap-1 font-medium text-warning">
          <Loader2 className="size-3.5 animate-spin" />
          Memperbarui prediksi · Data aktual {span} sudah tersedia
        </span>
      )}

      {!isBusy && !mlBusy && mlStale && (
        <Badge variant="outline" className="h-5 border-warning/60 px-1.5 text-[11px] text-warning">
          Prediksi belum diperbarui (gold #{status?.ml_source_gold_version})
        </Badge>
      )}

      {refreshError && (
        <span className="inline-flex items-center gap-1 font-medium text-destructive">
          Data telah terbit, tampilan belum diperbarui
          <Button variant="link" size="sm" className="h-auto p-0 text-xs" onClick={onRetry}>
            Muat ulang
          </Button>
        </span>
      )}

      {isError && (
        <span className="inline-flex items-center gap-1 text-warning">
          <RefreshCw className="size-3" />
          Status terakhir diketahui
          {lastUpdatedAt > 0 && ` (${new Date(lastUpdatedAt).toLocaleTimeString("id-ID")})`}
        </span>
      )}

      {newYearNotice != null && (
        <span className="ml-auto inline-flex items-center gap-2 font-medium text-primary">
          Data {newYearNotice} tersedia
          <Link
            to="/"
            search={{ year_from: newYearNotice, year_to: newYearNotice }}
            onClick={onDismissNewYear}
            className="underline underline-offset-2"
          >
            Lihat {newYearNotice}
          </Link>
        </span>
      )}
    </div>
  );
}
