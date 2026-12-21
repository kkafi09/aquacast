import { useState, type ReactNode } from "react";
import { PanelLeftClose, PanelLeftOpen, Menu } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { CoverageBar } from "@/components/common/coverage-bar";
import { useIsDesktop } from "@/hooks/use-media";
import { usePipelineStatusMonitor } from "@/hooks/use-pipeline-status";
import { useMeta } from "@/hooks/use-meta";
import { cn } from "@/lib/utils";
import { yearsSpanLabel } from "@/lib/format";
import { SidebarContent } from "./sidebar";
import { Footer } from "./footer";

const KEY = "aquacast.sidebar";

function readCollapsed() {
  try {
    return localStorage.getItem(KEY) === "collapsed";
  } catch {
    return false;
  }
}

export function AppShell({ children }: { children: ReactNode }) {
  const desktop = useIsDesktop();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [mobileOpen, setMobileOpen] = useState(false);
  const monitor = usePipelineStatusMonitor();
  const { data: meta } = useMeta();

  const toggle = () => {
    if (!desktop) return setMobileOpen(true);
    setCollapsed((c) => {
      try {
        localStorage.setItem(KEY, c ? "open" : "collapsed");
      } catch {
        /* storage unavailable */
      }
      return !c;
    });
  };

  const periodLabel = meta?.available_years?.length
    ? yearsSpanLabel(meta.available_years)
    : meta?.years
      ? `${meta.years.min}–${meta.years.max}`
      : "";

  return (
    <div className="flex h-dvh overflow-hidden bg-sidebar">
      <aside
        className={cn(
          "hidden shrink-0 transition-[width] duration-200 md:block",
          collapsed ? "w-16" : "w-64",
        )}
      >
        <SidebarContent collapsed={collapsed} />
      </aside>
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent
          side="left"
          className="w-64 border-sidebar-border bg-sidebar p-0 [&>button]:text-sidebar-foreground"
        >
          <SheetHeader className="sr-only">
            <SheetTitle>Navigasi</SheetTitle>
            <SheetDescription>Menu halaman AquaCast</SheetDescription>
          </SheetHeader>
          <SidebarContent collapsed={false} onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col bg-background md:mt-2 md:rounded-tl-2xl md:border-l md:border-t">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b bg-card px-3 sm:px-5">
          <Button
            variant="ghost"
            size="icon"
            className="size-8"
            onClick={toggle}
            aria-label={desktop ? (collapsed ? "Perluas sidebar" : "Ciutkan sidebar") : "Buka menu"}
          >
            {!desktop ? (
              <Menu className="size-4" />
            ) : collapsed ? (
              <PanelLeftOpen className="size-4" />
            ) : (
              <PanelLeftClose className="size-4" />
            )}
          </Button>
          <p className="text-sm font-semibold md:hidden">AquaCast</p>
          <div className="ml-auto flex items-center gap-3 text-xs text-muted-foreground">
            {periodLabel && (
              <span className="hidden font-medium text-foreground sm:inline">
                Periode {periodLabel}
              </span>
            )}
            <span className="hidden lg:inline">
              Estimasi jam penangkapan dari AIS (GFW)
            </span>
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-7xl px-4 pt-3 sm:px-6">
            <CoverageBar
              status={monitor.status}
              isError={monitor.isError}
              lastUpdatedAt={monitor.lastUpdatedAt}
              refreshError={monitor.refreshError}
              newYearNotice={monitor.newYearNotice}
              onDismissNewYear={monitor.dismissNewYear}
              onRetry={() => monitor.refetch()}
            />
          </div>
          {children}
          <Footer />
        </main>
      </div>
    </div>
  );
}
