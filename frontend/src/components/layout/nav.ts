import {
  BrainCircuit,
  Flag,
  LayoutDashboard,
  Map,
  Sparkles,
  TrendingUp,
  Workflow,
} from "lucide-react";

export type NavItem = {
  readonly to: "/" | "/tren" | "/peta" | "/negara" | "/prediksi" | "/model" | "/pipeline";
  readonly label: string;
  readonly icon: typeof LayoutDashboard;
  readonly desc: string;
};

export const NAV_GROUPS: readonly { readonly label: string; readonly items: readonly NavItem[] }[] = [
  {
    label: "Eksplorasi",
    items: [
      { to: "/", label: "Ringkasan", icon: LayoutDashboard, desc: "Ringkasan manajemen dan temuan utama" },
      { to: "/tren", label: "Tren", icon: TrendingUp, desc: "Tren, musiman, dan anomali" },
      { to: "/peta", label: "Peta", icon: Map, desc: "Peta panas grid 1°" },
      { to: "/negara", label: "Negara", icon: Flag, desc: "Peringkat negara bendera" },
    ],
  },
  {
    label: "Prediksi",
    items: [
      { to: "/prediksi", label: "Prediksi", icon: Sparkles, desc: "Aktual vs prediksi bulan berikutnya" },
      { to: "/model", label: "Model", icon: BrainCircuit, desc: "Evaluasi model dan baseline" },
    ],
  },
  {
    label: "Kualitas data",
    items: [
      { to: "/pipeline", label: "Pipeline", icon: Workflow, desc: "Rekonsiliasi, versi, dan impor data" },
    ],
  },
];

export const NAV: readonly NavItem[] = NAV_GROUPS.flatMap((g) => g.items);
