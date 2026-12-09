import {
  BrainCircuit,
  Flag,
  LayoutDashboard,
  Map,
  Sparkles,
  TrendingUp,
  Workflow,
} from "lucide-react";

export const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, desc: "Ringkasan effort dan KPI" },
  { to: "/tren", label: "Tren", icon: TrendingUp, desc: "Tren, musiman, anomali" },
  { to: "/prediksi", label: "Prediksi", icon: Sparkles, desc: "Aktual vs prediksi bulan berikutnya" },
  { to: "/model", label: "Model", icon: BrainCircuit, desc: "Perbandingan model dan baseline" },
  { to: "/negara", label: "Negara", icon: Flag, desc: "Ranking negara bendera" },
  { to: "/peta", label: "Peta", icon: Map, desc: "Peta panas grid 1°" },
  { to: "/pipeline", label: "Pipeline", icon: Workflow, desc: "Kualitas data dan run terakhir" },
] as const;
