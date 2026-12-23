/** Rótulos de UI-08 (los mismos textos que los dominios D-17, D-81 y los de trayectoria del catálogo). */

export const ESTADO_CIFRA: Record<string, { icono: string; texto: string }> = {
  coincide: { icono: "✓", texto: "Coincide" },
  difiere: { icono: "✕", texto: "Difiere" },
  inconsistente_consigo_mismo: { icono: "⇄", texto: "Inconsistente consigo mismo" },
  por_verificar: { icono: "?", texto: "Por verificar" },
  sin_fuente_oficial: { icono: "∅", texto: "Sin fuente oficial" },
}

export const MOTIVO: Record<string, string> = {
  sin_liga: "Sin indicador ligado todavía",
  sin_registro_publico: "No hay registro oficial público de ese dato",
  definicion_distinta: "El dato oficial mide otra cosa",
  territorio_distinto: "El dato oficial es de otro territorio",
  periodo_distinto: "No hay dato oficial del mismo periodo",
  periodo_sin_leer: "El periodo citado no se pudo leer",
  ruptura_serie: "La serie oficial cambió de metodología en ese periodo",
  fuente_no_cargada: "La fuente oficial no está cargada en VETA",
  cifra_de_encuesta: "Cifra de una encuesta: se coteja contra la encuesta",
}

export const MARCA: Record<string, string> = {
  periodo_no_declarado: "Periodo no declarado: se usó el último periodo oficial completo",
}

export const TIPO_TRAYECTORIA: Record<string, string> = {
  iniciativa: "Iniciativa",
  punto_acuerdo: "Punto de acuerdo",
  votacion: "Votación",
  cargo: "Cargo",
  comision: "Comisión",
  candidatura: "Candidatura",
}

export const AUTORIA: Record<string, string> = {
  propia: "Autoría propia",
  suscriptor: "Suscriptor",
  adhesion: "Adhesión",
  sin_autoria: "Sin autoría (votos, cargos)",
}

export const SENTIDO_VOTO: Record<string, string> = {
  a_favor: "A favor",
  en_contra: "En contra",
  abstencion: "Abstención",
  ausente: "Ausente",
}

export const VERIFICACION: Record<string, string> = {
  verificado: "Verificado",
  por_verificar_audio: "Por verificar contra el audio",
  por_verificar_fuente: "Pista: por verificar contra la fuente",
  contradicho: "Contradicho",
}

/** Tono de una percepción (contrato 1.3, `oro.percepcion.tono`). Lo asigna quien extrae la nota, no VETA. */
export const ORDEN_TONO = ["favorable", "mixto", "desfavorable"] as const
export type Tono = (typeof ORDEN_TONO)[number]
export const TONO: Record<Tono, { icono: string; texto: string; plural: string }> = {
  favorable: { icono: "▲", texto: "Favorable", plural: "favorables" },
  mixto: { icono: "◆", texto: "Mixta", plural: "mixtas" },
  desfavorable: { icono: "▼", texto: "Desfavorable", plural: "desfavorables" },
}
export const esTono = (k: string): k is Tono => (ORDEN_TONO as readonly string[]).includes(k)

/** Quién dice una percepción (`oro.percepcion.quien`). */
export const QUIEN: Record<string, string> = {
  columnista: "Columnistas",
  medio: "Medios",
  politico: "Políticos",
  partido_propio: "Su propio partido",
  organizacion: "Organizaciones",
  ciudadania: "Ciudadanía",
}

/** Marcas de revisión (dominios `dom_tipo_marca_revision` y `dom_motivo_marca_revision`). */
export const TIPO_MARCA: Record<string, string> = {
  posible_desinformacion: "Posible desinformación",
  posible_actividad_coordinada: "Posible actividad coordinada",
}
export const MOTIVO_MARCA: Record<string, string> = {
  dato_contradicho: "Dato contradicho por una fuente oficial",
  cita_fuera_de_contexto: "Cita inventada o sacada de contexto",
  contenido_alterado: "Imagen, audio o video alterado",
  fuente_suplantada: "Fuente inexistente o suplantada",
  mismo_texto_varios_medios: "Mismo texto en varios medios en poco tiempo",
  otro: "Otro motivo (en la nota)",
}

/** Concreción de una propuesta (D-concreción), de menos a más concreta. */
export const CONCRECION: Record<string, string> = {
  idea_general: "Idea general",
  propuesta: "Propuesta",
  compromiso_cifra_fecha: "Compromiso con cifra y fecha",
}
export const NIVEL_CONCRECION: Record<string, { nivel: number; corto: string }> = {
  idea_general: { nivel: 1, corto: "idea" },
  propuesta: { nivel: 2, corto: "propuesta" },
  compromiso_cifra_fecha: { nivel: 3, corto: "compromiso" },
}
