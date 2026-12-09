import { Link } from "@tanstack/react-router";
import { cn } from "@/lib/utils";
import { NAV } from "./nav";
import { Logo } from "./logo";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

export function SidebarContent({
  collapsed,
  onNavigate,
}: {
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  return (
    <TooltipProvider delayDuration={100}>
      <div className="flex h-full flex-col text-sidebar-foreground">
        <div className="flex h-14 shrink-0 items-center gap-3 px-4">
          <Logo className="size-8 shrink-0" />
          {!collapsed && (
            <div className="min-w-0 leading-tight">
              <p className="text-base font-bold tracking-tight">AquaCast</p>
              <p className="truncate text-[11px] text-sidebar-muted">
                Aquatic Activity Forecasting
              </p>
            </div>
          )}
        </div>
        <nav aria-label="Navigasi utama" className="flex-1 space-y-1 px-2 py-3">
          {NAV.map((item) => {
            const link = (
              <Link
                to={item.to}
                onClick={onNavigate}
                activeOptions={{ exact: item.to === "/" }}
                className={cn(
                  "flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium text-sidebar-muted transition-colors hover:bg-sidebar-accent hover:text-sidebar-foreground",
                  collapsed && "justify-center px-0",
                )}
                activeProps={{
                  className: "bg-sidebar-accent text-sidebar-foreground",
                  "aria-current": "page",
                }}
              >
                <item.icon className="size-5 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
            return collapsed ? (
              <Tooltip key={item.to}>
                <TooltipTrigger asChild>{link}</TooltipTrigger>
                <TooltipContent side="right">{item.label}</TooltipContent>
              </Tooltip>
            ) : (
              <div key={item.to}>{link}</div>
            );
          })}
        </nav>
        {!collapsed && (
          <p className="px-4 pb-4 text-[11px] leading-relaxed text-sidebar-muted">
            Data: Global Fishing Watch (CC BY-NC 4.0). Apparent fishing effort, bukan hasil tangkapan.
          </p>
        )}
      </div>
    </TooltipProvider>
  );
}
