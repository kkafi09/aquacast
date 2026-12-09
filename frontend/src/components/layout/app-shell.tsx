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
import { useIsDesktop } from "@/hooks/use-media";
import { cn } from "@/lib/utils";
import { SidebarContent } from "./sidebar";
import { Footer } from "./footer";
import { PartialBanner } from "@/components/common/partial-banner";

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
        <SheetContent side="left" className="w-64 border-sidebar-border bg-sidebar p-0 [&>button]:text-sidebar-foreground">
          <SheetHeader className="sr-only">
            <SheetTitle>Navigasi</SheetTitle>
            <SheetDescription>Menu halaman AquaCast</SheetDescription>
          </SheetHeader>
          <SidebarContent collapsed={false} onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col bg-background md:mt-2 md:rounded-tl-3xl md:border-l md:border-t">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b px-3 sm:px-4">
          <Button
            variant="ghost"
            size="icon"
            onClick={toggle}
            aria-label={desktop ? (collapsed ? "Perluas sidebar" : "Ciutkan sidebar") : "Buka menu"}
          >
            {!desktop ? (
              <Menu />
            ) : collapsed ? (
              <PanelLeftOpen />
            ) : (
              <PanelLeftClose />
            )}
          </Button>
          <p className="text-sm font-semibold md:hidden">AquaCast</p>
          <p className="ml-auto hidden text-xs text-muted-foreground sm:block">
            Apparent fishing effort dari sinyal AIS (GFW)
          </p>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-7xl px-4 pt-4 sm:px-6">
            <PartialBanner />
          </div>
          {children}
          <Footer />
        </main>
      </div>
    </div>
  );
}
