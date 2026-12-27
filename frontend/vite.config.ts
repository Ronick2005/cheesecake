import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const server = process.env.CHEESECAKE_SERVER ?? "http://127.0.0.1:7070";

export default defineConfig({
  plugins: [react()],
  // The server's content policy allows files from itself only, so nothing may be inlined.
  // The licenses of the packages inside go with the files.
  build: { assetsInlineLimit: 0, license: { fileName: "licenses.md" } },
  server: { proxy: { "/api": server } },
  test: { environment: "jsdom", setupFiles: "src/test/setup.ts", restoreMocks: true },
});
