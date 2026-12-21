import { useEffect, useMemo, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import { queries, type Schemas } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { QueryBoundary } from "@/components/common/states";
import { FilterSelect } from "@/components/common/filter-select";
import { YearRangeFilter } from "@/components/common/year-range-filter";
import { HBarChart } from "@/components/charts/trend-charts";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fmt, fmtPct } from "@/lib/format";
import { optEnum, yearRange } from "@/lib/search";

const GROUPS = ["flag", "flag_group"] as const;

export const Route = createFileRoute("/negara")({
  validateSearch: (s: Record<string, unknown>) => ({
    ...yearRange(s),
    group_by: optEnum(s.group_by, GROUPS),
  }),
  component: NegaraPage,
});

type Row = Schemas["FlagRankItem"];

function NegaraPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const group_by = search.group_by ?? "flag";
  const q = useQuery(
    queries.flagRanking({
      year_from: search.year_from,
      year_to: search.year_to,
      group_by,
      limit: 100,
    }),
  );
  const [sorting, setSorting] = useState<SortingState>([{ id: "fishing_hours", desc: true }]);

  const columns = useMemo<ColumnDef<Row>[]>(
    () => [
      {
        accessorKey: "rank",
        header: "Peringkat",
        cell: (c) => <span className="tabular-nums">{c.getValue<number>()}</span>,
      },
      {
        accessorKey: "name",
        header: group_by === "flag" ? "Bendera kapal" : "Grup bendera",
        cell: (c) => {
          const n = c.getValue<string>();
          return (
            <span className="font-medium">
              {n}
              {n.startsWith("UNKNOWN") && (
                <span className="ml-1 text-xs font-normal text-muted-foreground">
                  (tidak teridentifikasi)
                </span>
              )}
            </span>
          );
        },
      },
      ...(group_by === "flag"
        ? ([
            {
              accessorKey: "flag_group",
              header: "Kelompok",
              cell: (c) => c.getValue<string | null>() ?? "-",
            },
          ] as ColumnDef<Row>[])
        : []),
      {
        accessorKey: "fishing_hours",
        header: "Jam fishing",
        cell: (c) => <span className="tabular-nums">{fmt(c.getValue<number>())}</span>,
      },
      {
        accessorKey: "hours",
        header: "Jam aktivitas",
        cell: (c) => <span className="tabular-nums">{fmt(c.getValue<number>())}</span>,
      },
      {
        accessorKey: "fishing_ratio",
        header: "Rasio fishing",
        cell: (c) => <span className="tabular-nums">{fmtPct(c.getValue<number | null>())}</span>,
      },
      {
        accessorKey: "share",
        header: "Porsi total filter",
        cell: (c) => {
          const v = c.getValue<number | null>();
          return (
            <div className="flex min-w-28 items-center gap-2">
              <Progress value={(v ?? 0) * 100} className="h-1.5 w-16" aria-label="Porsi total filter" />
              <span className="text-xs tabular-nums">{fmtPct(v)}</span>
            </div>
          );
        },
      },
    ],
    [group_by],
  );

  // tanstack table is not memoizable by react compiler; harmless here
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data: q.data?.items ?? [],
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: 10 } },
  });

  // reset ke halaman 1 setiap kali filter berubah
  useEffect(() => {
    table.setPageIndex(0);
  }, [search.year_from, search.year_to, group_by, table]);

  const topItems = (q.data?.items ?? []).slice(0, 10);

  return (
    <Page>
      <PageHeader
        title="Negara"
        description="Distribusi berdasarkan negara bendera kapal pada sinyal AIS. Kelompok UNKNOWN menandakan bendera tidak teridentifikasi; bukan lokasi perairan."
      />
      <div className="grid grid-cols-2 items-end gap-3 rounded-xl border bg-card p-3 sm:flex sm:flex-wrap">
        <YearRangeFilter
          from={search.year_from}
          to={search.year_to}
          onChange={(r) => navigate({ search: (p) => ({ ...p, ...r }), replace: true })}
        />
        <FilterSelect
          label="Kelompokkan"
          value={group_by}
          options={[
            { value: "flag", label: "Per bendera" },
            { value: "flag_group", label: "Per grup (known/unknown)" },
          ]}
          onChange={(v) =>
            navigate({ search: (p) => ({ ...p, group_by: optEnum(v, GROUPS) }), replace: true })
          }
        />
      </div>

      <Panel
        title="Peringkat teratas"
        description={
          q.data &&
          `Penyebut porsi adalah total filter (${fmt(q.data.total_fishing_hours)} jam), bukan jumlah baris satu halaman.`
        }
      >
        <QueryBoundary
          query={q}
          isEmpty={(d) => d.items.length === 0}
          emptyHint="Belum ada data peringkat untuk filter ini."
          className="h-64"
        >
          {() => (
            <HBarChart
              label="Jam fishing"
              rows={topItems.map((i) => ({
                name: `${i.name} (${fmtPct(i.share)})`,
                value: i.fishing_hours,
              }))}
            />
          )}
        </QueryBoundary>
      </Panel>

      <Panel
        title="Tabel lengkap peringkat bendera"
        description="Klik judul kolom untuk mengurutkan. Gunakan bilah gulir tabel pada layar sempit."
      >
        <QueryBoundary
          query={q}
          isEmpty={(d) => d.items.length === 0}
          emptyHint="Belum ada data ranking."
        >
          {() => (
            <div className="space-y-3">
              <div className="max-h-[28rem] overflow-auto">
                <Table>
                  <TableHeader className="sticky top-0 bg-card">
                    {table.getHeaderGroups().map((hg) => (
                      <TableRow key={hg.id}>
                        {hg.headers.map((h) => {
                          const sorted = h.column.getIsSorted();
                          return (
                            <TableHead
                              key={h.id}
                              aria-sort={
                                sorted === "asc"
                                  ? "ascending"
                                  : sorted === "desc"
                                    ? "descending"
                                    : "none"
                              }
                            >
                              <button
                                type="button"
                                className="inline-flex items-center gap-1 font-medium hover:text-foreground"
                                onClick={h.column.getToggleSortingHandler()}
                              >
                                {flexRender(h.column.columnDef.header, h.getContext())}
                                {sorted === "asc" ? (
                                  <ArrowUp className="size-3.5" />
                                ) : sorted === "desc" ? (
                                  <ArrowDown className="size-3.5" />
                                ) : (
                                  <ArrowUpDown className="size-3.5 opacity-40" />
                                )}
                              </button>
                            </TableHead>
                          );
                        })}
                      </TableRow>
                    ))}
                  </TableHeader>
                  <TableBody>
                    {table.getRowModel().rows.map((r) => (
                      <TableRow key={r.id}>
                        {r.getVisibleCells().map((c) => (
                          <TableCell key={c.id}>
                            {flexRender(c.column.columnDef.cell, c.getContext())}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                <span className="tabular-nums">
                  Halaman {table.getState().pagination.pageIndex + 1} dari{" "}
                  {Math.max(table.getPageCount(), 1)} ({table.getRowCount()} baris)
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => table.previousPage()}
                    disabled={!table.getCanPreviousPage()}
                  >
                    <ChevronLeft className="size-3.5" /> Sebelumnya
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => table.nextPage()}
                    disabled={!table.getCanNextPage()}
                  >
                    Berikutnya <ChevronRight className="size-3.5" />
                  </Button>
                </div>
              </div>
            </div>
          )}
        </QueryBoundary>
      </Panel>
    </Page>
  );
}
