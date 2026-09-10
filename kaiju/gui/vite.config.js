import { defineConfig } from "vite";

export default defineConfig({
  server: {
    host: "127.0.0.1",
    port: 3000,
    strictPort: true
  },
  preview: {
    host: "127.0.0.1",
    port: 3000,
    strictPort: true
  },
  build: {
    outDir: "dist",
    sourcemap: true,
    chunkSizeWarningLimit: 650,
    rollupOptions: {
      output: {
        manualChunks(id) {
          const normalized = id.replaceAll("\\", "/");
          if (normalized.includes("/node_modules/")) {
            if (normalized.includes("/three/")) return "vendor-three";
            return "vendor";
          }
          if (normalized.includes("/src/pages/")) return "pages";
          if (normalized.includes("/src/panels/")) return "panels";
          if (normalized.includes("/src/services/")) return "services";
          if (normalized.includes("/src/viewport/")) return "viewport";
          if (normalized.includes("/src/runtime/")) return "runtime";
          return undefined;
        }
      }
    }
  }
});
