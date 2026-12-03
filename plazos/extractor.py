"""Extracción de datos de notificaciones con la API de Claude."""
from __future__ import annotations

import base64
import os
from pathlib import Path

import anthropic

from .computo import Regla
from .modelos import DocumentoExtraido

MODELO_DEFAULT = "claude-sonnet-5-5"

INSTRUCCIONES = """Eres un asistente de un despacho de abogados en México especializado en materia fiscal y administrativa.
Vas a leer un documento (notificación, oficio, resolución, acuerdo o sentencia) y registrar sus datos con la herramienta `registrar_documento`.

Reglas:
- NO calcules vencimientos. Solo extrae fechas tal como aparecen; el sistema calcula los plazos.
- La fecha de notificación es la del acta/constancia/acuse de notificación, no la fecha de emisión del documento. Si no aparece, déjala en null.
- Escribe las fechas en formato AAAA-MM-DD.
- Si el documento se notificó por buzón tributario, registra por separado la fecha de envío del aviso y la fecha de apertura del acuse, si aparecen.
- En `plazos_aplicables` usa solo claves de la lista de abajo. Incluye todas las vías que procedan contra el acto (p. ej. contra una resolución determinante del SAT proceden recurso_revocacion y juicio_nulidad_ordinario como alternativas). Si ninguna aplica, deja la lista vacía.
- Si el documento otorga expresamente un plazo (p. ej. un requerimiento para exhibir documentación), regístralo en plazo_expreso_dias y plazo_expreso_texto.
- Si algo es ambiguo o ilegible, dilo en `observaciones` y baja la `confianza`. Nunca inventes datos.

Reglas de plazo disponibles:
{reglas}
"""


def _texto_reglas(reglas: dict[str, Regla]) -> str:
    return "\n".join(f"- {r.clave}: {r.descripcion} ({r.fundamento})" for r in reglas.values())


class Extractor:
    def __init__(self, reglas: dict[str, Regla], modelo: str | None = None):
        self.cliente = anthropic.Anthropic()  # usa ANTHROPIC_API_KEY del entorno
        self.modelo = modelo or os.getenv("CLAUDE_MODEL", MODELO_DEFAULT)
        self.instrucciones = INSTRUCCIONES.format(reglas=_texto_reglas(reglas))
        self.herramienta = {
            "name": "registrar_documento",
            "description": "Registra los datos extraídos del documento.",
            "input_schema": DocumentoExtraido.model_json_schema(),
        }

    def extraer(self, pdf: Path) -> DocumentoExtraido:
        datos = base64.standard_b64encode(Path(pdf).read_bytes()).decode("ascii")
        resp = self.cliente.messages.create(
            model=self.modelo,
            max_tokens=4096,
            system=self.instrucciones,
            tools=[self.herramienta],
            tool_choice={"type": "tool", "name": "registrar_documento"},
            messages=[{
                "role": "user",
                "content": [
                    {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": datos}},
                    {"type": "text", "text": f"Archivo: {Path(pdf).name}. Registra sus datos."},
                ],
            }],
        )
        for bloque in resp.content:
            if bloque.type == "tool_use":
                return DocumentoExtraido.model_validate(bloque.input)
        raise RuntimeError("Claude no devolvió datos estructurados.")
