import fs from "node:fs";
import path from "node:path";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";

// maplibre resolves its worker relative to the module url, which breaks once
// bundled; serve worker + shared chunk from a fixed public path instead
function copyMaplibreWorker() {
  const src = path.resolve(import.meta.dirname, "node_modules/maplibre-gl/dist");
  const dst = path.resolve(import.meta.dirname, "public/maplibre");
  fs.mkdirSync(dst, { recursive: true });
  for (const f of ["maplibre-gl-worker.mjs", "maplibre-gl-shared.mjs"]) {
    fs.copyFileSync(path.join(src, f), path.join(dst, f));
  }
}

export default defineConfig(({ mode }) => {
  copyMaplibreWorker();
  const env = loadEnv(mode, process.cwd(), "");
  const target =
    env.VITE_PROXY_TARGET || `http://localhost:${env.BACKEND_PORT || 8101}`;
  const importsTarget =
    env.VITE_IMPORTS_TARGET || `http://localhost:${env.IMPORTER_PORT || 8090}`;
  const proxy = {
    "/api": { target, changeOrigin: true },
    "/health": { target, changeOrigin: true },
    "/imports": { target: importsTarget, changeOrigin: true },
  };
  return {
    plugins: [
      tanstackRouter({ target: "react", autoCodeSplitting: true }),
      react(),
      tailwindcss(),
    ],
    resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
    server: { port: 5173, proxy },
    preview: { proxy },
    build: { chunkSizeWarningLimit: 1200 },
  };
});
