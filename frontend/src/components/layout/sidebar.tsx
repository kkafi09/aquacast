import { Link } from "@tanstack/react-router";
import { cn } from "@/lib/utils";
import { NAV_GROUPS } from "./nav";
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
        <nav aria-label="Navigasi utama" className="flex-1 space-y-4 overflow-y-auto px-2 py-3">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="space-y-1">
              {!collapsed && (
                <p className="px-3 pb-1 text-[11px] font-semibold tracking-wider text-sidebar-muted/80 uppercase">
                  {group.label}
                </p>
              )}
              {group.items.map((item) => {
                const link = (
                  <Link
                    to={item.to}
                    onClick={onNavigate}
                    activeOptions={{ exact: item.to === "/" }}
                    className={cn(
                      "flex h-9 items-center gap-3 rounded-lg px-3 text-sm font-medium text-sidebar-muted transition-colors hover:bg-sidebar-accent hover:text-sidebar-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      collapsed && "justify-center px-0",
                    )}
                    activeProps={{
                      className: "bg-sidebar-accent text-sidebar-foreground",
                      "aria-current": "page",
                    }}
                  >
                    <item.icon className="size-4 shrink-0" />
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
            </div>
          ))}
        </nav>
        {!collapsed && (
          <p className="border-t border-sidebar-border px-4 py-3 text-[11px] leading-relaxed text-sidebar-muted">
            Global Fishing Watch (CC BY-NC 4.0). Estimasi jam penangkapan dari AIS, bukan hasil tangkapan.
          </p>
        )}
      </div>
    </TooltipProvider>
  );
}
