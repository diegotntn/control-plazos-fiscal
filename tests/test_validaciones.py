"""Arreglo: validación de plazos, fechas y reglas que devuelve el modelo."""
from datetime import date
from pathlib import Path

import pytest

from plazos.calendario import cargar_calendarios
from plazos.computo import calcular as _calcular, cargar_reglas
from plazos.modelos import DocumentoExtraido

CONFIG = Path(__file__).resolve().parents[1] / "config"
HOY = date(2026, 12, 3)
CALS = cargar_calendarios(CONFIG / "calendarios.yaml")
REGLAS = cargar_reglas(CONFIG / "reglas.yaml")


def calcular(**kw):
    base = dict(tipo_documento="x", autoridad_emisora="x", calendario_emisor="SAT",
                medio_notificacion="personal", resumen="x", confianza="alta")
    base.update(kw)
    return _calcular(DocumentoExtraido(**base), REGLAS, CALS, hoy=HOY)


def motivos(vs):
    return " | ".join(m for v in vs for m in v.motivos)


# ---------- plazos fuera de rango ----------

@pytest.mark.parametrize("dias", [-5, 0, 121, 100_000])
def test_plazo_expreso_fuera_de_rango_no_se_usa(dias):
    (v,) = calcular(fecha_notificacion=date(2026, 11, 25), plazo_expreso_dias=dias)
    assert v.vencimiento is None and v.revisar
    assert "fuera de lo razonable" in motivos([v])
    assert "no identificó ningún plazo" not in motivos([v])


@pytest.mark.parametrize("dias", [1, 120])
def test_plazo_expreso_en_los_limites_si_se_usa(dias):
    (v,) = calcular(fecha_notificacion=date(2026, 9, 1), plazo_expreso_dias=dias)
    assert v.vencimiento is not None and v.dias == dias


def test_plazo_invalido_no_impide_calcular_la_regla_legal():
    vs = calcular(fecha_notificacion=date(2026, 9, 1), plazo_expreso_dias=-5, plazos_aplicables=["recurso_revocacion"])
    assert len(vs) == 1
    assert vs[0].vencimiento == date(2026, 10, 15) and vs[0].dias == 30
    assert "fuera de lo razonable" in motivos(vs)


# ---------- fechas incoherentes ----------

def test_notificacion_anterior_a_emision():
    vs = calcular(fecha_emision=date(2026, 11, 20), fecha_notificacion=date(2026, 11, 2), plazo_expreso_dias=10)
    assert vs[0].revisar and "anterior a la de emisión" in motivos(vs)


def test_notificacion_en_el_futuro():
    vs = calcular(fecha_notificacion=date(2062, 11, 25), plazo_expreso_dias=10)
    assert vs[0].revisar and "posterior a hoy" in motivos(vs)


def test_notificacion_de_hace_mas_de_un_anio():
    vs = calcular(fecha_notificacion=date(2016, 11, 25), plazo_expreso_dias=10)
    assert vs[0].revisar and "más de un año" in motivos(vs)


def test_notificacion_en_sabado_se_marca_sin_cambiar_el_computo():
    vs = calcular(fecha_notificacion=date(2026, 11, 28), plazos_aplicables=["recurso_revocacion"])
    assert "día inhábil (sábado 28/11/2026)" in motivos(vs)
    assert vs[0].surte_efectos == date(2026, 11, 30)
    assert vs[0].vencimiento == date(2027, 1, 13)  # mismo resultado que antes del arreglo


def test_notificacion_en_festivo():
    vs = calcular(fecha_notificacion=date(2026, 11, 16), plazo_expreso_dias=10)
    assert "día inhábil (lunes 16/11/2026)" in motivos(vs)


def test_buzon_apertura_antes_del_aviso():
    vs = calcular(medio_notificacion="buzon_tributario", fecha_aviso_buzon=date(2026, 11, 20),
                  fecha_apertura_buzon=date(2026, 11, 3), plazo_expreso_dias=10)
    assert vs[0].revisar and "anterior a la del aviso" in motivos(vs)


def test_documento_normal_no_se_marca_de_mas():
    """Acuerdo del TFJA normal: fechas coherentes, día hábil, regla verificada → sin revisión."""
    vs = calcular(calendario_emisor="TFJA", fecha_emision=date(2026, 10, 9), fecha_notificacion=date(2026, 10, 20),
                  plazos_aplicables=["ampliacion_demanda"], plazo_expreso_dias=10)
    assert len(vs) == 1
    assert not vs[0].revisar, vs[0].motivos
    assert vs[0].vencimiento == date(2026, 11, 5)


# ---------- reglas repetidas o mal escritas ----------

def test_regla_repetida_un_solo_renglon():
    vs = calcular(fecha_notificacion=date(2026, 9, 1), plazos_aplicables=["recurso_revocacion", "recurso_revocacion"])
    assert len(vs) == 1


def test_regla_con_mayusculas_y_espacios():
    vs = calcular(fecha_notificacion=date(2026, 9, 1),
                  plazos_aplicables=["Recurso_Revocacion ", "juicio nulidad ordinario", "recurso_revocacion"])
    assert [v.dias for v in vs] == [30, 30]
    assert [v.fundamento for v in vs] == ["Art. 121 CFF", "Art. 13 fr. I inciso a) LFPCA"]


def test_regla_desconocida_conserva_el_texto_original():
    (v,) = calcular(fecha_notificacion=date(2026, 9, 1), plazos_aplicables=["Amparo Indirecto"])
    assert v.actuacion == "Regla desconocida: Amparo Indirecto" and v.revisar
