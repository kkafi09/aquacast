import type { ReactNode } from "react";
import { AlertTriangle, DatabaseZap } from "lucide-react";
import type { UseQueryResult } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/api/client";
import { cn } from "@/lib/utils";

export function EmptyState({
  title = "Belum ada data",
  hint = "Pipeline belum dijalankan atau tidak ada data untuk filter ini.",
  className,
}: {
  title?: string;
  hint?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed px-4 py-10 text-center",
        className,
      )}
    >
      <DatabaseZap className="size-8 text-muted-foreground" />
      <p className="font-semibold">{title}</p>
      <p className="max-w-md text-sm text-muted-foreground">{hint}</p>
    </div>
  );
}

export function ErrorState({
  error,
  onRetry,
  className,
}: {
  error: unknown;
  onRetry?: () => void;
  className?: string;
}) {
  const message =
    error instanceof ApiError ? error.message : "Terjadi kesalahan tidak terduga.";
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-center justify-center gap-2 rounded-lg border border-destructive/40 bg-destructive/5 px-4 py-10 text-center",
        className,
      )}
    >
      <AlertTriangle className="size-8 text-destructive" />
      <p className="font-semibold">Data gagal dimuat</p>
      <p className="max-w-md text-sm text-muted-foreground">{message}</p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          Coba lagi
        </Button>
      )}
    </div>
  );
}

export function BlockSkeleton({ className }: { className?: string }) {
  return <Skeleton className={cn("h-64 w-full", className)} />;
}

export function QueryBoundary<T>({
  query,
  isEmpty,
  emptyTitle,
  emptyHint,
  skeleton,
  className,
  children,
}: {
  query: UseQueryResult<T>;
  isEmpty?: (data: T) => boolean;
  emptyTitle?: string;
  emptyHint?: ReactNode;
  skeleton?: ReactNode;
  className?: string;
  children: (data: T) => ReactNode;
}) {
  if (query.isPending) return <>{skeleton ?? <BlockSkeleton className={className} />}</>;
  if (query.isError)
    return <ErrorState error={query.error} onRetry={() => query.refetch()} className={className} />;
  if (isEmpty?.(query.data))
    return <EmptyState title={emptyTitle} hint={emptyHint} className={className} />;
  return <>{children(query.data)}</>;
}
