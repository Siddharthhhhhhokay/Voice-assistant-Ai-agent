import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const api = `http://127.0.0.1:${process.env.VAIU_API_PORT || 4000}`;

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": api } },
  preview: { proxy: { "/api": api } },
  test: { environment: "jsdom", globals: true, setupFiles: "./tests/setup.ts" },
});
