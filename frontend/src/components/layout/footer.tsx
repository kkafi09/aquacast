export const CITATION =
  "Global Fishing Watch. 2025. Global AIS-based Apparent Fishing Effort Dataset, Version 3.0. https://doi.org/10.5281/zenodo.14982712";

export const LIMITATIONS = [
  "Yang ditampilkan adalah apparent fishing effort, yaitu estimasi model dari sinyal AIS, bukan hasil tangkapan.",
  "AquaCast adalah alat bantu analisis, bukan pendeteksi illegal fishing dan bukan pengukur stok ikan.",
  "Kapal tanpa AIS tidak tercakup, dan cakupan AIS satelit berubah antar tahun.",
  "Data 2024 bersifat provisional menurut Global Fishing Watch.",
];

export function Footer() {
  return (
    <footer className="mt-10 border-t px-4 py-6 text-xs leading-relaxed text-muted-foreground sm:px-6">
      <p className="mb-2 font-semibold text-foreground">Batasan data</p>
      <ul className="list-disc space-y-1 pl-4">
        {LIMITATIONS.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
      <p className="mt-3">
        Lisensi data:{" "}
        <a
          className="underline underline-offset-2 hover:text-foreground"
          href="https://creativecommons.org/licenses/by-nc/4.0/"
          target="_blank"
          rel="noreferrer"
        >
          CC BY-NC 4.0
        </a>{" "}
        (penggunaan non-komersial dengan atribusi). Sitasi: {CITATION}
      </p>
      <p className="mt-2">AquaCast (Aquatic Activity Forecasting), Kelompok 7.</p>
    </footer>
  );
}
