import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/ws": {
        target: process.env.CANTEEN_API || "http://127.0.0.1:8000",
        ws: true,
      },
      "/api": {
        target: process.env.CANTEEN_API || "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
