import { useState } from "react";
import { CalendarIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { monthLabel } from "@/lib/format";

function parse(iso: string) {
  const [y, m] = iso.split("-").map(Number);
  return new Date(y, m - 1, 1);
}

function toIso(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
}

// picks a month: any day clicked is snapped to the first of that month
export function MonthDatePicker({
  label,
  value,
  onChange,
  min,
  max,
}: {
  label: string;
  value: string | undefined;
  onChange: (iso: string) => void;
  min?: string;
  max?: string;
}) {
  const [open, setOpen] = useState(false);
  const selected = value ? parse(value) : undefined;
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button variant="outline" className="w-full justify-start font-normal sm:w-44" aria-label={label}>
            <CalendarIcon />
            {value ? monthLabel(value) : "Pilih bulan"}
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-auto p-0" align="start">
          <Calendar
            mode="single"
            selected={selected}
            defaultMonth={selected ?? (max ? parse(max) : undefined)}
            startMonth={min ? parse(min) : undefined}
            endMonth={max ? parse(max) : undefined}
            disabled={[
              ...(min ? [{ before: parse(min) }] : []),
              ...(max ? [{ after: new Date(parse(max).getFullYear(), parse(max).getMonth() + 1, 0) }] : []),
            ]}
            onSelect={(d) => {
              if (!d) return;
              onChange(toIso(d));
              setOpen(false);
            }}
          />
        </PopoverContent>
      </Popover>
    </div>
  );
}
