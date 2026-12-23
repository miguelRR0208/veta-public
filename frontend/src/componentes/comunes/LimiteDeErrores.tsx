import { Component, type ErrorInfo, type ReactNode } from "react"

interface Props {
  children: ReactNode
}

interface Estado {
  error: Error | null
}

/**
 * C-33 (15 nov 2026): si una pantalla falla al dibujarse (o no carga su código), antes se desmontaba toda la SPA y
 * quedaba la página en blanco, sin menú. Este límite envuelve solo el área de la pantalla: el menú y la barra
 * superior siguen. «Reintentar» vuelve a dibujarla; si falló la descarga de su código, hace falta recargar.
 * El armazón le da una clave por ruta, así que cambiar de pantalla también lo reinicia.
 */
export class LimiteDeErrores extends Component<Props, Estado> {
  state: Estado = { error: null }

  static getDerivedStateFromError(error: Error): Estado {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("[VETA] La pantalla tuvo un error", error, info.componentStack)
  }

  render() {
    const { error } = this.state
    if (error === null) return this.props.children
    return (
      <section className="limite-error" role="alert">
        <h1>Esta pantalla tuvo un error</h1>
        <p className="texto-2">
          El resto de VETA sigue funcionando: puedes usar el menú o intentar de nuevo. Si se repite, recarga la página.
        </p>
        <div className="limite-error-acciones">
          <button type="button" onClick={() => this.setState({ error: null })}>
            Reintentar
          </button>
          <button type="button" onClick={() => window.location.reload()}>
            Recargar la página
          </button>
        </div>
        <details>
          <summary>Detalle técnico</summary>
          <pre>{error.message || String(error)}</pre>
        </details>
      </section>
    )
  }
}
