import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    // In development the API runs separately: uvicorn tavola.main:app --port 8000
    proxy: { "/api": "http://localhost:8000" },
  },
});
