import { useQuery } from "@tanstack/react-query";
import { queries } from "@/api/queries";

export const useMeta = () => useQuery({ ...queries.meta(), staleTime: 60_000 });
