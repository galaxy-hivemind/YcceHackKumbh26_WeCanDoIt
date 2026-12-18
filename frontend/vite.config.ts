import { defineConfig } from "vite";

// Dev server proxies the local API; the production build is served by the Python backend (offline).
export default defineConfig({
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8765" } },
  build: { outDir: "dist", sourcemap: false },
  test: { environment: "node", include: ["tests/**/*.test.ts"] },
});
