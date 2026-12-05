// Vite turns the React source (src/) into plain files in dist/ ("npm run build").
// The Python server (reviewapp) serves dist/, so running the app needs no Node.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // "npm run dev" (for changing the page): calls to /api go to the Python server on port 8000.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
