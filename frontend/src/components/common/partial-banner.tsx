import { Info } from "lucide-react";
import { useMeta } from "@/hooks/use-meta";

export const FULL_FROM = 2012;
export const FULL_TO = 2024;

export function PartialBanner() {
  const { data } = useMeta();
  const y = data?.years;
  if (!y || (y.min <= FULL_FROM && y.max >= FULL_TO)) return null;
  return (
    <div
      role="status"
      className="flex items-start gap-2 rounded-lg border border-warning/50 bg-warning/10 px-3 py-2 text-sm"
    >
      <Info className="mt-0.5 size-4 shrink-0 text-warning" />
      <p>
        <span className="font-semibold">Data parsial.</span> Tahun yang tersedia {y.min} sampai{" "}
        {y.max}, lebih sempit dari {FULL_FROM}-{FULL_TO}. Angka total dan tren hanya mencakup rentang ini.
      </p>
    </div>
  );
}
