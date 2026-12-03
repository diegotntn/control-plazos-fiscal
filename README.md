# Control de plazos — materia fiscal y administrativa

Lee los PDF de notificaciones, oficios y acuerdos (SAT, TFJA, PJF), extrae con Claude
las fechas y el tipo de actuación, **calcula el vencimiento con reglas fijas en Python**
(el modelo nunca calcula fechas) y lo agrega a `vencimientos.xlsx`.

```
PDF en entrada/ ──► Claude extrae datos ──► Python calcula vencimiento ──► vencimientos.xlsx
                                                                        └► procesados/ (PDF + JSON)
```

## Instalación (Windows, una sola vez)

```bat
cd C:\Users\diego\proyectos_despacho\control_plazos
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Abre `.env` y pon tu `ANTHROPIC_API_KEY` (se obtiene en console.anthropic.com).

Comprueba que el cómputo funciona:

```bat
python -m pytest
```

## Uso diario

1. Copia los PDF a la carpeta `entrada\`.
2. Ejecuta:
   ```bat
   .venv\Scripts\activate
   python procesar.py
   ```
3. Abre `vencimientos.xlsx`.

Cada PDF procesado se mueve a `procesados\` junto con un `.json` con lo que Claude extrajo
(sirve de bitácora y para auditar). Si vuelves a meter el mismo PDF, no se duplica.
Usa `--sin-mover` si prefieres dejar los PDF en `entrada\`.

**Cierra el Excel antes de correr el script**; si está abierto, Windows no deja escribirlo.

### Calcular un plazo a mano (sin PDF ni API)

```bat
python procesar.py calcular --notificacion 2026-11-20 --regla juicio_nulidad_ordinario --emisor SAT
python procesar.py calcular --aviso-buzon 2026-11-26 --apertura-buzon 2026-11-27 --regla recurso_revocacion
python procesar.py calcular --notificacion 2026-11-30 --emisor TFJA --dias 5
```

## El Excel

| Color | Significado |
|---|---|
| Rojo | Vence en 3 días naturales o menos (o ya venció) |
| Amarillo | Vence en 7 días naturales o menos |
| Gris | Estatus "Presentado" o "No aplica" |

- **Revisar = Sí** significa que el renglón necesita revisión humana. La columna *Motivos de revisión* dice por qué:
  fecha de notificación no encontrada, buzón sin fecha de apertura, confianza media/baja, regla sin validar,
  o cómputo que entra a un periodo cuyo calendario aún no está confirmado.
- Cuando un documento admite varias vías (p. ej. revocación **o** nulidad), sale un renglón por cada una.
- Las columnas *Estatus* y *Responsable* son para que el despacho las llene.

## Cómo calcula

1. **Notificación.** Toma la fecha del acta/acuse. En buzón tributario (art. 134 fr. I CFF) usa la fecha de
   apertura o, si no se abrió en 3 días hábiles, el cuarto día hábil tras el aviso. Si el PDF no trae la fecha de
   apertura, calcula con la fecha del aviso (el supuesto más temprano) y lo marca para revisión.
2. **Surte efectos** el día hábil siguiente (art. 135 CFF / art. 70 LFPCA), según el calendario de quien notificó.
3. **Plazo.** Cuenta los días hábiles desde el día siguiente, con el calendario de la autoridad ante la que se
   promueve (p. ej. una resolución del SAT se notifica con calendario SAT, pero la demanda de nulidad se cuenta
   con calendario TFJA).

## Mantenimiento — importante

**`config/calendarios.yaml`**: días inhábiles por autoridad. Hay que actualizarlo cuando se publiquen:
- 2º periodo vacacional del SAT de 2026 (pendiente al 2-dic-2026) y los días inhábiles del SAT de 2027 (RMF 2027).
- Calendario 2027 del TFJA (acuerdo de la Sala Superior, enero 2027).
- Calendario del PJF/OAJ (la carga actual es parcial).

Después de agregarlos, mueve `confirmado_hasta`. Solo agrega días **confirmados en fuente oficial**: si falta un día
inhábil, el vencimiento sale antes de lo real (seguro); si se agrega uno que en realidad es hábil, sale después (peligroso).

**`config/reglas.yaml`**: plazos por tipo de actuación. Las reglas con `verificado: false` (revocación,
ampliación de revocación, reclamación, alegatos, arts. 46 y 48 CFF) deben cotejarse contra la ley vigente
—incluida la reforma a la LFPCA publicada en el DOF el 9-jun-2026— antes de cambiarlas a `true`.
Puedes agregar reglas nuevas con el mismo formato.

## Límites

- Herramienta de apoyo: **todo vencimiento debe confirmarlo un abogado**, en especial los marcados "Revisar".
- Claude lee PDF de hasta 100 páginas; para expedientes largos, separa la notificación.
- Los PDF se envían a la API de Anthropic. Bajo los términos comerciales de la API no se usan para entrenar
  modelos; si el despacho necesita retención cero, se solicita a Anthropic.
