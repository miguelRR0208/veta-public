"""Unidad: resumen informativo (E11, sesión 3; RF-M2-03), con la lista de chequeo del diseño del 12 nov.

(a) cada cifra lleva fuente y fecha; (b) no hay secciones ni textos de agenda o de mensaje; (c) la demanda
lleva documentos, medio propio y la nota R10; (d) no hay nombres del público; (f) la fecha de una nota se
rotula; (g) lleva la marca de uso interno; (h) respeta la veda. (e), que cabe en una carta, se prueba con el
impresor real (`integracion/test_impresor_e11.py`). Los valores esperados salen de los datos falsos.
"""

import json
from datetime import date, timedelta
from typing import Any

import pytest

from veta.entregables.aplicacion.contenido import armar
from veta.entregables.dominio.entregable import (
    NOTA_DEMANDA,
    PALABRAS_AGENDA,
    TOPE_ACTORES_INFORMATIVO,
    TOPE_CITABLES,
    TOPE_CITAS_INFORMATIVO,
    TOPE_TEMAS_INFORMATIVO,
    TOPE_VISITAS_INFORMATIVO,
    EntregableInvalido,
    NoEncontrado,
    Solicitud,
    marca,
    palabras_de_agenda,
)
from veta.entregables.puertos.entregables import (
    ActorDiscurso,
    Ajustes,
    CitableLeido,
    CitaDiscurso,
    DemandaMunicipioLeida,
    DemandaTemaLeida,
    DiscursoLeido,
    VisitaInformativa,
    VisitasLeidas,
)
from veta.entregables.tests.unidad.test_exportar import AJUSTES, CAMPANA, HOY, LectorFalso

NOMBRE_DEL_PUBLICO = "Eufrosina Quintanilla Ficticia"


class LectorInformativo(LectorFalso):
    def __init__(self) -> None:
        super().__init__()
        self.lista_citables = [
            CitableLeido(f"Tema {i}", f"En Fresnillo, «Indicador {i}» es de {i}0 % en 2025 (INEGI, EIC).",
                         (2,), "INEGI · Encuesta Intercensal 2025", "2025")
            for i in range(TOPE_CITABLES + 1)
        ]  # fmt: skip
        self.temas_estado = [f"Tema {i}" for i in range(TOPE_CITABLES + 1)] + ["Seguridad", "Agua"]
        self.discurso_leido = DiscursoLeido(
            afirmaciones=14,
            documentos=9,
            en_medio_propio=2,
            primera=date(2026, 3, 1),
            ultima=date(2026, 10, 30),
            actores=tuple(
                ActorDiscurso(f"Actor {i}", 6 - i, i % 2) for i in range(TOPE_ACTORES_INFORMATIVO + 2)
            ),
            temas=tuple((f"Tema discurso {i}", 5 - i) for i in range(TOPE_TEMAS_INFORMATIVO + 1)),
            citas=tuple(
                CitaDiscurso(
                    "Actor 0", f"Texto {i}", "parafrasis", "diagnostico", "Medio A", i == 1,
                    date(2026, 10, 30 - i), f"§{i}", f"https://a.mx/{i}",
                )
                for i in range(TOPE_CITAS_INFORMATIVO + 1)
            ),
        )  # fmt: skip
        self.demanda_leida = DemandaMunicipioLeida(
            12,
            date(2025, 11, 5),
            HOY,
            5,
            1,
            tuple(DemandaTemaLeida(f"Demanda {i}", 4 - i, 1 if i == 0 else 0) for i in range(4)),
        )
        self.visitas_leidas = VisitasLeidas(
            "Actor A",
            tuple(
                VisitaInformativa(
                    HOY - timedelta(days=10 * (i + 1)), i == 0, "reunion", "Medio B", i == 2, ("Agua",)
                )
                for i in range(TOPE_VISITAS_INFORMATIVO + 2)
            ),
        )

    def temas_citables(self, cve_ent: str) -> list[str]:
        return list(self.temas_estado)

    def discurso(self, cvegeo: str) -> DiscursoLeido:
        return self.discurso_leido

    def demanda(self, campana_id: int, cvegeo: str, hoy: date) -> DemandaMunicipioLeida:
        return self.demanda_leida

    def visitas(self, campana_id: int, cvegeo: str) -> VisitasLeidas:
        return self.visitas_leidas


def _armar(lector: LectorInformativo | None = None, ajustes: Ajustes = AJUSTES) -> Any:
    s = Solicitud("resumen_informativo", "pdf", "Equipo de gira", cvegeo="32010")
    return armar(CAMPANA, s, hoy=HOY, ajustes=ajustes, lector=lector or LectorInformativo())


def test_el_tipo_pide_municipio_y_se_exporta_en_pdf_y_png() -> None:
    with pytest.raises(EntregableInvalido):
        Solicitud("resumen_informativo", "pdf", "Equipo")
    with pytest.raises(EntregableInvalido):
        Solicitud("resumen_informativo", "csv", "Equipo", cvegeo="32010")
    assert Solicitud("resumen_informativo", "png", "Equipo", cvegeo="32010").clave == "32010"
    with pytest.raises(NoEncontrado):
        armar(
            CAMPANA, Solicitud("resumen_informativo", "pdf", "E", cvegeo="32999"), hoy=HOY, ajustes=AJUSTES,
            lector=LectorInformativo(),
        )  # fmt: skip


def test_encabezado_con_prioridad_y_cobertura_del_candidato() -> None:
    lector = LectorInformativo()
    d = _armar(lector).datos
    assert d["tipo"] == "resumen_informativo" and d["titulo"] == "Resumen informativo · Fresnillo"
    con_indice = sorted(
        (p for p in lector.lista_prioridades if p.indice is not None),
        key=lambda p: (-(p.indice or 0), p.cvegeo),
    )
    propia = next(p for p in lector.lista_prioridades if p.cvegeo == "32010")
    assert d["prioridad"] == {
        "lugar": [p.cvegeo for p in con_indice].index("32010") + 1,
        "total": len(con_indice),
        "indice": format(propia.indice, "f"),
        "cobertura": propia.cobertura,
        "candidato": "Actor A",
    }
    lector.lista_prioridades = [p for p in lector.lista_prioridades if p.cvegeo != "32010"]
    assert _armar(lector).datos["prioridad"] is None  # sin cálculo de prioridad no se inventa un lugar


def test_a_cada_cifra_lleva_fuente_y_fecha() -> None:
    lector = LectorInformativo()
    d = _armar(lector).datos
    assert (len(d["citables"]), d["citables_mas"]) == (
        TOPE_CITABLES,
        len(lector.lista_citables) - TOPE_CITABLES,
    )
    assert all(c["fuente"] and c["periodo"] for c in d["citables"])
    assert d["basicos"]["poblacion"]["periodo"] and d["basicos"]["poblacion"]["fuente"]
    assert d["electoral"]["fuente"] and d["electoral"]["eleccion"]
    assert d["sin_cifra"] == ["Agua", "Seguridad"]  # una línea, sin el dato estatal


def test_b_sin_agenda_ni_mensaje() -> None:
    d = _armar().datos
    assert set(d) >= {"citables", "discurso", "demanda", "visitas", "prioridad"}
    assert not {"destacados", "hallazgos", "agenda", "mensaje", "sugerencias"} & set(d)
    assert palabras_de_agenda(json.dumps(d, ensure_ascii=False)) == []
    assert palabras_de_agenda("Agenda del día") == ["agenda"] and palabras_de_agenda("mensajería") == []
    assert "agenda" in PALABRAS_AGENDA


def test_c_la_demanda_lleva_documentos_medio_propio_y_la_nota() -> None:
    lector = LectorInformativo()
    dem = _armar(lector).datos["demanda"]
    assert dem["nota"] == NOTA_DEMANDA and "no encuesta" in dem["nota"]
    assert (dem["documentos"], dem["medio_propio"], dem["meses"]) == (5, 1, 12)
    assert len(dem["temas"]) == TOPE_TEMAS_INFORMATIVO and dem["temas_mas"] == 1
    assert all({"documentos", "medio_propio"} <= set(x) for x in dem["temas"])


def test_d_sin_nombres_del_publico() -> None:
    lector = LectorInformativo()
    texto = json.dumps(_armar(lector).datos, ensure_ascii=False)
    assert NOMBRE_DEL_PUBLICO not in texto
    # Lo que se dice es de actores del catálogo; la demanda solo trae temas y conteos.
    d = _armar(lector).datos
    assert {c["actor"] for c in d["discurso"]["citas"]} <= {a.nombre for a in lector.discurso_leido.actores}
    assert all(set(x) == {"tema", "documentos", "medio_propio"} for x in d["demanda"]["temas"])


def test_lo_que_se_dice_con_sus_topes() -> None:
    lector = LectorInformativo()
    dis = _armar(lector).datos["discurso"]
    assert len(dis["actores"]) == TOPE_ACTORES_INFORMATIVO and dis["actores_mas"] == 2
    assert [t["tema"] for t in dis["temas"]] == [t for t, _ in lector.discurso_leido.temas][
        :TOPE_TEMAS_INFORMATIVO
    ]
    assert len(dis["citas"]) == TOPE_CITAS_INFORMATIVO and dis["citas_mas"] == 1


def test_f_la_fecha_de_una_nota_se_rotula_y_cuenta_los_dias() -> None:
    lector = LectorInformativo()
    v = _armar(lector).datos["visitas"]
    primera = lector.visitas_leidas.visitas[0]
    assert v["total"] == len(lector.visitas_leidas.visitas)
    assert v["ultima"] == {
        "fecha": primera.fecha.isoformat(),
        "fecha_es_publicacion": True,
        "dias": (HOY - primera.fecha).days,
    }
    assert v["con_fecha_de_nota"] == 1
    assert len(v["recientes"]) == TOPE_VISITAS_INFORMATIVO and v["recientes_mas"] == 2
    assert v["recientes"][0]["fecha_es_publicacion"] is True


def test_g_lleva_la_marca_de_uso_interno() -> None:
    d = _armar().datos
    assert d["encabezado"]["marca"] == marca("Campaña A", HOY)


def test_h_sin_encuestas_se_exporta_en_veda() -> None:
    veda = Ajustes(fecha_jornada=HOY + timedelta(days=1), dias_veda=3, pesos=AJUSTES.pesos)
    c = _armar(ajustes=veda)
    assert c.con_encuestas is False and "encuesta" not in json.dumps(c.datos["prioridad"])
