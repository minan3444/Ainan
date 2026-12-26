// Tek dosya üretir: backend/app/api/static/desk.js (sunucuda Node gerekmez).
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  publicDir: false,
  build: {
    outDir: "../backend/app/api/static",
    emptyOutDir: false,
    lib: { entry: "src/main.jsx", formats: ["iife"], name: "AinanDeskBundle", fileName: () => "desk.js" },
  },
});
