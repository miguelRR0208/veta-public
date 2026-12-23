"""Comparación de una corrida de VETA con el prototipo (ADR-026): cada diferencia queda explicada."""

from veta.entorno.dominio.comparacion import Pieza, comparar, informe

DESDE, HASTA = "2026-10-20", "2026-10-31"


def _p(doc_id: str, **c: object) -> Pieza:
    datos: dict[str, object] = {
        "fecha": "2026-10-22",
        "medio": "Diario Uno",
        "dominio": "uno.example",
        "titulo": f"Titular {doc_id}",
        "estado": "ok",
        "origen": "google_news",
        **c,
    }
    return Pieza(doc_id, **datos)  # type: ignore[arg-type]


def test_cada_diferencia_tiene_su_causa() -> None:
    prototipo = [
        _p("p-igual"),
        _p("p-manual", estado="manual"),
        _p("p-distinto", estado="ok"),
        _p("p-medio", titulo="Mismo titular", medio="Diario 1"),
        _p("p-wp", origen="wordpress", dominio="otro.example"),
        _p("p-gn"),
        _p("p-fuera", fecha="2026-10-10"),
    ]
    veta = [
        _p("p-igual"),
        _p("p-manual", estado="bloqueado"),
        _p("p-distinto", estado="texto_corto"),
        _p("p-otro-id", titulo="Mismo  titular", medio="Diario Uno"),
        _p("p-nuevo", fecha="2026-10-30", busquedas=('"Candidato A"',)),
        _p("p-hoy"),
        _p("p-cola", origen="lectura_manual"),
    ]
    c = comparar(prototipo, veta, DESDE, HASTA, sitios_wp_veta={"uno.example"}, corte_prototipo="2026-10-29")
    assert (c.prototipo, c.veta, c.en_ambos, c.estados_distintos) == (6, 7, 3, 1)
    causas = {d.doc_id: d.causa for d in c.diferencias}
    assert causas == {
        "p-distinto": "estado del texto distinto",
        "p-medio": "mismo titular con otro doc_id (el medio se nombra distinto)",
        "p-wp": "WordPress de un sitio que VETA no consulta",
        "p-gn": "el agregador ya no lo devuelve con las mismas consultas",
        "p-nuevo": "publicado después del corte del prototipo",
        "p-hoy": "el agregador lo devuelve hoy y no cuando corrió el prototipo",
        "p-cola": "entró por la cola de lectura manual",
    }
    # Todo documento que está en un solo lado queda explicado (el gemelo por titular, una sola vez).
    solos = (c.prototipo - c.en_ambos) + (c.veta - c.en_ambos)
    assert len([d for d in c.diferencias if d.lado != "ambos"]) == solos - 1
    texto = informe(c)
    assert "| p-gn | prototipo |" in texto and "en ambos: 3" in texto
