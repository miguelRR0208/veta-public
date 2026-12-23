/** Salidas de la SPA hacia otras páginas (el panel). Aislado para poder sustituirlo en las pruebas. */
export const navegador = {
  ir(url: string): void {
    window.location.assign(url)
  },
}
