import { defineConfig } from "vite";

// Keep the browser's local host and origin intact for the API's same-origin checks.
export default defineConfig({
  server: {
    host: "127.0.0.1",
    proxy: { "/api": { target: "http://127.0.0.1:48651", changeOrigin: false } },
  },
});
