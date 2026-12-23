/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// En desarrollo, Vite reenvía la API, el panel y los estáticos a Django (servicio web de compose.dev.yaml).
// Compilada, la SPA vive en /static/spa/ y Django entrega index.html (ADR-003).
const backend = process.env.VETA_BACKEND ?? "http://127.0.0.1:8000"

export default defineConfig(({ command, isPreview }) => ({
  // Compilada (y en la vista previa) vive en /static/spa/; en desarrollo, en la raíz.
  base: command === "build" || isPreview ? "/static/spa/" : "/",
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      "/api": { target: backend },
      "/admin": { target: backend },
      "/static": { target: backend },
      "/tiles": { target: backend },
    },
  },
  // La vista previa (pruebas de extremo a extremo) sirve la SPA compilada sola, sin reenviar a Django.
  preview: { proxy: {} },
  // MapLibre ocupa ~1 MB, pero va en su propio fragmento: solo se descarga al abrir la vista territorial.
  // Dos páginas: la SPA y la vista de impresión de los entregables (E5, ADR-007), que abre el exportador.
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
    chunkSizeWarningLimit: 1300,
    rollupOptions: { input: { main: "index.html", imprimir: "imprimir.html" } },
  },
  test: {
    environment: "jsdom",
    include: ["tests/unidad/**/*.test.{ts,tsx}"],
    setupFiles: ["tests/unidad/preparar.ts"],
    restoreMocks: true,
  },
}))
