import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { ErrorState, BlockSkeleton } from "@/components/common/states";
import { FilterSelect } from "@/components/common/filter-select";
import { HeatMap, type MapCell } from "@/components/map/heat-map";
import { Badge } from "@/components/ui/badge";
import { useGeartypeOptions, useYearOptions } from "@/hooks/use-filters";
import { useMeta } from "@/hooks/use-meta";
import { fmt } from "@/lib/format";
import { CELL_OPTIONS, optInt, optStr } from "@/lib/search";

export const Route = createFileRoute("/peta")({
  validateSearch: (s: Record<string, unknown>) => ({
    year: optInt(s.year),
    geartype: optStr(s.geartype),
    cells: CELL_OPTIONS.find((c) => c === Number(s.cells)),
  }),
  component: PetaPage,
});

function PetaPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { data: meta } = useMeta();
  const years = useYearOptions();
  const gears = useGeartypeOptions();
  const [bbox, setBbox] = useState<string>();
  const year = search.year ?? meta?.years?.max;
  const max_cells = search.cells ?? 5000;

  const q = useQuery({
    ...queries.mapGrid({ year: year ?? 0, geartype: search.geartype, max_cells, bbox }),
    enabled: year !== undefined,
  });

  const cells: MapCell[] =
    q.data?.cells.map((c) => ({
      lat: c.lat,
      lon: c.lon,
      v: c.fishing_hours,
      props: { fishing_hours: c.fishing_hours, hours: c.hours },
    })) ?? [];
  const totalHours = cells.reduce((s, c) => s + (c.props.fishing_hours ?? 0), 0);
  const set = (patch: Partial<typeof search>) =>
    navigate({ search: (p) => ({ ...p, ...patch }), replace: true });

  return (
    <Page>
      <PageHeader
        title="Peta"
        description="Sebaran spasial estimasi jam penangkapan per sel grid. Klik sel untuk menyematkan detail di ponsel atau tanpa hover."
      />
      <div className="grid grid-cols-2 items-end gap-3 rounded-xl border bg-card p-3 sm:flex sm:flex-wrap">
        <FilterSelect
          label="Tahun"
          value={year?.toString()}
          options={years}
          onChange={(v) => set({ year: v ? Number(v) : undefined })}
          className="w-full sm:w-32"
        />
        <FilterSelect
          label="Alat tangkap"
          allLabel="Semua alat tangkap"
          value={search.geartype}
          options={gears}
          onChange={(v) => set({ geartype: v })}
          className="w-full sm:w-48"
        />
        <FilterSelect
          label="Batas sel lanjutan"
          value={String(max_cells)}
          options={CELL_OPTIONS.map((c) => ({ value: String(c), label: c.toLocaleString("id-ID") }))}
          onChange={(v) => set({ cells: CELL_OPTIONS.find((c) => c === Number(v)) })}
          className="w-full sm:w-36"
        />
      </div>
      <Panel
        title={`Grid estimasi jam penangkapan · ${year ?? "-"}${year && year >= 2024 ? " (provisional)" : ""}`}
        description={
          q.data && (
            <span className="flex flex-wrap items-center gap-2">
              <span className="tabular-nums">
                {fmt(q.data.cell_count)} sel · resolusi aktual {q.data.resolution_deg}° · total tampak{" "}
                {fmt(totalHours)} jam
              </span>
              {q.data.truncated && (
                <Badge variant="outline" className="border-warning/60 text-warning">
                  Dipangkas: perbesar peta untuk resolusi lebih halus
                </Badge>
              )}
            </span>
          )
        }
      >
        {q.isError ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} className="h-[30rem]" />
        ) : year === undefined || (q.isPending && q.fetchStatus !== "idle") ? (
          <BlockSkeleton className="h-[30rem]" />
        ) : (
          <HeatMap
            className="h-[calc(100dvh-20rem)] min-h-[26rem] sm:min-h-[32rem]"
            cells={cells}
            resolution={q.data?.resolution_deg ?? 1}
            mode="sequential"
            legendLabel="Estimasi jam fishing per sel"
            onBboxChange={setBbox}
            loading={q.isFetching}
            empty={
              q.data && q.data.cells.length === 0
                ? "Tidak ada aktivitas tercatat pada filter atau area ini (berbeda dari nilai 0 di dalam grid aktif)."
                : undefined
            }
            renderHover={(p) => (
              <>
                <p className="font-semibold">
                  Sel {p.lat}°, {p.lon}°
                </p>
                <p>Jam fishing: {fmt(p.fishing_hours)}</p>
                <p>Jam aktivitas: {fmt(p.hours)}</p>
              </>
            )}
          />
        )}
      </Panel>
    </Page>
  );
}
