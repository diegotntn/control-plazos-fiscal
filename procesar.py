"""Control de plazos procesales — materia fiscal y administrativa.

Uso:
    python procesar.py                      Procesa los PDF de la carpeta entrada/
    python procesar.py --sin-mover          Igual, pero deja los PDF en entrada/
    python procesar.py calcular --notificacion 2026-11-20 --regla juicio_nulidad_ordinario --emisor SAT
                                            Calcula un vencimiento a mano, sin PDF ni API
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from plazos.calendario import cargar_calendarios
from plazos.computo import calcular, cargar_reglas
from plazos.excel import (SUFIJO_ERROR, ExcelIncompatible, agregar, agregar_error, cerrar_error,
                          ids_existentes, validar)
from plazos.modelos import DocumentoExtraido

RAIZ = Path(__file__).resolve().parent
CONFIG = RAIZ / "config"


def _utf8():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _hash(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()[:12]


def _resumir_error(e: Exception) -> str:
    lineas = [l.strip() for l in str(e).splitlines()
              if l.strip() and not l.strip().startswith("For further information")]
    return f"{type(e).__name__}: " + " | ".join(lineas)[:500]


def cmd_procesar(args) -> int:
    from plazos.extractor import Extractor

    reglas = cargar_reglas(CONFIG / "reglas.yaml")
    cals = cargar_calendarios(CONFIG / "calendarios.yaml")
    entrada, procesados, excel = Path(args.entrada), Path(args.procesados), Path(args.excel)
    entrada.mkdir(exist_ok=True)
    procesados.mkdir(exist_ok=True)

    pdfs = sorted(p for p in entrada.iterdir() if p.suffix.lower() == ".pdf")
    if not pdfs:
        print(f"No hay PDF en {entrada}.")
        return 0

    try:
        validar(excel)
    except ExcelIncompatible as e:
        print(f"ERROR: {e}")
        print("No se procesó ningún PDF. Corrige el Excel y vuelve a correr.")
        return 1

    vistos = {i.rsplit("-", 1)[0] for i in ids_existentes(excel) if not i.endswith(f"-{SUFIJO_ERROR}")}
    extractor = Extractor(reglas)
    errores = 0

    for pdf in pdfs:
        id_doc = _hash(pdf)
        if id_doc in vistos:
            print(f"= {pdf.name}: ya estaba en el Excel, se omite.")
            continue
        print(f"> {pdf.name} ...", end=" ", flush=True)
        try:
            doc = extractor.extraer(pdf)
            venc = calcular(doc, reglas, cals)
            agregar(excel, pdf.name, id_doc, doc, venc)
            cerrar_error(excel, id_doc)
        except PermissionError:
            print(f"\n  ERROR: no se pudo escribir {excel.name}. ¿Está abierto en Excel? Ciérralo y vuelve a correr.")
            return 1
        except Exception as e:  # noqa: BLE001
            errores += 1
            mensaje = _resumir_error(e)
            print(f"ERROR: {mensaje}")
            try:
                if agregar_error(excel, pdf.name, id_doc, mensaje):
                    print("  Se registró en el Excel para revisión. El PDF se queda en entrada/ y se reintentará en la próxima corrida.")
                else:
                    print("  (Ya estaba registrado en el Excel; se reintentará en la próxima corrida.)")
            except PermissionError:
                print(f"\n  ERROR: no se pudo escribir {excel.name}. ¿Está abierto en Excel? Ciérralo y vuelve a correr.")
                return 1
            continue

        (procesados / f"{pdf.stem}.json").write_text(
            doc.model_dump_json(indent=2), encoding="utf-8"
        )
        if not args.sin_mover:
            destino = procesados / pdf.name
            if destino.exists():
                destino = procesados / f"{pdf.stem}_{id_doc}{pdf.suffix}"
            shutil.move(str(pdf), destino)

        for v in venc:
            fecha = v.vencimiento.strftime("%d/%m/%Y") if v.vencimiento else "SIN FECHA"
            marca = "  [REVISAR]" if v.revisar else ""
            print(f"\n    {fecha}  {v.actuacion}{marca}", end="")
        print()

    print(f"\nListo. Vencimientos en: {excel}" + (f"  ({errores} con error)" if errores else ""))
    return 1 if errores else 0


def cmd_calcular(args) -> int:
    reglas = cargar_reglas(CONFIG / "reglas.yaml")
    cals = cargar_calendarios(CONFIG / "calendarios.yaml")
    buzon = args.aviso_buzon is not None
    doc = DocumentoExtraido(
        tipo_documento="Cálculo manual",
        autoridad_emisora=args.emisor,
        calendario_emisor=args.emisor,
        medio_notificacion="buzon_tributario" if buzon else "personal",
        fecha_notificacion=date.fromisoformat(args.notificacion) if args.notificacion else None,
        fecha_aviso_buzon=date.fromisoformat(args.aviso_buzon) if buzon else None,
        fecha_apertura_buzon=date.fromisoformat(args.apertura_buzon) if args.apertura_buzon else None,
        plazos_aplicables=[args.regla] if args.regla else [],
        plazo_expreso_dias=args.dias,
        resumen="",
        confianza="alta",
    )
    for v in calcular(doc, reglas, cals):
        print(f"Actuación:         {v.actuacion}")
        print(f"Fundamento:        {v.fundamento}  ({v.dias} días hábiles, calendario {v.calendario})")
        print(f"Notificación:      {v.fecha_notificacion}")
        print(f"Surte efectos:     {v.surte_efectos}")
        if v.vencimiento:
            dia = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][v.vencimiento.weekday()]
            print(f"VENCIMIENTO:       {dia} {v.vencimiento:%d/%m/%Y}")
        else:
            print("VENCIMIENTO:       sin fecha")
        for m in v.motivos:
            print(f"  ! {m}")
        print()
    return 0


def main() -> int:
    _utf8()
    load_dotenv(RAIZ / ".env")
    p = argparse.ArgumentParser(description="Control de plazos procesales (fiscal / administrativo)")
    p.add_argument("--entrada", default=str(RAIZ / "entrada"))
    p.add_argument("--procesados", default=str(RAIZ / "procesados"))
    p.add_argument("--excel", default=str(RAIZ / "vencimientos.xlsx"))
    p.add_argument("--sin-mover", action="store_true", help="No mover los PDF a procesados/")
    sub = p.add_subparsers(dest="comando")

    c = sub.add_parser("calcular", help="Calcular un vencimiento a mano")
    c.add_argument("--notificacion", help="Fecha de notificación AAAA-MM-DD")
    c.add_argument("--aviso-buzon", help="Buzón tributario: fecha de envío del aviso AAAA-MM-DD")
    c.add_argument("--apertura-buzon", help="Buzón tributario: fecha de apertura AAAA-MM-DD")
    c.add_argument("--regla", help="Clave de la regla (ver config/reglas.yaml)")
    c.add_argument("--dias", type=int, help="Plazo expreso en días hábiles (en lugar de --regla)")
    c.add_argument("--emisor", default="SAT", choices=["SAT", "TFJA", "PJF"],
                   help="Calendario de quien notificó (para el surtimiento de efectos)")

    args = p.parse_args()
    if args.comando == "calcular":
        return cmd_calcular(args)
    return cmd_procesar(args)


if __name__ == "__main__":
    sys.exit(main())
