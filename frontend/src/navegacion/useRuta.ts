import { useCallback, useEffect, useState } from "react"

/** Ruta actual con el historial del navegador, sin recargar la página. */
export function useRuta(): [string, (ruta: string) => void] {
  const [ruta, setRuta] = useState(() => window.location.pathname)

  useEffect(() => {
    const alVolver = () => setRuta(window.location.pathname)
    window.addEventListener("popstate", alVolver)
    return () => window.removeEventListener("popstate", alVolver)
  }, [])

  const navegar = useCallback((nueva: string) => {
    if (nueva !== window.location.pathname) window.history.pushState(null, "", nueva)
    setRuta(nueva)
  }, [])

  return [ruta, navegar]
}
