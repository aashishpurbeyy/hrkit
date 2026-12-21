import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development, calls to /api go to the FastAPI dev server (`uv run fastapi dev`).
// Set API_PROXY_TARGET to use a different address. In production, web/vercel.json
// forwards them to the deployed API instead.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      "/api": process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000",
    },
  },
});
