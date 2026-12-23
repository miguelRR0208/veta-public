import { defineConfig, devices } from "@playwright/test"

// Pruebas de extremo a extremo de la SPA compilada (vite preview) a 390 y 1366 px, con axe.
// La API se simula en cada prueba (page.route): no hace falta el backend ni la red.
export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: true,
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:4173", trace: "off" },
  webServer: {
    // Sin pnpm: corre igual en la imagen oficial de Playwright (scripts/verificar.sh).
    command: "node_modules/.bin/vite build && node_modules/.bin/vite preview --host 127.0.0.1 --port 4173",
    url: "http://127.0.0.1:4173/static/spa/",
    reuseExistingServer: false,
    timeout: 120_000,
  },
  projects: [
    { name: "telefono-390", use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 } } },
    { name: "escritorio-1366", use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 900 } } },
  ],
})
