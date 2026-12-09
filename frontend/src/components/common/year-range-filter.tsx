import { FilterSelect } from "./filter-select";
import { useYearOptions } from "@/hooks/use-filters";

export function YearRangeFilter({
  from,
  to,
  onChange,
}: {
  from?: number;
  to?: number;
  onChange: (r: { year_from?: number; year_to?: number }) => void;
}) {
  const years = useYearOptions();
  const num = (v?: string) => (v ? Number(v) : undefined);
  return (
    <>
      <FilterSelect
        label="Dari tahun"
        allLabel="Awal"
        value={from?.toString()}
        options={years}
        onChange={(v) => onChange({ year_from: num(v), year_to: to })}
        className="w-full sm:w-32"
      />
      <FilterSelect
        label="Sampai tahun"
        allLabel="Akhir"
        value={to?.toString()}
        options={years}
        onChange={(v) => onChange({ year_from: from, year_to: num(v) })}
        className="w-full sm:w-32"
      />
    </>
  );
}
