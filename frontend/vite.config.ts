import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = "127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  build: { chunkSizeWarningLimit: 1500 },
  // "npm run dev" with a running backend; the origin check of the backend needs the same host
  server: {
    proxy: {
      "/api": { target: `http://${backend}`, changeOrigin: false },
      "/ws": { target: `ws://${backend}`, ws: true, changeOrigin: false },
    },
  },
});
