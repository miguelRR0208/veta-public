import type { Sesion } from "../../api/cliente"

interface Props {
  sesion: Sesion
  elegir: (id: number) => void
}

/**
 * Campaña activa siempre visible (RT-05). Lista nativa: accesible con teclado y cómoda en el teléfono.
 * Cada opción muestra el nombre de la campaña, que ya incluye su elección.
 */
export function SelectorCampana({ sesion, elegir }: Props) {
  const activa = sesion.campana_activa
  return (
    <div className="selector-campana">
      <label htmlFor="campana-activa">Campaña activa</label>
      <select
        id="campana-activa"
        value={activa ? String(activa.id) : ""}
        onChange={(e) => e.target.value && elegir(Number(e.target.value))}
      >
        {!activa && (
          <option value="" disabled>
            — Elige una campaña —
          </option>
        )}
        {sesion.campanas.map((c) => (
          <option key={c.id} value={String(c.id)}>
            {c.nombre}
            {c.estado === "cerrada" ? " (cerrada)" : ""}
          </option>
        ))}
      </select>
    </div>
  )
}
