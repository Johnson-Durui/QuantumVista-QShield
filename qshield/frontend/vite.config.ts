import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8788",
        changeOrigin: true,
      },
      "/ws": {
        target: "ws://127.0.0.1:8788",
        ws: true,
      },
      "/metrics": {
        target: "http://127.0.0.1:8788",
        changeOrigin: true,
      },
      "/docs": {
        target: "http://127.0.0.1:8788",
        changeOrigin: true,
      },
      "/openapi.json": {
        target: "http://127.0.0.1:8788",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "../web_dist",
    emptyOutDir: true,
    chunkSizeWarningLimit: 500,
    rollupOptions: {
      output: {
        manualChunks: {
          "vendor-react": ["react", "react-dom"],
          "vendor-icons": ["lucide-react"],
        },
      },
    },
  },
});
