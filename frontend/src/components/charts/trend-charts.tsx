import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  Scatter,
  XAxis,
  YAxis,
} from "recharts";
import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";
import type { Schemas } from "@/api/queries";
import { fmt, fmtCompact, MONTHS, monthLabel } from "@/lib/format";

const tick = { fontSize: 11 };

export function MonthlyTrendChart({
  points,
  anomalies = [],
  height = 280,
}: {
  points: Schemas["MonthlyPoint"][];
  anomalies?: Schemas["AnomalyPoint"][];
  height?: number;
}) {
  const anomalyDates = new Set(anomalies.filter((a) => a.is_anomaly).map((a) => a.date));
  const data = points.map((p) => ({
    date: p.date,
    fishing_hours: p.fishing_hours,
    anomaly: anomalyDates.has(p.date) ? p.fishing_hours : null,
  }));
  const config = {
    fishing_hours: { label: "Jam fishing", color: "var(--chart-1)" },
    anomaly: { label: "Anomali", color: "var(--chart-5)" },
  } satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="w-full" style={{ height }}>
      <AreaChart data={data} margin={{ left: 0, right: 8, top: 8 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="date" tick={tick} tickLine={false} minTickGap={36} tickFormatter={monthLabel} />
        <YAxis tick={tick} tickLine={false} axisLine={false} width={48} tickFormatter={fmtCompact} />
        <ChartTooltip
          content={
            <ChartTooltipContent
              labelFormatter={(_, p) => monthLabel(String(p?.[0]?.payload?.date ?? ""))}
              formatter={(v, n) => (
                <span className="flex w-full justify-between gap-3">
                  <span className="text-muted-foreground">{config[n as keyof typeof config]?.label ?? n}</span>
                  <span className="font-mono font-medium">{fmt(Number(v))} jam</span>
                </span>
              )}
            />
          }
        />
        <Area
          dataKey="fishing_hours"
          type="monotone"
          stroke="var(--color-fishing_hours)"
          fill="var(--color-fishing_hours)"
          fillOpacity={0.15}
          strokeWidth={2}
          dot={false}
          isAnimationActive={false}
        />
        {anomalies.length > 0 && (
          <Scatter dataKey="anomaly" fill="var(--color-anomaly)" isAnimationActive={false} />
        )}
      </AreaChart>
    </ChartContainer>
  );
}

export function YearlyChart({ points }: { points: Schemas["YearlyPoint"][] }) {
  const config = { fishing_hours: { label: "Jam fishing", color: "var(--chart-1)" } } satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="h-64 w-full">
      <BarChart data={points} margin={{ left: 0, right: 8, top: 8 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="year" tick={tick} tickLine={false} />
        <YAxis tick={tick} tickLine={false} axisLine={false} width={48} tickFormatter={fmtCompact} />
        <ChartTooltip
          content={
            <ChartTooltipContent
              formatter={(v) => <span className="font-mono font-medium">{fmt(Number(v))} jam</span>}
            />
          }
        />
        <Bar dataKey="fishing_hours" fill="var(--color-fishing_hours)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ChartContainer>
  );
}

const PALETTE = ["var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];

export function SeasonalityChart({ data }: { data: Schemas["SeasonalityResponse"] }) {
  const years = [...new Set(data.series.map((s) => s.year))].sort();
  const rows = MONTHS.map((label, i) => {
    const row: Record<string, number | string | null> = { month: label };
    const prof = data.profile.find((p) => p.month === i + 1);
    row.profile = prof?.avg_fishing_hours ?? null;
    for (const y of years) {
      row[`y${y}`] = data.series.find((s) => s.year === y && s.month === i + 1)?.fishing_hours ?? null;
    }
    return row;
  });
  const config: ChartConfig = { profile: { label: "Rata-rata antar tahun", color: "var(--chart-1)" } };
  years.forEach((y, i) => {
    config[`y${y}`] = { label: String(y), color: PALETTE[i % PALETTE.length] };
  });
  return (
    <ChartContainer config={config} className="h-72 w-full">
      <LineChart data={rows} margin={{ left: 0, right: 8, top: 8 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="month" tick={tick} tickLine={false} />
        <YAxis tick={tick} tickLine={false} axisLine={false} width={48} tickFormatter={fmtCompact} />
        <ChartTooltip content={<ChartTooltipContent formatter={(v, n) => (
          <span className="flex w-full justify-between gap-3">
            <span className="text-muted-foreground">{config[String(n)]?.label ?? n}</span>
            <span className="font-mono font-medium">{fmt(Number(v))}</span>
          </span>
        )} />} />
        {years.length <= 8 && <ChartLegend content={<ChartLegendContent />} />}
        {years.map((y, i) => (
          <Line
            key={y}
            dataKey={`y${y}`}
            stroke={PALETTE[i % PALETTE.length]}
            strokeWidth={1}
            strokeOpacity={0.55}
            dot={false}
            connectNulls
            isAnimationActive={false}
          />
        ))}
        <Line dataKey="profile" stroke="var(--color-profile)" strokeWidth={3} dot={{ r: 3 }} isAnimationActive={false} />
      </LineChart>
    </ChartContainer>
  );
}

export function HBarChart({
  rows,
  label,
  format = fmtCompact,
  height,
  yWidth = 138,
}: {
  rows: { name: string; value: number }[];
  label: string;
  format?: (v: number) => string;
  height?: number;
  yWidth?: number;
}) {
  const config = { value: { label, color: "var(--chart-1)" } } satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="w-full" style={{ height: height ?? Math.max(160, rows.length * 30 + 20) }}>
      <BarChart data={rows} layout="vertical" margin={{ left: 0, right: 12 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" />
        <XAxis type="number" tick={tick} tickLine={false} axisLine={false} tickFormatter={format} />
        <YAxis type="category" dataKey="name" tick={tick} tickLine={false} axisLine={false} width={yWidth} interval={0} />
        <ChartTooltip
          cursor={false}
          content={<ChartTooltipContent hideLabel formatter={(v, _n, item) => (
            <span className="flex w-full justify-between gap-3">
              <span className="text-muted-foreground">{item?.payload?.name}</span>
              <span className="font-mono font-medium">{format(Number(v))}</span>
            </span>
          )} />}
        />
        <Bar dataKey="value" fill="var(--color-value)" radius={4} isAnimationActive={false} />
      </BarChart>
    </ChartContainer>
  );
}
