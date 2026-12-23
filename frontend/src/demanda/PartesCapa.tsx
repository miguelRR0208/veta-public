/**
 * Piezas de la capa «Lo que se pide» del mapa (E11, sesión 5; Datos públicos, sin campaña): selector de tema (por
 * omisión el de más documentos) y de periodo, la nota R10, los municipios con más documentos del tema, la ventana
 * de un municipio y las filas de la tabla. Clases de 0, 1, 2 y 3 o más documentos en rampa ámbar.
 */
import { NOMBRE_PERIODO_DEMANDA, PERIODOS_DEMANDA, type DemandaEstatal, type PeriodoDemanda, textoDocumentos } from "./datos"

const PRIMEROS = 10

interface PropsPanel {
  datos: DemandaEstatal
  tema: string | null
  elegirTema: (tema: string) => void
  meses: PeriodoDemanda
  elegirMeses: (meses: PeriodoDemanda) => void
  abrirPantalla?: () => void
}

export function PiezasDemanda({ datos, tema, elegirTema, meses, elegirMeses, abrirPantalla }: PropsPanel) {
  const grupo = datos.por_tema.find((g) => g.clave === tema) ?? null
  const primeros = [...(grupo?.detalle ?? [])]
    .sort((a, b) => b.documentos - a.documentos || a.nombre.localeCompare(b.nombre, "es"))
    .slice(0, PRIMEROS)
  return (
    <>
      <p className="camp-nota" role="note">
        {datos.nota}
      </p>
      <div className="camp-elegir">
        <label>
          <span>Tema</span>
          <select value={tema ?? ""} onChange={(e) => elegirTema(e.target.value)} disabled={datos.por_tema.length === 0}>
            {datos.por_tema.length === 0 && <option value="">Sin demanda en el periodo</option>}
            {datos.por_tema.map((g) => (
              <option key={g.clave} value={g.clave}>
                {g.nombre} ({g.documentos})
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Periodo</span>
          <select value={meses} onChange={(e) => elegirMeses(Number(e.target.value) as PeriodoDemanda)}>
            {PERIODOS_DEMANDA.map((p) => (
              <option key={p} value={p}>
                {NOMBRE_PERIODO_DEMANDA[p]}
              </option>
            ))}
          </select>
        </label>
      </div>
      {grupo ? (
        <>
          <p className="texto-2">
            {grupo.nombre}: {textoDocumentos(grupo.documentos)} en {grupo.detalle.length}{" "}
            {grupo.detalle.length === 1 ? "municipio" : "municipios"}.
          </p>
          <ol className="camp-ranking">
            {primeros.map((c) => (
              <li key={c.clave}>
                <span>{c.nombre}</span> <b>{textoDocumentos(c.documentos)}</b>
              </li>
            ))}
          </ol>
        </>
      ) : (
        <p className="texto-2">No hay señales de demanda en el periodo.</p>
      )}
      {abrirPantalla && (
        <button type="button" className="elec-volver elec-exportar" onClick={abrirPantalla}>
          Abrir Dolor y demanda
        </button>
      )}
    </>
  )
}

export function DetalleDemanda({ temaNombre, cuenta }: { temaNombre: string; cuenta: { documentos: number } | null }) {
  return (
    <p>
      {temaNombre}: <b>{textoDocumentos(cuenta?.documentos ?? 0)}</b> con señales de demanda.
    </p>
  )
}

export function filasDemanda(municipios: { clave: string; nombre: string }[], cuentas: Map<string, { documentos: number }>) {
  return municipios
    .map((m) => ({ ...m, cuenta: cuentas.get(m.clave) ?? { documentos: 0 } }))
    .sort((a, b) => b.cuenta.documentos - a.cuenta.documentos || a.nombre.localeCompare(b.nombre, "es"))
    .map((m) => ({
      clave: m.clave,
      celdas: [m.nombre, String(m.cuenta.documentos)],
    }))
}
export const ENCABEZADOS_DEMANDA = ["Municipio", "Documentos"]
