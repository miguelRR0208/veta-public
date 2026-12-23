interface Props {
  etapa: string
}

/** Pantalla aún sin construir (E0): dice en qué etapa del plan llega. Su título va en la barra superior (C-39). */
export function Marcador({ etapa }: Props) {
  const cuando = /^E\d+$/.test(etapa) ? `en ${etapa}` : etapa.charAt(0).toLowerCase() + etapa.slice(1)
  return (
    <section className="marcador" aria-label="Pantalla en construcción">
      <p className="texto-2">Esta pantalla se construye {cuando}, según el plan de codificación.</p>
    </section>
  )
}
