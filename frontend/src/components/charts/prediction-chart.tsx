import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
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
import { fmt, fmtCompact, monthLabel } from "@/lib/format";

export function PredictionChart({ model }: { model: Schemas["ModelSeries"] }) {
  const pts = model.points;
  const firstTest = pts.find((p) => p.split === "test")?.month;
  const firstProv = pts.find((p) => p.provisional)?.month;
  const lastMonth = pts[pts.length - 1]?.month;
  const config = {
    actual: { label: "Aktual", color: "var(--chart-1)" },
    predicted: { label: `Prediksi (${model.model})`, color: "var(--chart-2)" },
  } satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="h-72 w-full">
      <LineChart data={pts} margin={{ left: 0, right: 12, top: 12 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis
          dataKey="month"
          tick={{ fontSize: 12 }}
          tickLine={false}
          minTickGap={36}
          tickFormatter={monthLabel}
        />
        <YAxis
          tick={{ fontSize: 12 }}
          tickLine={false}
          axisLine={false}
          width={52}
          tickFormatter={fmtCompact}
        />
        <ChartTooltip
          content={
            <ChartTooltipContent
              labelFormatter={(_, p) => {
                const d = p?.[0]?.payload as Schemas["SeriesPoint"] | undefined;
                return d
                  ? `${monthLabel(d.month)} (${d.split}${d.provisional ? ", provisional" : ""})`
                  : "";
              }}
              formatter={(v, n) => (
                <span className="flex w-full justify-between gap-3">
                  <span className="text-muted-foreground">
                    {config[n as keyof typeof config]?.label ?? n}
                  </span>
                  <span className="font-mono font-medium tabular-nums">
                    {fmt(Number(v))} jam
                  </span>
                </span>
              )}
            />
          }
        />
        <ChartLegend content={<ChartLegendContent />} />
        {firstTest && (
          <ReferenceLine
            x={firstTest}
            stroke="var(--foreground)"
            strokeOpacity={0.4}
            strokeDasharray="3 3"
            label={{ value: "Uji", position: "insideTopRight", fontSize: 11 }}
          />
        )}
        {firstProv && lastMonth && (
          <ReferenceArea
            x1={firstProv}
            x2={lastMonth}
            fill="var(--warning)"
            fillOpacity={0.12}
            label={{ value: "provisional", fontSize: 11, position: "insideTopLeft" }}
          />
        )}
        <Line
          dataKey="actual"
          stroke="var(--color-actual)"
          strokeWidth={2.25}
          dot={false}
          isAnimationActive={false}
        />
        <Line
          dataKey="predicted"
          stroke="var(--color-predicted)"
          strokeWidth={2.25}
          strokeDasharray="6 3"
          dot={false}
          isAnimationActive={false}
        />
      </LineChart>
    </ChartContainer>
  );
}
