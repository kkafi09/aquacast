import { createRootRouteWithContext, Link, Outlet } from "@tanstack/react-router";
import type { QueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/layout/app-shell";
import { EmptyState } from "@/components/common/states";
import { Page } from "@/components/common/page";

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: () => (
    <AppShell>
      <Outlet />
    </AppShell>
  ),
  notFoundComponent: () => (
    <Page>
      <EmptyState
        title="Halaman tidak ditemukan"
        hint={
          <Link to="/" className="underline">
            Kembali ke dashboard
          </Link>
        }
      />
    </Page>
  ),
});
