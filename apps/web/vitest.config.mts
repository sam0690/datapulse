import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": new URL(".", import.meta.url).pathname } },
  test: { environment: "jsdom", setupFiles: ["./vitest.setup.ts"], globals: true, include: ["**/*.test.{ts,tsx}"], exclude: ["node_modules/**", ".next/**"] },
});
