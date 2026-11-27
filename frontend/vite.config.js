// Vite dev server settings.
//
// The proxy is the important part: the page runs on http://localhost:5173, and
// every request to /api/... is forwarded to FastAPI on http://localhost:8000.
// So the frontend code can call "/api/ask" without knowing the backend's port,
// and the browser never sees a cross-origin request.

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
    },
  },
});
