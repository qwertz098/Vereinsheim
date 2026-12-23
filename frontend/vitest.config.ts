import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [vue()],
  // css: layout.test.ts reads styles.css, other style sheets stay empty
  test: { environment: "jsdom", css: { include: /styles\.css/ }, setupFiles: ["src/test-setup.ts"], include: ["src/**/*.test.ts", "scripts/**/*.test.mjs"] },
});
