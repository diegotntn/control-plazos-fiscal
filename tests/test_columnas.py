"""Arreglo: las columnas se ubican por encabezado, no por posición."""
import argparse
import random
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

import plazos.extractor
import procesar
from plazos.computo import Vencimiento
from plazos.excel import (COLUMNAS, HOJA, ExcelIncompatible, _formula_sin_fecha, agregar, agregar_error,
                          cerrar_error, ids_existentes, mapa_columnas)
from plazos.modelos import DocumentoExtraido

DOC = DocumentoExtraido(tipo_documento="Requerimiento", autoridad_emisora="SAT", calendario_emisor="SAT",
                        medio_notificacion="personal", numero_oficio="500-1", resumen="Resumen de prueba",
                        confianza="alta")
V = Vencimiento(actuacion="Exhibir documentación", fundamento="Plazo expreso", dias=15, calendario="SAT",
                fecha_notificacion=date(2026, 11, 25), surte_efectos=date(2026, 11, 26),
                vencimiento=date(2026, 12, 17))


def _por_encabezado(ruta, fila):
    ws = load_workbook(ruta)[HOJA]
    return {c.value: ws.cell(row=fila, column=c.column).value for c in ws[1] if c.value}


def _excel_reordenado(ruta, extra=("Notas Diego", "Cliente interno")):
    """Excel como lo dejaría un usuario: columnas en otro orden y columnas propias intercaladas."""
    nombres = [n for n, _ in COLUMNAS]
    random.Random(7).shuffle(nombres)
    nombres = [extra[0]] + nombres[:10] + [extra[1]] + nombres[10:]
    wb = Workbook()
    ws = wb.active
    ws.title = HOJA
    for i, n in enumerate(nombres, start=1):
        ws.cell(row=1, column=i, value=n)
    ws.cell(row=2, column=1, value="nota que no se debe perder")
    wb.save(ruta)
    return nombres


def test_columna_insertada_al_inicio(tmp_path):
    xl = tmp_path / "v.xlsx"
    agregar(xl, "a.pdf", "id1", DOC, [V])
    wb = load_workbook(xl)
    ws = wb[HOJA]
    ws.insert_cols(1)
    ws["A1"] = "Notas Diego"
    ws["A2"] = "llamar al cliente"
    wb.save(xl)

    agregar(xl, "b.pdf", "id2", DOC, [V])
    fila = _por_encabezado(xl, 3)
    assert fila["Notas Diego"] is None
    assert fila["Vencimiento"].date() == date(2026, 12, 17)
    assert fila["Estatus"] == "Pendiente"
    assert fila["Archivo"] == "b.pdf"
    assert fila["ID"] == "id2-1"
    assert fila["Días naturales restantes"] == '=IF(B3="","",B3-TODAY())'
    assert _por_encabezado(xl, 2)["Notas Diego"] == "llamar al cliente"
    assert ids_existentes(xl) == {"id1-1", "id2-1"}


def test_columnas_reordenadas_y_propias(tmp_path):
    xl = tmp_path / "v.xlsx"
    _excel_reordenado(xl)
    agregar(xl, "a.pdf", "id1", DOC, [V])
    agregar_error(xl, "malo.pdf", "id9", "falló")

    ok = _por_encabezado(xl, 3)
    assert ok["Vencimiento"].date() == date(2026, 12, 17)
    assert ok["Actuación"] == "Exhibir documentación"
    assert ok["Oficio"] == "500-1"
    assert ok["Resumen"] == "Resumen de prueba"
    assert ok["Notas Diego"] is None and ok["Cliente interno"] is None
    letra = get_column_letter(mapa_columnas(load_workbook(xl)[HOJA])["Vencimiento"])
    assert ok["Días naturales restantes"] == f'=IF({letra}3="","",{letra}3-TODAY())'

    err = _por_encabezado(xl, 4)
    assert err["ID"] == "id9-ERR" and err["Archivo"] == "malo.pdf" and err["Estatus"] == "Pendiente"
    assert cerrar_error(xl, "id9")
    assert _por_encabezado(xl, 4)["Estatus"] == "No aplica"
    assert _por_encabezado(xl, 2)["Notas Diego"] == "nota que no se debe perder"


def test_formato_naranja_usa_columnas_reales(tmp_path):
    xl = tmp_path / "v.xlsx"
    _excel_reordenado(xl)
    agregar(xl, "a.pdf", "id1", DOC, [V])
    agregar(xl, "b.pdf", "id2", DOC, [V])
    ws = load_workbook(xl)[HOJA]
    esperada = _formula_sin_fecha(mapa_columnas(ws))
    assert esperada != _formula_sin_fecha()  # las columnas sí cambiaron de lugar
    reglas = [r for cf in ws.conditional_formatting for r in cf.rules if esperada in (r.formula or [])]
    assert len(reglas) == 1


def test_encabezado_renombrado_da_error_claro(tmp_path):
    xl = tmp_path / "v.xlsx"
    agregar(xl, "a.pdf", "id1", DOC, [V])
    wb = load_workbook(xl)
    wb[HOJA]["A1"] = "Fecha límite"
    wb.save(xl)
    with pytest.raises(ExcelIncompatible, match="Vencimiento"):
        agregar(xl, "b.pdf", "id2", DOC, [V])


def _correr(tmp_path, monkeypatch):
    llamadas = []

    class ExtractorFalso:
        def __init__(self, reglas):
            pass

        def extraer(self, pdf):
            llamadas.append(pdf.name)
            raise AssertionError("no debió llamarse a la API")

    monkeypatch.setattr(plazos.extractor, "Extractor", ExtractorFalso)
    args = argparse.Namespace(entrada=str(tmp_path / "entrada"), procesados=str(tmp_path / "procesados"),
                              excel=str(tmp_path / "v.xlsx"), sin_mover=False)
    return procesar.cmd_procesar(args), llamadas


@pytest.mark.parametrize("sabotaje", ["encabezado", "hoja"])
def test_excel_incompatible_detiene_antes_de_gastar_api(tmp_path, monkeypatch, capsys, sabotaje):
    xl = tmp_path / "v.xlsx"
    agregar(xl, "a.pdf", "id1", DOC, [V])
    wb = load_workbook(xl)
    if sabotaje == "encabezado":
        wb[HOJA]["A1"] = "Fecha límite"
    else:
        wb[HOJA].title = "Plazos Diego"
    wb.save(xl)
    antes = xl.read_bytes()
    (tmp_path / "entrada").mkdir()
    (tmp_path / "entrada" / "b.pdf").write_bytes(b"%PDF-1.4 b")

    rc, llamadas = _correr(tmp_path, monkeypatch)

    salida = capsys.readouterr().out
    assert rc == 1
    assert llamadas == []                        # no se gastó API
    assert (tmp_path / "entrada" / "b.pdf").exists()
    assert xl.read_bytes() == antes              # el Excel no se tocó
    assert ("Vencimiento" in salida) if sabotaje == "encabezado" else ("Vencimientos" in salida)
