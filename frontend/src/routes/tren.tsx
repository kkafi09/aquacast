import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { queries } from "@/api/queries";
import { Page, PageHeader } from "@/components/common/page";
import { Panel } from "@/components/common/panel";
import { QueryBoundary } from "@/components/common/states";
import { FilterSelect } from "@/components/common/filter-select";
import { YearRangeFilter } from "@/components/common/year-range-filter";
import { MonthlyTrendChart, SeasonalityChart, YearlyChart } from "@/components/charts/trend-charts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useFlagOptions, useGeartypeOptions } from "@/hooks/use-filters";
import { fmt, fmt3, monthLabel } from "@/lib/format";
import { optStr, yearRange } from "@/lib/search";

export const Route = createFileRoute("/tren")({
  validateSearch: (s: Record<string, unknown>) => ({
    ...yearRange(s),
    flag: optStr(s.flag),
    geartype: optStr(s.geartype),
  }),
  component: TrenPage,
});

function TrenPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const flags = useFlagOptions();
  const gears = useGeartypeOptions();
  const years = { year_from: search.year_from, year_to: search.year_to };
  const filtered = Boolean(search.flag || search.geartype);
  const full = { ...years, flag: search.flag, geartype: search.geartype };

  const monthly = useQuery(queries.monthly(full));
  const yearly = useQuery(queries.yearly(full));
  const season = useQuery(queries.seasonality(years));
  const anomalies = useQuery(queries.anomalies({ ...years, only_anomalies: true, limit: 100 }));
  const set = (patch: Partial<typeof search>) =>
    navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true });

  return (
    <Page>
      <PageHeader
        title="Tren"
        description="Tren bulanan dan tahunan apparent fishing effort, pola musiman, dan penanda anomali antar periode."
      />
      <div className="grid grid-cols-2 items-end gap-3 sm:flex sm:flex-wrap">
        <YearRangeFilter from={search.year_from} to={search.year_to} onChange={(r) => set(r)} />
        <FilterSelect label="Flag" allLabel="Semua flag" value={search.flag} options={flags} onChange={(v) => set({ flag: v })} />
        <FilterSelect label="Geartype" allLabel="Semua geartype" value={search.geartype} options={gears} onChange={(v) => set({ geartype: v })} />
        {(filtered || search.year_from || search.year_to) && (
          <Button variant="ghost" onClick={() => navigate({ search: { year_from: undefined, year_to: undefined, flag: undefined, geartype: undefined }, replace: true })}>
            Reset filter
          </Button>
        )}
      </div>

      <Panel
        title="Tren bulanan"
        description={
          filtered
            ? "Penanda anomali hanya tersedia untuk total semua flag dan geartype."
            : "Titik merah menandai bulan yang menyimpang dari baseline (z-score)."
        }
      >
        <QueryBoundary query={monthly} isEmpty={(d) => d.points.length === 0} emptyHint="Tidak ada data untuk filter ini, atau pipeline belum dijalankan.">
          {(d) => <MonthlyTrendChart points={d.points} anomalies={filtered ? [] : anomalies.data?.items} height={300} />}
        </QueryBoundary>
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Tren tahunan">
          <QueryBoundary query={yearly} isEmpty={(d) => d.points.length === 0} emptyHint="Tidak ada data untuk filter ini.">
            {(d) => <YearlyChart points={d.points} />}
          </QueryBoundary>
        </Panel>
        <Panel title="Pola musiman" description="Rata-rata jam fishing per bulan kalender (garis tebal) dan per tahun. Tidak mengikuti filter flag dan geartype.">
          <QueryBoundary query={season} isEmpty={(d) => d.profile.length === 0} emptyHint="Belum ada data musiman.">
            {(d) => <SeasonalityChart data={d} />}
          </QueryBoundary>
        </Panel>
      </div>

      <Panel title="Anomali antar periode" description="Bulan dengan jam fishing jauh di atas atau di bawah baseline. Tidak mengikuti filter flag dan geartype.">
        <QueryBoundary
          query={anomalies}
          isEmpty={(d) => d.items.length === 0}
          emptyTitle="Tidak ada anomali"
          emptyHint="Tidak ada bulan yang menyimpang pada rentang ini."
          className="h-40"
        >
          {(d) => (
            <div className="max-h-80 overflow-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Bulan</TableHead>
                    <TableHead className="text-right">Jam fishing</TableHead>
                    <TableHead className="text-right">Baseline</TableHead>
                    <TableHead className="text-right">z-score</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {d.items.map((a) => (
                    <TableRow key={a.date}>
                      <TableCell>
                        {monthLabel(a.date)} {a.year >= 2024 && <Badge variant="outline" className="ml-1">provisional</Badge>}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">{fmt(a.fishing_hours)}</TableCell>
                      <TableCell className="text-right tabular-nums">{fmt(a.baseline)}</TableCell>
                      <TableCell className="text-right tabular-nums">{fmt3(a.zscore)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </QueryBoundary>
      </Panel>
    </Page>
  );
}
