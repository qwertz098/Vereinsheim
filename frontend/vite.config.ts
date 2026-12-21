import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vite";

// In development the API runs on :8000 (uv run uvicorn app.main:create_app --factory); Vite forwards to it.
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
      // the documentation site, when the server has it (scripts/build_docs.py --in-app ../frontend/dist/help)
      "/help": "http://127.0.0.1:8000",
    },
  },
  build: {
    sourcemap: false,
    chunkSizeWarningLimit: 600,
    // Fonts stay files: the CSP allows fonts from this site only (no data: URLs), and the website's fonts load
    // only when chosen.
    assetsInlineLimit: (file) => (/\.(woff2?|ttf|otf)$/.test(file) ? false : undefined),
  },
});
