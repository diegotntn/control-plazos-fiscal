"""Arreglo: textos con '=' o caracteres de control no rompen el Excel."""
import argparse
from datetime import date

import pytest
from openpyxl import load_workbook

import plazos.extractor
import procesar
from plazos.computo import Vencimiento
from plazos.excel import HOJA, LIMITE_CELDA, agregar, agregar_error, cerrar_error, mapa_columnas
from plazos.modelos import DocumentoExtraido

V = Vencimiento(actuacion="Exhibir documentación", fundamento="Plazo expreso", dias=15, calendario="SAT",
                fecha_notificacion=date(2026, 11, 25), surte_efectos=date(2026, 11, 26),
                vencimiento=date(2026, 12, 17))


def D(**kw):
    base = dict(tipo_documento="Requerimiento", autoridad_emisora="SAT", calendario_emisor="SAT",
                medio_notificacion="personal", resumen="x", confianza="alta")
    base.update(kw)
    return DocumentoExtraido(**base)


def _celda(ruta, fila, encabezado):
    ws = load_workbook(ruta)[HOJA]
    return ws.cell(row=fila, column=mapa_columnas(ws)[encabezado])


@pytest.mark.parametrize("texto", [
    "=== REQUERIMIENTO URGENTE ===",
    "=SUMA(A1:A9)",
    '=HYPERLINK("http://ejemplo.invalid","clic")',
    "+52 33 1234 5678",
    "-500-38-00",
    "@contribuyente",
])
def test_texto_nunca_se_guarda_como_formula(tmp_path, texto):
    xl = tmp_path / "v.xlsx"
    agregar(xl, "a.pdf", "id1", D(resumen=texto, contribuyente=texto, numero_oficio=texto), [V])
    for col in ("Resumen", "Contribuyente", "Oficio"):
        c = _celda(xl, 2, col)
        assert c.data_type == "s", col
        assert c.value == texto


def test_dias_restantes_sigue_siendo_formula(tmp_path):
    xl = tmp_path / "v.xlsx"
    agregar(xl, "a.pdf", "id1", D(), [V])
    c = _celda(xl, 2, "Días naturales restantes")
    assert c.data_type == "f" and c.value.startswith("=IF(")


def test_caracteres_de_control_se_limpian(tmp_path):
    xl = tmp_path / "v.xlsx"
    sucio = "Texto con\x0b tabulador vertical,\x01 control\x0c y salto\nnormal\tcon tab"
    agregar(xl, "a.pdf", "id1", D(resumen=sucio, contribuyente="ACME\x00 S.A."), [V])
    assert _celda(xl, 2, "Resumen").value == "Texto con  tabulador vertical,  control  y salto\nnormal\tcon tab"
    assert _celda(xl, 2, "Contribuyente").value == "ACME  S.A."


def test_error_con_caracteres_de_control(tmp_path):
    xl = tmp_path / "v.xlsx"
    assert agregar_error(xl, "a.pdf", "id1", "falló\x0b con\x01 basura")
    assert _celda(xl, 2, "Motivos de revisión").value == "falló  con  basura"
    assert cerrar_error(xl, "id1")
    assert "Resuelto" in _celda(xl, 2, "Motivos de revisión").value


def test_texto_demasiado_largo_se_recorta_con_aviso(tmp_path):
    xl = tmp_path / "v.xlsx"
    agregar(xl, "a.pdf", "id1", D(resumen="x" * 40_000, contribuyente="y" * LIMITE_CELDA), [V])
    resumen = _celda(xl, 2, "Resumen").value
    assert len(resumen) == LIMITE_CELDA and resumen.endswith("[…texto recortado]")
    assert _celda(xl, 2, "Contribuyente").value == "y" * LIMITE_CELDA  # justo en el límite: intacto


def test_documento_con_caracteres_raros_ya_no_va_a_error(tmp_path, monkeypatch):
    """Antes, un \\x0b en el texto mandaba el documento entero a ERROR y se reintentaba (y cobraba) cada corrida."""
    class ExtractorFalso:
        def __init__(self, reglas):
            pass

        def extraer(self, pdf):
            return D(resumen="Texto\x0b raro", observaciones="nota\x0c", fecha_notificacion=date(2026, 11, 25),
                     plazo_expreso_dias=15)

    monkeypatch.setattr(plazos.extractor, "Extractor", ExtractorFalso)
    (tmp_path / "entrada").mkdir()
    (tmp_path / "entrada" / "a.pdf").write_bytes(b"%PDF-1.4 a")
    args = argparse.Namespace(entrada=str(tmp_path / "entrada"), procesados=str(tmp_path / "procesados"),
                              excel=str(tmp_path / "v.xlsx"), sin_mover=False)
    assert procesar.cmd_procesar(args) == 0
    xl = tmp_path / "v.xlsx"
    assert _celda(xl, 2, "ID").value == f"{_celda(xl, 2, 'ID').value.split('-')[0]}-1"
    assert _celda(xl, 2, "Vencimiento").value.date() == date(2026, 12, 17)
    assert not (tmp_path / "entrada" / "a.pdf").exists()
