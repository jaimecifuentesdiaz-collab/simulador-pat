# Título: Tabla única de reemplazos de textos visibles
"""Tabla única de reemplazos de textos visibles.

La aplicación es una herramienta de diseño de plantas para estudiantes y docentes: sus textos visibles no remiten a un
informe, a una memoria ni a una persona en particular. Esta tabla la usan el código (los textos ya quedaron reescritos con
ella) y el script «03 Base de datos/limpiar_textos.py», que limpia los textos ya sembrados en una base existente,
para que el código y la base digan lo mismo.

REEMPLAZOS va en orden: primero las frases largas y después las genéricas. Cada reemplazo es idempotente (el texto nuevo
no contiene el antiguo), así que aplicar la tabla dos veces da el mismo resultado.
"""
from __future__ import annotations

import re

REF = "simulador didáctico de referencia"

REEMPLAZOS: list[tuple[str, str]] = [
    ("Hoja manuscrita del profesor Torres, 14-11-2026", "Disponibilidad del equipo"),
    ("La hoja del profesor (14-11-2026) define la fórmula A = 1 − ((1 − R) + t_MP) pero no da el valor",
     "La fórmula A = 1 − ((1 − R) + t_MP) no fija el valor de t_MP"),
    ("Disponibilidad del equipo dada por la opción (ficha o profesor)", "Disponibilidad del equipo dada por la opción (ficha o docente)"),
    ("Forma de la hoja del profesor (η máxima en el punto de diseño)", "Curva parabólica con η máxima en el punto de diseño"),
    ("C = C_inv + C_op + C_inef del profesor Torres", "C = C_inv + C_op + C_inef"),
    (", hoja del profesor Torres", ""),
    ("orden de magnitud del simulador del profesor", "orden de magnitud didáctico"),
    ("Orden de magnitud del simulador del profesor", "Orden de magnitud didáctico"),
    ("(Scorm_pellet_profesor.html, ", "(SCORM de pellet, "),
    ("de Scorm_pellet_profesor.html", "del simulador SCORM de pellet"),
    ("Scorm_pellet_profesor.html", "simulador SCORM de pellet"),
    ("en el profesor la causa especial", f"en el {REF} la causa especial"),
    ("El profesor usa 12,5 t", f"El {REF} usa 12,5 t"),
    ("El profesor parte con 65 t", f"El {REF} parte con 65 t"),
    ("El profesor limita la conformidad", f"El {REF} limita la conformidad"),
    ("el profesor revisa solo los puntos", f"el {REF} revisa solo los puntos"),
    ("qualityMean del profesor", f"qualityMean del {REF}"),
    ("el aporte del PAT al simulador del profesor", f"el aporte de esta aplicación al {REF}"),
    ("simulador del profesor", REF),
    ("Simulador del profesor", "Simulador didáctico de referencia"),
    ("clave del profesor del Mantenedor", "clave docente del Mantenedor"),
    ("Clave del profesor", "Clave del docente"),
    ("clave del profesor", "clave del docente"),
    ("Acceso de profesor:", "Acceso de docente:"),
    ("Opción del profesor", "Opción del docente"),
    ("El profesor puede editar", "El docente puede editar"),
    ("El profesor lo reemplaza", "El docente lo reemplaza"),
    ("el profesor lo ajusta", "el docente lo ajusta"),
    ("le indicó su profesor", "le indicó su docente"),
    ("función reservada al profesor:", "función reservada al docente:"),
    ("#### Profesor", "#### Docente"),
    ("El profesor Torres pidió (04-11-2026) llevar a la evaluación económica", "Lleva a la evaluación económica"),
    ("El profesor Torres pidió vistas de elevación del *layout* (04-11-2026); en ingeniería básica muestran si",
     "Las vistas de elevación del *layout* muestran, en ingeniería básica, si"),
    ("El profesor Torres pidió vistas isométricas interactivas del *layout* definido (04-11-2026): se ve",
     "Con las vistas isométricas interactivas del *layout* definido se ve"),
    ("El profesor Torres pidió un *layout* preliminar con *piping* y alimentaciones eléctricas (04-11-2026).",
     "El *layout* preliminar incluye *piping* y alimentaciones eléctricas."),
    ("El profesor Torres pidió un plano con dibujo profesional de ingeniería (13-11-2026):",
     "El plano sale con dibujo profesional de ingeniería:"),
        ("Capítulo 1 del PAT y escenarios/agrozzi.py: DIA 2025", "Planta basada en Agrozzi (escenarios/agrozzi.py): DIA 2025"),
    (" (Capítulo 1 del PAT y escenarios/agrozzi.py)", " (escenarios/agrozzi.py)"),
    ("La planta del PAT: Agrozzi en Teno, con las cifras del Capítulo 1.",
     "La planta de referencia: Agrozzi en Teno, con las cifras de Modelo Agrozzi v2."),
    ("El modelo del PAT: pasta hot break", "El modelo de referencia: pasta hot break"),
    ("Informe 1, Tabla 25", "Supuesto de partida del modelo de la planta basada en Agrozzi"),
    ("Modelo económico Agrozzi v1, hoja PARAMETROS", "Modelo económico de la planta basada en Agrozzi (v1), hoja PARAMETROS"),
    ("residuales del Capítulo 1", "residuales de la planta basada en Agrozzi"),
    ("30 °Brix del Capítulo 1", "30 °Brix de la planta basada en Agrozzi"),
    ("basada en Agrozzi del Capítulo 1", "basada en Agrozzi"),
    ("Línea base del Capítulo 1 (", "Línea base de la planta basada en Agrozzi ("),
    ("Línea de pasta de tomate del Capítulo 1 (", "Línea de pasta de tomate de la planta basada en Agrozzi ("),
    ("como en el Capítulo 1 y en Modelo Agrozzi v2", "como en Modelo Agrozzi v2"),
    ("Cifras del Capítulo 1: Modelo Agrozzi v2", "Cifras de la planta basada en Agrozzi: Modelo Agrozzi v2"),
    ("Modelo Agrozzi v2 (Capítulo 1).", "Modelo Agrozzi v2."),
    ("la planta base del Capítulo 1", "la planta base"),
    ("del balance de la propia planta (Capítulo 1)", "del balance de la propia planta"),
    ("(450.000 t en 76 días, Capítulo 1)", "(450.000 t en 76 días)"),
    (" (el mismo de los Capítulos 2 a 4)", ""),
    ("del modelo de los Capítulos 2 a 4", "del modelo económico de la planta basada en Agrozzi"),
    ("Las cuatro alternativas del Capítulo 3 con el balance actual", "Las cuatro alternativas de recuperación de calor con el balance actual"),
    ("Las mismas cuatro alternativas y el mismo método del Capítulo 3:", "Las cuatro alternativas y el método de comparación:"),
    ("(SII, Res. Ex. 43/2002), como en el Capítulo 4.", "(SII, Res. Ex. 43/2002)."),
    ("(Capítulo 4, sección 4.7.7, y Supuestos declarados)", "(Supuestos declarados)"),
    ("(Capítulo 4, sección 4.7.7)", "(Supuestos de sensibilidad)"),
    ("techo del rango de sensibilidad del Capítulo 4", "techo del rango de sensibilidad"),
    ("con U medio (Capítulo 4) y", "con U medio y"),
    ("Cada cifra del informe debe tener fuente y fecha", "Cada cifra de un informe técnico debe tener fuente y fecha"),
    ("como exige el informe del PAT:", "como exige un informe técnico:"),
    ("como exige el informe.", "como exige un informe técnico."),
    ("o con el PDF «estimación de costo de planta» del profesor", "o con una cotización"),
    ("o con el PDF del profesor", "o de una cotización"),
]


CODIGOS: list[tuple[str, str]] = [
    (r"\s*\(PAT \d{3}, punto \d de los comentarios del profesor\)", ""),
    (r"Modelo_[A-Z]{3}_Capitulos2a4_Agrozzi_v1\.xlsx", "Modelo económico Agrozzi v1"),
    (r"Modelo_[A-Z]{3}_Agrozzi_v2\.xlsx", "Modelo Agrozzi v2"),
    (r"Modelo_[A-Z]{3}_Agrozzi", "Modelo Agrozzi"),
    (r"en la carpeta [A-Z]{3}/Fuentes", "en las fuentes consultadas"),
    (r"\(pat_sim, PAT \d{3}(?: [a-z])?\)", "(pat_sim)"),
    (r"\s*\((?:PAT \d{3}(?: [a-z])?)(?:, [^)]{0,30})?\)", ""),
    (r"Supuesto del equipo T2\d \(PAT \d{3}\)", "Supuesto de ingeniería"),
    (r"Supuesto del equipo (?:T2\d|PAT \d{3}(?: [a-z])?)", "Supuesto de ingeniería"),
    (r"Supuesto de T2\d: ", "Supuesto: "),
    (r"Supuesto de T2\d\)", "Supuesto)"),
    (r"Asignación de T2\d \(Supuesto\)", "Asignación (Supuesto)"),
    (r"Supuesto PAT \d{3}(?: [a-z])?(?: \(\d\d-\d\d\))?", "Supuesto"),
    (r"supuesto didáctico de PAT \d{3}", "supuesto didáctico"),
    (r", PAT \d{3}(?=, )", ""),
    (r"antes de PAT \d{3}", "antes de la versión 2 de los proyectos"),
    (r"el aporte del PAT", "el aporte de esta aplicación"),
    (r"aporte del PAT", "aporte de esta aplicación"),
    (r"simulador del PAT", "simulador"),
    (r"equipo T2\d en motor/demanda\.py", "motor/demanda.py"),
    (r"\s*\(equipo T2\d\)", ""),
    (r"no revisado por el equipo T2\d", "no revisado por el equipo de diseño"),
]
_CODIGOS_RE = [(re.compile(a), b) for a, b in CODIGOS]


def quitar_codigos(texto):
    """Quita los códigos internos de las ventanas de trabajo de un texto visible."""
    if not isinstance(texto, str):
        return texto
    for rx, nuevo in _CODIGOS_RE:
        texto = rx.sub(nuevo, texto)
    return texto


def neutralizar(texto):
    """Aplica REEMPLAZOS en orden. Devuelve el mismo objeto si no es texto."""
    if not isinstance(texto, str):
        return texto
    for viejo, nuevo in REEMPLAZOS:
        if viejo in texto:
            texto = texto.replace(viejo, nuevo)
    return quitar_codigos(texto)


def _revisar_idempotencia() -> list[str]:
    """Reemplazos cuyo texto nuevo vuelve a contener un texto antiguo de la tabla (deben ser cero)."""
    malos = []
    for _v, nuevo in REEMPLAZOS:
        if neutralizar(nuevo) != nuevo:
            malos.append(nuevo)
    return malos
