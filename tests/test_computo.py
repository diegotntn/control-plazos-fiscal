from datetime import date
from pathlib import Path

import pytest

from plazos.calendario import cargar_calendarios, festivos_cff
from plazos.computo import calcular, cargar_reglas
from plazos.modelos import DocumentoExtraido

CONFIG = Path(__file__).resolve().parents[1] / "config"


@pytest.fixture(scope="module")
def cals():
    return cargar_calendarios(CONFIG / "calendarios.yaml")


@pytest.fixture(scope="module")
def reglas():
    return cargar_reglas(CONFIG / "reglas.yaml")


def doc(**kw):
    base = dict(tipo_documento="x", autoridad_emisora="x", calendario_emisor="SAT",
                medio_notificacion="personal", resumen="", confianza="alta")
    base.update(kw)
    return DocumentoExtraido(**base)


def test_festivos_cff_2026():
    f = festivos_cff(2026)
    assert date(2026, 2, 2) in f      # 1er lunes de febrero
    assert date(2026, 3, 16) in f     # 3er lunes de marzo
    assert date(2026, 11, 16) in f    # 3er lunes de noviembre
    assert date(2026, 5, 5) in f
    assert date(2026, 12, 1) not in f  # no es año de transmisión
    assert date(2030, 12, 1) in festivos_cff(2030)


def test_buzon_con_vacaciones_sat(cals, reglas):
    """Aviso jueves 9-jul-2026, no se abre, plazo de 20 días con vacaciones 20-31 jul.
    Notificación al 4º día hábil (15-jul), surte efectos 16-jul, vence 27-ago-2026."""
    d = doc(medio_notificacion="buzon_tributario", fecha_aviso_buzon=date(2026, 7, 9),
            fecha_apertura_buzon=date(2026, 7, 20), plazo_expreso_dias=20)
    (v,) = calcular(d, reglas, cals)
    assert v.fecha_notificacion == date(2026, 7, 15)
    assert v.surte_efectos == date(2026, 7, 16)
    assert v.vencimiento == date(2026, 8, 27)


def test_buzon_sin_apertura_usa_aviso_y_marca(cals, reglas):
    d = doc(medio_notificacion="buzon_tributario", fecha_aviso_buzon=date(2026, 7, 9), plazo_expreso_dias=20)
    (v,) = calcular(d, reglas, cals)
    assert v.fecha_notificacion == date(2026, 7, 9)
    assert v.revisar


def test_nulidad_cruza_vacaciones_tfja(cals, reglas):
    """Resolución del SAT notificada el 2-nov-2026; la demanda se cuenta con calendario TFJA."""
    d = doc(fecha_notificacion=date(2026, 11, 2), plazos_aplicables=["juicio_nulidad_ordinario"])
    (v,) = calcular(d, reglas, cals)
    assert v.surte_efectos == date(2026, 11, 3)
    # 30 días hábiles TFJA desde el 4-nov: excluye 16-nov, 14-31 dic y 1-ene-2027
    assert v.vencimiento == date(2027, 1, 6)
    assert v.revisar  # pasa del calendario TFJA confirmado


def test_revocacion_sencilla(cals, reglas):
    d = doc(fecha_notificacion=date(2026, 9, 1), plazos_aplicables=["recurso_revocacion"])
    (v,) = calcular(d, reglas, cals)
    assert v.surte_efectos == date(2026, 9, 2)
    # 30 hábiles SAT desde 3-sep, excluye 16-sep → 15-oct
    assert v.vencimiento == date(2026, 10, 15)


def test_sin_fecha_marca_revisar(cals, reglas):
    d = doc(plazos_aplicables=["recurso_revocacion"])
    (v,) = calcular(d, reglas, cals)
    assert v.vencimiento is None and v.revisar


def test_regla_desconocida(cals, reglas):
    d = doc(fecha_notificacion=date(2026, 9, 1), plazos_aplicables=["no_existe"])
    (v,) = calcular(d, reglas, cals)
    assert v.revisar and v.vencimiento is None
