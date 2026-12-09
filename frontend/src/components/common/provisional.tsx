import { Badge } from "@/components/ui/badge";

export function ProvisionalBadge({ label = "Provisional" }: { label?: string }) {
  return (
    <Badge variant="outline" className="border-warning/60 bg-warning/10 text-foreground">
      {label}
    </Badge>
  );
}
