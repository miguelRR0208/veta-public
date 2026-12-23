"""La operación de migración HabilitarRLS genera la seguridad por fila activa, forzada y con política."""

from veta.plataforma.adaptadores.orm.seguridad import POLITICA, HabilitarRLS, sql_habilitar


def test_sql_activa_fuerza_y_crea_politica() -> None:
    sentencias = sql_habilitar("campana.nota", "campana_id = ANY (campana.actuales())", "true")
    assert sentencias[0] == 'ALTER TABLE "campana"."nota" ENABLE ROW LEVEL SECURITY;'
    assert sentencias[1] == 'ALTER TABLE "campana"."nota" FORCE ROW LEVEL SECURITY;'
    assert sentencias[2].startswith(f'CREATE POLICY {POLITICA} ON "campana"."nota" USING (')
    assert sentencias[2].endswith("WITH CHECK (true);")


def test_condicion_por_defecto_usa_campana_id_para_leer_y_escribir() -> None:
    op = HabilitarRLS("operacion.exportacion")
    assert op.usando == "campana_id = ANY (campana.actuales())"
    assert op.verificar == op.usando


def test_deconstruct_reproduce_la_operacion() -> None:
    op = HabilitarRLS("campana.campana", columna="id", usando="a", verificar="b")
    _, args, kwargs = op.deconstruct()
    copia = HabilitarRLS(*args, **kwargs)
    assert (copia.tabla, copia.columna, copia.usando, copia.verificar) == ("campana.campana", "id", "a", "b")
