import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ALL } from "@/lib/search";

export type Option = { value: string; label: string };

export function FilterSelect({
  label,
  value,
  onChange,
  options,
  allLabel,
  className = "w-full sm:w-44",
}: {
  label: string;
  value: string | undefined;
  onChange: (v: string | undefined) => void;
  options: Option[];
  allLabel?: string;
  className?: string;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <Select
        value={value ?? (allLabel ? ALL : "")}
        onValueChange={(v) => onChange(v === ALL ? undefined : v)}
      >
        <SelectTrigger className={className} aria-label={label}>
          <SelectValue placeholder="Pilih" />
        </SelectTrigger>
        <SelectContent>
          {allLabel && <SelectItem value={ALL}>{allLabel}</SelectItem>}
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
