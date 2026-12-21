import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export type MetricItem = {
  label: string;
  value: ReactNode;
  delta?: string;
  deltaNote?: string;
  hint?: ReactNode;
  icon?: LucideIcon;
};

export function MetricStrip({
  items,
  loading,
  columnsClass = "grid-cols-2 md:grid-cols-3 xl:grid-cols-6",
}: {
  items: MetricItem[];
  loading?: boolean;
  columnsClass?: string;
}) {
  return (
    <section
      aria-label="Indikator utama"
      className={cn("grid gap-3", columnsClass)}
    >
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <div
            key={item.label}
            className="flex min-w-0 flex-col justify-between rounded-xl border bg-card p-3.5 text-card-foreground"
          >
            <div className="flex items-start justify-between gap-2 text-xs font-medium text-muted-foreground">
              <span className="line-clamp-2 leading-snug">{item.label}</span>
              {Icon && <Icon className="mt-0.5 size-3.5 shrink-0 text-primary" />}
            </div>
            {loading ? (
              <Skeleton className="mt-2.5 h-7 w-20" />
            ) : (
              <div className="mt-2">
                <p className="text-xl font-bold tracking-tight tabular-nums sm:text-2xl">
                  {item.value}
                </p>
                {item.delta && (
                  <p className="mt-0.5 text-xs font-medium text-foreground tabular-nums">
                    {item.delta}
                    {item.deltaNote && (
                      <span className="ml-1 font-normal text-muted-foreground">
                        {item.deltaNote}
                      </span>
                    )}
                  </p>
                )}
                {item.hint && (
                  <p className="mt-0.5 text-xs leading-snug text-muted-foreground">
                    {item.hint}
                  </p>
                )}
              </div>
            )}
          </div>
        );
      })}
    </section>
  );
}
