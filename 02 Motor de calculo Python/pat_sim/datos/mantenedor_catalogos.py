# Título: Edición de los catálogos cat_ por el docente, en la copia local SQLite y en Supabase
"""Edición de las 34 tablas de catálogo (prefijo cat_) que lee pat_sim/datos/catalogos.py, para la pantalla Mantenedor.

Flujo de un guardado (guardar):

1. Las filas vigentes de la sesión (filas_actuales) son el punto de partida; el editor devuelve la tabla completa o un filtro de ella.
2. desde_editor pasa los textos del editor al tipo de cada columna (números con coma decimal, JSON, listas y el «valor» de las tablas de
   parámetros, que se guarda en tipo_valor, valor_num y valor_texto con su tipo exacto de Python).
3. validar revisa la tabla completa (tipos, nulos, tipo_valor y claves primarias repetidas) y, en las filas nuevas o cambiadas, las
   reglas de 05_catalogos.sql (listas de valores, rangos, patrones), los rangos mínimo y máximo de cada parámetro, la fuente, las llaves
   foráneas hacia las demás tablas y el dibujo SVG. Una fila que otra tabla usa no se puede quitar.
4. Con sesión de la nube (cliente de la cuenta docente) se escribe en Supabase y la RLS decide; después se sincroniza la tabla, el
   espejo queda con la versión nueva y la sesión del docente pasa a esa versión. Sin nube se escribe la copia local SQLite: la tabla
   queda con cambios_locales = 1 y una versión local negativa, así la nube manda al conectarse (decisión D2, con respaldo CSV que hace
   catalogos.escribir_espejo) y la caché de catalogo() arma la estructura nueva con una clave propia.

La caché del proceso no se vacía para las demás sesiones: cada una sigue con la versión que fijó hasta «Actualizar catálogos»
(decisión D3). La sesión que guarda pasa de inmediato a la versión nueva, que es la que leen el cálculo y las pantallas.

migrar_parametros_antiguos retira la tabla antigua parametros_catalogo de bd.py (decisión D5). Esa tabla era una copia de los
params_base del código que precargar reescribía en cada inicio, así que nunca guardó una edición del docente: si difiere del código
se respalda en CSV y se elimina. Las ediciones del docente de la versión anterior del Mantenedor están en catalogo_equipos:
ediciones_antiguas las lista y pasar_ediciones_antiguas las copia a cat_equipo_parametro cuando el docente lo pide.
"""
from __future__ import annotations

import csv
import io
import json
import math
import numbers
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping, MutableMapping, Sequence

from . import catalogos as CAT
from . import catalogos_carga as CC
from . import catalogos_esquema as E

TABLA_ANTIGUA = "parametros_catalogo"
TABLA_EQUIPO_PARAMETRO = "cat_equipo_parametro"
COLUMNA_VALOR = "valor"
COLUMNAS_VALOR = ("tipo_valor", "valor_num", "valor_texto")
TIPOS_VALOR = ("float", "int", "bool", "texto", "nulo")
CATEGORIAS_PARAMETRO = ("Agrozzi", "Derivado", "Supuesto", "Literatura", "Fabricante", "Oficial", "Usuario", "Tabla", "Internet")
MAX_ERRORES = 12
CON_FUENTE = ("cat_costo_referencia", "cat_tamano_comercial", "cat_calidad_variable", "cat_layout_familia")

NOMBRES = {
    "cat_fuente": "Fuentes bibliográficas", "cat_cita": "Citas de los catálogos de plantas", "cat_grupo_funcion": "Grupos de función",
    "cat_funcion_proceso": "Funciones de proceso", "cat_iso_categoria": "Categorías de la ISO 10628",
    "cat_norma_letra": "Letras código de las normas", "cat_layout_familia": "Familias de dimensiones del layout",
    "cat_simbolo": "Símbolos ISO 10628 e ISA-5.1", "cat_isa_senal": "Señales ISA-5.1", "cat_isa_pista": "Pistas del validador ISA",
    "cat_lazo_tipico": "Lazos de control típicos", "cat_lazo_miembro": "Instrumentos de los lazos típicos",
    "cat_costo_referencia": "Costos de referencia", "cat_equipo": "Tipos de equipo",
    "cat_equipo_parametro": "Parámetros por defecto de los equipos", "cat_equipo_referencia": "Equipos reales de referencia",
    "cat_tamano_comercial": "Tamaños comerciales", "cat_diametro_nominal": "Diámetros nominales",
    "cat_factor_costo": "Factores de costo", "cat_internacion_pais": "Internación por país",
    "cat_parametro_global": "Parámetros económicos y de energía", "cat_tipo_demanda": "Tipos de demanda",
    "cat_tipo_planta": "Tipos de planta", "cat_operacion_tipo": "Operaciones de cada tipo de planta",
    "cat_compatibilidad": "Compatibilidad entre planta y demanda", "cat_modelo_planta": "Modelos de planta de tomate y agar",
    "cat_tamano_planta": "Tamaños de planta", "cat_estado_material": "Estados del material",
    "cat_precedencia": "Precedencia entre equipos", "cat_perfil_demanda": "Perfiles de demanda",
    "cat_distribucion_llegada": "Distribuciones de la llegada", "cat_desafio": "Desafíos",
    "cat_calidad_variable": "Variables de calidad", "cat_parametro_defecto": "Parámetros de partida de escenarios y modelos",
}
FILTROS = {
    "cat_cita": "ambito", "cat_norma_letra": "norma", "cat_simbolo": "norma", "cat_lazo_miembro": "variable", "cat_equipo": "rubro",
    "cat_equipo_parametro": "tipo", "cat_equipo_referencia": "tipo", "cat_tamano_comercial": "tipo", "cat_factor_costo": "metodo",
    "cat_parametro_global": "grupo", "cat_operacion_tipo": "planta_id", "cat_compatibilidad": "planta_id",
    "cat_modelo_planta": "familia", "cat_tamano_planta": "familia", "cat_estado_material": "rubro", "cat_precedencia": "rubro",
    "cat_calidad_variable": "rubro", "cat_parametro_defecto": "dueno",
}

# Reglas de las filas nuevas o cambiadas, las mismas restricciones check de supabase/05_catalogos.sql (una prueba las compara).
# Formas: «col:en=a|b», «col:>0», «col:>=0», «col:<=24», «col:entre=1,99», «col:patron=…», «col:no_vacio», «col:objeto»,
# «col:arreglo» y «a<=b» (las dos columnas). Un valor nulo no se revisa: la obligación de valor la revisa catalogos_carga.normalizar.
REGLAS = {
    "cat_fuente": ("clave:no_vacio",),
    "cat_cita": ("ambito:en=plantas_tomate|plantas_agar|plantas_genericas|calculadoras",),
    "cat_iso_categoria": ("numero:entre=1,99",),
    "cat_norma_letra": ("norma:en=ISO 10628 equipo|ISO 10628 valvula|ISA-5.1 primera letra|ISA-5.1 letra sucesiva|ISA-5.1 modificador",
                        "letra:patron=^[A-Z]$"),
    "cat_layout_familia": ("referencia:>0", "largo_m:>0", "ancho_m:>0", "alto_m:>0", "exp_largo:>=0", "exp_ancho:>=0", "exp_alto:>=0"),
    "cat_simbolo": ("norma:en=ISO 10628|ISA-5.1|ISO-ISOMETRICO", "parametros:objeto"),
    "cat_isa_pista": ("numero:>0",),
    "cat_lazo_tipico": ("letra:patron=^[A-Z]$",),
    "cat_lazo_miembro": ("orden:>=1", "etiqueta:patron=^[A-Z]{2,4}$"),
    "cat_costo_referencia": ("tamano_ref:>0", "costo_ref_usd:>=0", "anio:entre=1900,2100", "rango_min<=rango_max"),
    "cat_equipo_parametro": ("categoria:en=" + "|".join(CATEGORIAS_PARAMETRO), "minimo<=maximo"),
    "cat_equipo_referencia": ("punto:en=minimo|medio|maximo|adicional", "precio_usd:>=0", "mtbf_h:>0", "mttr_h:>=0"),
    "cat_tamano_comercial": ("capacidad:>0", "mtbf_h:>0", "mttr_h:>=0", "precio_usd:>=0"),
    "cat_diametro_nominal": ("dn_mm:>0",),
    "cat_factor_costo": ("metodo:en=lang|hand|turton_bm|desglose_ptw|om|metodos|aace_clase",),
    "cat_parametro_global": ("grupo:en=economia|energia|internacion|mantenedor", "minimo<=maximo"),
    "cat_tipo_demanda": ("logica:en=agricola|mercado|mixta",),
    "cat_tipo_planta": ("servicios:objeto",),
    "cat_operacion_tipo": ("orden:>=1",),
    "cat_compatibilidad": ("nivel:en=0|1|2",),
    "cat_modelo_planta": ("familia:en=tomate|agar", "parametros:objeto"),
    "cat_tamano_planta": ("familia:en=tomate|agar", "cantidad:>0", "dias:entre=1,366", "horas_dia:>0", "horas_dia:<=24"),
    "cat_perfil_demanda": ("logica:en=agricola|mercado|mixta",),
    "cat_desafio": ("demanda:objeto", "precios:arreglo"),
    "cat_calidad_variable": ("rubro:en=tomate|biomasa|enplus|agar", "sd:>=0", "decimales:entre=0,6", "lo<=hi"),
    "cat_parametro_defecto": ("ambito:en=escenario|perfil_demanda|distribucion_llegada|temporada|dinamico|rango_curso|holgura_capacidad|"
                              "criterio_operacion|sintesis", "paso:>0", "minimo<=maximo"),
}
_SVG_PROHIBIDO = (re.compile(r"<\s*script", re.I), re.compile(r"\bon[a-z]+\s*=", re.I), re.compile(r"javascript\s*:", re.I),
                  re.compile(r"<\s*foreignobject", re.I), re.compile(r"<\s*iframe", re.I),
                  re.compile(r"(xlink:)?href\s*=\s*(?![\"']?\s*#)", re.I))


@dataclass
class Cambios:
    """Diferencias entre las filas vigentes y las editadas: filas nuevas, filas cambiadas y claves primarias quitadas."""
    nuevas: list = field(default_factory=list)
    cambiadas: list = field(default_factory=list)
    quitadas: list = field(default_factory=list)

    def vacios(self) -> bool:
        """True si no hay nada que guardar."""
        return not (self.nuevas or self.cambiadas or self.quitadas)

    def texto(self) -> str:
        """Resumen corto, por ejemplo «2 filas cambiadas y 1 nueva»."""
        partes = [(len(self.cambiadas), "cambiada", "cambiadas"), (len(self.nuevas), "nueva", "nuevas"),
                  (len(self.quitadas), "quitada", "quitadas")]
        p = [f"{n} {'fila ' if i == 0 else ''}{uno if n == 1 else varios}" for i, (n, uno, varios) in enumerate(x for x in partes if x[0])]
        return ", ".join(p[:-1]) + (" y " if len(p) > 1 else "") + p[-1] if p else "sin cambios"


@dataclass
class Resultado:
    """Resultado de un guardado: tabla, destino (local o nube), cambios, versión con que quedó la sesión, errores y aviso."""
    tabla: str
    destino: str = ""
    cambios: Cambios = field(default_factory=Cambios)
    version: int | None = None
    errores: list = field(default_factory=list)
    aviso: str = ""

    @property
    def ok(self) -> bool:
        """True si se guardó (o no había nada que guardar) sin errores."""
        return not self.errores


def tablas_editables() -> tuple[str, ...]:
    """Las 34 tablas de catálogo que el docente puede editar, en el orden de la especificación."""
    return CAT.tablas()


def nombre_tabla(tabla: str) -> str:
    """Nombre para mostrar de una tabla de catálogo, con la tabla entre paréntesis."""
    return f"{NOMBRES.get(tabla, tabla)} ({tabla})"


def tiene_valor(tabla: str) -> bool:
    """True si la tabla guarda valores tipados (tipo_valor, valor_num y valor_texto), que el editor muestra en una columna «valor»."""
    return set(COLUMNAS_VALOR) <= set(E.nombres(tabla))


def columnas_editor(tabla: str) -> list[str]:
    """Columnas del editor: las de datos de la tabla, con «valor» en lugar de valor_num y valor_texto."""
    cols = list(E.nombres(tabla))
    if tiene_valor(tabla):
        i = cols.index("valor_num")
        cols = [c for c in cols if c not in ("valor_num", "valor_texto")]
        cols.insert(i, COLUMNA_VALOR)
    return cols


def _ahora() -> str:
    """Fecha y hora UTC en ISO 8601, como las del espejo."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def texto_numero(x: float) -> str:
    """Número con coma decimal y sin perder precisión (repr), sin «,0» final en los enteros: 0.85 da «0,85» y 450000.0 da «450000»."""
    t = repr(float(x))
    if "e" in t or "inf" in t or "nan" in t:
        return t.replace(".", ",")
    return t[:-2] if t.endswith(".0") else t.replace(".", ",")


def leer_numero(texto) -> float:
    """Número de un texto con coma decimal o punto de miles («1.234,5», «0,85», «1.500»); ValueError si no es un número finito."""
    if isinstance(texto, numbers.Real) and not isinstance(texto, bool):
        x = float(texto)
    else:
        t = str(texto).strip().replace(" ", "")
        if "," in t:
            t = t.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
            t = t.replace(".", "")
        x = float(t)
    if not math.isfinite(x):
        raise ValueError(f"«{texto}» no es un número finito")
    return x


def texto_valor(tipo_valor: str, valor_num, valor_texto) -> str:
    """Texto de la columna «valor» del editor según tipo_valor: número con coma, «sí» o «no», el texto o vacío."""
    if tipo_valor == "texto":
        return valor_texto or ""
    if tipo_valor == "nulo" or valor_num is None:
        return ""
    if tipo_valor == "bool":
        return "sí" if valor_num else "no"
    return str(int(valor_num)) if tipo_valor == "int" else texto_numero(valor_num)


def leer_valor(tipo_valor: str, texto) -> tuple[float | None, str | None]:
    """(valor_num, valor_texto) del texto de la columna «valor» según tipo_valor; ValueError si no corresponde."""
    t = "" if texto is None else (texto if isinstance(texto, str) else str(texto))
    if tipo_valor == "texto":
        return None, t
    if tipo_valor == "nulo":
        if t.strip():
            raise ValueError("un valor de tipo nulo debe quedar vacío")
        return None, None
    if not t.strip():
        raise ValueError(f"falta el valor (tipo {tipo_valor})")
    if tipo_valor == "bool":
        b = t.strip().lower()
        if b not in ("sí", "si", "no", "verdadero", "falso", "true", "false", "1", "0"):
            raise ValueError(f"«{t}» no es sí ni no")
        return (1.0 if b in ("sí", "si", "verdadero", "true", "1") else 0.0), None
    x = leer_numero(texto)
    if tipo_valor == "int" and not float(x).is_integer():
        raise ValueError(f"«{t}» no es un número entero")
    return x, None


def _texto_celda(c: E.Columna, v):
    """Valor de una columna para el editor: JSON y listas como texto JSON; lo demás igual."""
    if c.tipo in ("json", "lista") and v is not None:
        return json.dumps(v, ensure_ascii=False)
    return v


def a_editor(tabla: str, filas: Sequence[Mapping]) -> list[dict]:
    """Filas normalizadas como las muestra el editor: JSON como texto y, en las tablas de parámetros, la columna «valor»."""
    cols = E.columnas(tabla, con_registro=False)
    salida = []
    for f in filas:
        d = {c.nombre: _texto_celda(c, f.get(c.nombre)) for c in cols}
        if tiene_valor(tabla):
            d[COLUMNA_VALOR] = texto_valor(f["tipo_valor"], f["valor_num"], f["valor_texto"])
            d.pop("valor_num"); d.pop("valor_texto")
        salida.append({k: d[k] for k in columnas_editor(tabla)})
    return salida


def _vacio(v) -> bool:
    """None, texto vacío o NaN (las celdas vacías del editor)."""
    return v is None or (isinstance(v, float) and v != v) or (isinstance(v, str) and not v.strip())


def _celda(c: E.Columna, v):
    """Valor de una celda del editor con el tipo de Python de su columna; ValueError si no se puede convertir."""
    if _vacio(v):
        if c.tipo == "texto" and c.obligatoria:
            return "" if v is None or (isinstance(v, float) and v != v) else v
        return {"json": None, "lista": [] if c.obligatoria else None}.get(c.tipo)
    if c.tipo == "real":
        return leer_numero(v)
    if c.tipo == "entero":
        x = leer_numero(v)
        if not x.is_integer():
            raise ValueError(f"{c.nombre}: «{v}» no es un número entero")
        return int(x)
    if c.tipo == "logico":
        return v if isinstance(v, bool) else str(v).strip().lower() in ("sí", "si", "verdadero", "true", "1")
    if c.tipo in ("json", "lista"):
        try:
            return json.loads(v) if isinstance(v, str) else v
        except json.JSONDecodeError as e:
            raise ValueError(f"{c.nombre}: no es un JSON válido ({e.msg})") from None
    return v if isinstance(v, str) or c.tipo != "texto" else str(v)


def _fila_desde_editor(tabla: str, r: Mapping) -> dict:
    """Fila de datos de una fila del editor; ValueError con la columna si una celda no se puede convertir."""
    fila = {}
    for c in E.columnas(tabla, con_registro=False):
        if c.nombre in ("valor_num", "valor_texto") and tiene_valor(tabla):
            continue
        fila[c.nombre] = _celda(c, r.get(c.nombre))
    if tiene_valor(tabla):
        tv = fila.get("tipo_valor") or "float"
        if tv not in TIPOS_VALOR:
            raise ValueError(f"tipo_valor «{tv}» no es {', '.join(TIPOS_VALOR)}")
        fila["tipo_valor"] = tv
        try:
            fila["valor_num"], fila["valor_texto"] = leer_valor(tv, r.get(COLUMNA_VALOR))
        except ValueError as e:
            raise ValueError(f"valor: {e}") from None
    return fila


def _ids_nuevos(tabla: str, filas: list[dict], anteriores: Sequence[Mapping]) -> None:
    """Da una id correlativa a las filas nuevas de las tablas con identidad generada (cat_equipo_referencia y cat_desafio)."""
    for c in (c for c in E.columnas(tabla, con_registro=False) if c.identidad):
        usadas = [int(f[c.nombre]) for f in list(anteriores) + filas if isinstance(f.get(c.nombre), numbers.Integral)]
        siguiente = max(usadas, default=0) + 1
        for f in filas:
            if f.get(c.nombre) is None:
                f[c.nombre] = siguiente
                siguiente += 1


def desde_editor(tabla: str, filas_editor: Sequence[Mapping], anteriores: Sequence[Mapping] = ()) -> tuple[list[dict], list[str]]:
    """Filas con el tipo de cada columna desde las filas del editor (las vacías se ignoran) y la lista de errores de conversión."""
    filas, errores = [], []
    for i, r in enumerate(filas_editor, 1):
        if all(_vacio(v) for v in r.values()):
            continue
        try:
            filas.append(_fila_desde_editor(tabla, r))
        except ValueError as e:
            errores.append(f"fila {i}: {e}")
    _ids_nuevos(tabla, filas, anteriores)
    return filas, errores


def filas_actuales(tabla: str, bd=None) -> tuple[list[dict], str, int | None]:
    """(filas, origen, versión) que usa ahora el cálculo: la lectura vigente de la sesión; sin ella, la copia local o el programa."""
    CAT._exigir_tabla(tabla)
    lectura = CAT.lectura_vigente(tabla)
    if lectura is None or not lectura.filas:
        lectura = CAT.leer(tabla, bd=bd, origen="local")
    return [dict(f) for f in lectura.filas], lectura.origen, lectura.version


def valores_filtro(tabla: str, filas: Sequence[Mapping]) -> list[str]:
    """Valores distintos de la columna de filtro de la tabla (por ejemplo el tipo de equipo), ordenados; vacía si no tiene filtro."""
    col = FILTROS.get(tabla)
    return sorted({str(f.get(col)) for f in filas if f.get(col) is not None}) if col else []


def filtrar(tabla: str, filas: Sequence[Mapping], valor: str | None) -> list[dict]:
    """Filas cuya columna de filtro vale «valor»; todas si la tabla no tiene filtro o el valor es None."""
    col = FILTROS.get(tabla)
    if not col or valor is None:
        return [dict(f) for f in filas]
    return [dict(f) for f in filas if str(f.get(col)) == str(valor)]


def unir_filtro(tabla: str, todas: Sequence[Mapping], editadas: Sequence[Mapping], valor: str | None) -> list[dict]:
    """La tabla completa después de editar solo las filas del filtro: las de fuera del filtro quedan iguales, en su lugar."""
    col = FILTROS.get(tabla)
    if not col or valor is None:
        return [dict(f) for f in editadas]
    fuera = [dict(f) for f in todas if str(f.get(col)) != str(valor)]
    return fuera + [dict(f) for f in editadas]


def diferencias(tabla: str, antes: Sequence[Mapping], despues: Sequence[Mapping]) -> Cambios:
    """Filas nuevas, cambiadas (mismo valor de clave primaria, otro contenido o tipo) y claves quitadas, comparadas por firma."""
    previas = {CC.clave(tabla, f): CC.firma(dict(f)) for f in antes}
    nuevas = {CC.clave(tabla, f) for f in despues}
    c = Cambios()
    for f in despues:
        k = CC.clave(tabla, f)
        if k not in previas:
            c.nuevas.append(dict(f))
        elif previas[k] != CC.firma(dict(f)):
            c.cambiadas.append(dict(f))
    c.quitadas = [k for k in previas if k not in nuevas]
    return c


def revisar_svg(svg: str) -> None:
    """ValueError si el dibujo SVG trae código o enlaces externos: <script>, atributos on…=, javascript:, <foreignObject>, <iframe>
    o href (también xlink:href) que no apunte a un elemento del mismo dibujo («#id»)."""
    texto = svg or ""
    for patron in _SVG_PROHIBIDO:
        m = patron.search(texto)
        if m:
            raise ValueError(f"El dibujo SVG no puede traer «{m.group(0).strip()}»: solo se aceptan figuras, sin código ni enlaces externos")


def _normalizadas(tabla: str, filas: Sequence[Mapping]) -> tuple[list[dict], list[str]]:
    """Filas normalizadas (catalogos_carga.normalizar), con tipo_valor coherente, y los errores de forma con su fila."""
    salida, errores = [], []
    for i, f in enumerate(filas, 1):
        try:
            n = CC.normalizar({c: f.get(c) for c in E.nombres(tabla)}, tabla)
            if tiene_valor(tabla):
                _revisar_tipo_valor(n)
            salida.append(n)
        except ValueError as e:
            errores.append(f"fila {i}: {e}")
    vistas: dict = {}
    for f in salida:
        k = CC.clave(tabla, f)
        if k in vistas:
            errores.append(f"clave repetida {_clave_txt(k)}")
        vistas[k] = True
    return salida, errores


def _revisar_tipo_valor(f: Mapping) -> None:
    """ValueError si tipo_valor, valor_num y valor_texto no son coherentes (mismas reglas que 05_catalogos.sql)."""
    tv, num, txt = f["tipo_valor"], f["valor_num"], f["valor_texto"]
    if tv not in TIPOS_VALOR:
        raise ValueError(f"tipo_valor «{tv}» no es {', '.join(TIPOS_VALOR)}")
    if tv in ("float", "int", "bool") and (num is None or txt is not None):
        raise ValueError(f"{f.get('clave', '')}: un valor {tv} necesita número y no texto")
    if (tv == "texto" and (num is not None or txt is None)) or (tv == "nulo" and (num is not None or txt is not None)):
        raise ValueError(f"{f.get('clave', '')}: valor incoherente con tipo_valor {tv}")
    if (tv == "int" and not float(num).is_integer()) or (tv == "bool" and num not in (0.0, 1.0)):
        raise ValueError(f"{f.get('clave', '')}: el valor no es un {tv}")


def _clave_txt(k: tuple) -> str:
    """Clave primaria para mostrar: «a / b»."""
    return " / ".join(str(x) for x in k)


def _cumple(regla: str, f: Mapping) -> str:
    """Texto del error si la fila no cumple la regla; vacío si la cumple o el valor es nulo."""
    if ":" not in regla:
        a, b = regla.split("<=")
        return "" if f.get(a) is None or f.get(b) is None or f[a] <= f[b] else f"{a} debe ser menor o igual que {b}"
    col, cond = regla.split(":", 1)
    v = f.get(col)
    if v is None:
        return ""
    if cond.startswith("en="):
        ops = cond[3:].split("|")
        return "" if str(v) in ops else f"{col} debe ser uno de {', '.join(ops)} (llegó «{v}»)"
    if cond.startswith("entre="):
        lo, hi = (float(x) for x in cond[6:].split(","))
        return "" if lo <= v <= hi else f"{col} debe estar entre {lo:g} y {hi:g}"
    if cond.startswith("patron="):
        return "" if re.fullmatch(cond[7:].strip("^$"), str(v)) else f"{col} no tiene la forma {cond[7:]}"
    if cond in ("objeto", "arreglo"):
        return "" if isinstance(v, dict if cond == "objeto" else list) else f"{col} debe ser un JSON {'{…}' if cond == 'objeto' else '[…]'}"
    if cond == "no_vacio":
        return "" if str(v).strip() else f"{col} no puede quedar vacío"
    op, lim = re.fullmatch(r"(>=|<=|>)(-?[\d.]+)", cond).groups()
    ok = {">": v > float(lim), ">=": v >= float(lim), "<=": v <= float(lim)}[op]
    return "" if ok else f"{col} debe ser {op} {lim}"


def _reglas_de_valor(tabla: str, f: Mapping) -> list[str]:
    """Reglas de las cifras: valor dentro de mínimo y máximo, y fuente o justificación en cada valor numérico de las tablas de
    parámetros y en cada fila de las tablas de CON_FUENTE (los textos y las listas no la exigen)."""
    errores = []
    if tiene_valor(tabla) and f["tipo_valor"] in ("float", "int") and {"minimo", "maximo"} <= set(f):
        lo, hi, v = f.get("minimo"), f.get("maximo"), f["valor_num"]
        if lo is not None and v < lo or hi is not None and v > hi:
            errores.append(f"el valor {texto_numero(v)} está fuera del rango "
                           f"[{'' if lo is None else texto_numero(lo)}; {'' if hi is None else texto_numero(hi)}]")
    cifra = f["tipo_valor"] in ("float", "int") if tiene_valor(tabla) else tabla in CON_FUENTE
    textos = [f.get(c) for c in ("fuente", "justificacion", "fuente_capacidad", "fuente_espec") if c in f]
    if cifra and textos and not any(str(t or "").strip() for t in textos):
        errores.append("falta la fuente (autor, año, página o tabla) o «Supuesto» con su justificación")
    return errores


def _destinos(tabla: str, bd, cache: dict) -> dict[str, set]:
    """Para cada llave foránea de la tabla, los valores que existen en la tabla de destino (filas vigentes)."""
    salida = {}
    for col, destino, col_d in E.llaves_foraneas(tabla):
        if destino not in cache:
            cache[destino] = filas_actuales(destino, bd)[0]
        salida[col] = {f[col_d] for f in cache[destino]}
    return salida


def _usos(tabla: str, claves: Sequence[tuple], bd, cache: dict) -> list[str]:
    """Errores de las claves quitadas que todavía usa otra tabla por una llave foránea."""
    errores = []
    if not claves:
        return errores
    for otra in E.tablas():
        for col, destino, col_d in E.llaves_foraneas(otra):
            if destino != tabla or len(E.clave_primaria(tabla)) != 1:
                continue
            if otra not in cache:
                cache[otra] = filas_actuales(otra, bd)[0]
            usadas = {f[col] for f in cache[otra] if f.get(col) is not None}
            for k in claves:
                if k[0] in usadas:
                    errores.append(f"{_clave_txt(k)} no se puede quitar: la usa {otra}.{col}")
    return errores


def validar(tabla: str, filas: Sequence[Mapping], antes: Sequence[Mapping] | None = None, bd=None,
            referencias: Mapping[str, Sequence[Mapping]] | None = None) -> tuple[list[dict], Cambios, list[str]]:
    """Normaliza y valida la tabla completa editada. Devuelve (filas normalizadas, cambios, errores).

    Toda la tabla: tipos, nulos, tipo_valor y claves primarias repetidas. Filas nuevas o cambiadas: reglas de 05_catalogos.sql, rango
    mínimo y máximo del valor, fuente, llaves foráneas y dibujo SVG. Claves quitadas: que ninguna otra tabla las use. referencias
    permite dar las filas de otras tablas (por ejemplo en las pruebas); si no, se leen las vigentes."""
    CAT._exigir_tabla(tabla)
    antes = filas_actuales(tabla, bd)[0] if antes is None else antes
    normal, errores = _normalizadas(tabla, filas)
    if errores:
        return normal, Cambios(), errores
    cambios = diferencias(tabla, antes, normal)
    cache = {t: list(v) for t, v in (referencias or {}).items()}
    cache[tabla] = normal
    destinos = _destinos(tabla, bd, cache)
    for f in cambios.nuevas + cambios.cambiadas:
        donde = _clave_txt(CC.clave(tabla, f))
        mal = [_cumple(r, f) for r in REGLAS.get(tabla, ())] + _reglas_de_valor(tabla, f)
        mal += [f"{col} «{f[col]}» no existe en la tabla de destino" for col, vals in destinos.items()
                if f.get(col) is not None and f[col] not in vals]
        if "svg" in f:
            try:
                revisar_svg(f["svg"])
            except ValueError as e:
                mal.append(str(e))
        errores += [f"{donde}: {m}" for m in mal if m]
    errores += _usos(tabla, cambios.quitadas, bd, cache)
    return normal, cambios, errores


def _version_local(con, tabla: str) -> tuple[int, str]:
    """(versión, origen) de la tabla en cat_version_local; (0, «codigo») si no tiene fila."""
    f = con.execute(f"select version, origen from {E.TABLA_VERSION_LOCAL} where catalogo = ?", (tabla,)).fetchone()
    return (int(f[0] or 0), str(f[1] or "codigo")) if f else (0, "codigo")


def escribir_local(bd, tabla: str, filas: Sequence[Mapping]) -> int:
    """Reescribe una tabla de la copia local SQLite con filas ya validadas y la marca con cambios locales. La versión local queda
    negativa y distinta de la anterior (−1, −2, …): cualquier versión de la nube es mayor, así al conectarse la nube manda
    (decisión D2), y la caché de catalogo() arma la estructura nueva con su propia clave. Devuelve la versión local nueva."""
    tipos = [(c.nombre, c.tipo) for c in E.columnas(tabla, con_registro=False)]
    nombres = [n for n, _t in tipos] + ["actualizado"]
    ahora = _ahora()
    with CAT._conectar(bd, escribir=True) as con:
        con.execute(E.ddl_sqlite(tabla))
        con.execute(E.DDL_VERSION_LOCAL)
        anterior, origen = _version_local(con, tabla)
        nueva = min(anterior, 0) - 1
        con.execute(f"delete from {tabla}")
        con.executemany(f"insert into {tabla} ({', '.join(nombres)}) values ({', '.join('?' * len(nombres))})",
                        [[CAT._a_sqlite(f[n], t) for n, t in tipos] + [ahora] for f in filas])
        con.execute(f"insert into {E.TABLA_VERSION_LOCAL} (catalogo, version, filas, huella, sincronizado, origen, cambios_locales) "
                    "values (?, ?, ?, ?, ?, ?, 1) on conflict (catalogo) do update set version = excluded.version, filas = excluded.filas, "
                    "huella = excluded.huella, sincronizado = excluded.sincronizado, cambios_locales = 1",
                    (tabla, nueva, len(filas), CC.huella([dict(f) for f in filas]), ahora, origen))
    return nueva


def _sin_identidad(tabla: str, f: Mapping) -> dict:
    """Fila para la nube sin las columnas de identidad generada (las pone Supabase)."""
    ident = {c.nombre for c in E.columnas(tabla) if c.identidad}
    return {k: v for k, v in f.items() if k not in ident}


def _ejecutor(ejecutar: Callable | None) -> Callable:
    """Función que ejecuta una consulta de supabase-py: la de la sesión (renueva el token y traduce errores) o una directa."""
    return ejecutar or (lambda fn: getattr(fn(), "data", None))


def escribir_nube(cliente, tabla: str, cambios: Cambios, ejecutar: Callable | None = None) -> None:
    """Escribe en Supabase solo las filas nuevas y cambiadas (upsert por la clave primaria; en las tablas con identidad, update por id
    e insert sin id) y quita las claves quitadas. La RLS de 06_catalogos_rls.sql exige el rol docente; el disparador sube la versión."""
    run = _ejecutor(ejecutar)
    pk = E.clave_primaria(tabla)
    ident = [c.nombre for c in E.columnas(tabla) if c.identidad]
    if ident:
        for f in cambios.cambiadas:
            run(lambda f=f: cliente.table(tabla).update(_sin_identidad(tabla, f)).eq(ident[0], f[ident[0]]).execute())
        if cambios.nuevas:
            run(lambda: cliente.table(tabla).insert([_sin_identidad(tabla, f) for f in cambios.nuevas]).execute())
    elif cambios.nuevas or cambios.cambiadas:
        filas = [dict(f) for f in cambios.nuevas + cambios.cambiadas]
        run(lambda: cliente.table(tabla).upsert(filas, on_conflict=",".join(pk)).execute())
    for k in cambios.quitadas:
        def quitar(k=k):
            """Borra en Supabase la fila con la clave primaria k."""
            q = cliente.table(tabla).delete()
            for c, v in zip(pk, k):
                q = q.eq(c, v)
            return q.execute()
        run(quitar)


def _version_de_nube(cliente, tabla: str) -> int:
    """Versión de la tabla en catalogo_version de Supabase (0 si la tabla no está cargada)."""
    return int(CAT.versiones_nube(cliente).get(tabla) or 0)


def refrescar(tabla: str, *, bd=None, cliente=None, estado: MutableMapping | None = None) -> CAT.Lectura:
    """Vuelve a leer la tabla después de guardar (desde Supabase con cliente; si no, desde la copia local) y deja la sesión del docente
    en la versión nueva. Las demás sesiones siguen con su versión hasta «Actualizar catálogos» (decisión D3)."""
    if cliente is not None:
        lectura = CAT.sincronizar(cliente, bd, [tabla])[tabla]
    else:
        lectura = CAT.leer(tabla, bd=bd, origen="local")
    if estado is not None:
        versiones = CAT.versiones_sesion(estado)
        if versiones is not None:
            versiones[tabla] = int(lectura.version or 0)
            CAT.fijar_sesion(estado, versiones)
    return lectura


def _exigir_nube_al_dia(cliente, tabla: str, version_sesion: int | None) -> None:
    """ValueError si la tabla no está cargada en Supabase o si la sesión no usa la versión que hoy tiene la nube (otro docente la
    cambió, o la sesión partió con la copia local o con los valores del programa)."""
    v = _version_de_nube(cliente, tabla)
    if v < 1:
        raise ValueError(f"{tabla} todavía no está cargada en Supabase: cargue primero el catálogo con su archivo 07 en el SQL Editor")
    if int(version_sesion or 0) != v:
        leida = f"la versión {version_sesion}" if int(version_sesion or 0) > 0 else "la copia local o los valores del programa"
        raise ValueError(f"{tabla} está en la versión {v} de Supabase y esta sesión usa {leida}: presione «Actualizar catálogos» y vuelva "
                         "a hacer el cambio")


def guardar(tabla: str, filas: Sequence[Mapping], *, bd=None, cliente=None, ejecutar: Callable | None = None,
            estado: MutableMapping | None = None, antes: Sequence[Mapping] | None = None) -> Resultado:
    """Guarda la tabla completa editada por el docente: valida, escribe en Supabase (con cliente de la cuenta docente) o en la copia
    local SQLite (sin nube) y deja la sesión en la versión nueva para que el cálculo tome lo editado. Nunca lanza por un dato malo:
    los errores quedan en el Resultado y no se escribe nada."""
    actuales, _origen, version = filas_actuales(tabla, bd)
    antes = actuales if antes is None else antes
    filas = [dict(f) for f in filas]
    _ids_nuevos(tabla, filas, antes)
    normal, cambios, errores = validar(tabla, filas, antes, bd)
    r = Resultado(tabla, "nube" if cliente is not None else "local", cambios, version)
    if errores:
        r.errores = errores[:MAX_ERRORES] + ([f"y {len(errores) - MAX_ERRORES} errores más"] if len(errores) > MAX_ERRORES else [])
        return r
    if cambios.vacios():
        r.aviso = "No hay cambios que guardar"
        return r
    try:
        if cliente is not None:
            _exigir_nube_al_dia(cliente, tabla, version)
            escribir_nube(cliente, tabla, cambios, ejecutar)
        else:
            escribir_local(bd, tabla, normal)
    except (ValueError, CAT.ErrorCatalogo, sqlite3.Error, OSError, PermissionError) as e:
        r.errores = [str(e)]
        return r
    except Exception as e:
        r.errores = [f"La nube no aceptó el cambio ({type(e).__name__}: {str(e)[:160]})"]
        return r
    lectura = refrescar(tabla, bd=bd, cliente=cliente, estado=estado)
    r.version, r.aviso = lectura.version, lectura.aviso
    return r


def ediciones_locales(bd=None) -> dict[str, int]:
    """Tablas de la copia local con cambios del docente que todavía no están en la nube, con su versión local."""
    try:
        with CAT._conectar(bd) as con:
            if not CAT._existe(con, E.TABLA_VERSION_LOCAL):
                return {}
            return {str(t): int(v) for t, v in con.execute(
                f"select catalogo, version from {E.TABLA_VERSION_LOCAL} where cambios_locales = 1 order by catalogo")}
    except (sqlite3.Error, OSError):
        return {}


def csv_de(tabla: str, filas: Sequence[Mapping]) -> str:
    """Las filas de la tabla en CSV (separador punto y coma, columnas del editor), para descargar antes o después de editar."""
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";")
    cols = columnas_editor(tabla)
    w.writerow(cols)
    for f in a_editor(tabla, filas):
        w.writerow(["" if f[c] is None else f[c] for c in cols])
    return salida.getvalue()


def _existe_tabla(con, tabla: str) -> bool:
    """True si la tabla existe en la base SQLite."""
    return con.execute("select 1 from sqlite_master where type = 'table' and name = ?", (tabla,)).fetchone() is not None


def _carpeta_respaldo(bd) -> Path:
    """Carpeta de los respaldos CSV: la misma que usa catalogos.py para las ediciones locales reemplazadas por la nube."""
    return CAT._carpeta_respaldo(bd)


def _respaldar_csv(bd, nombre: str, encabezado: Sequence[str], filas: Sequence[Sequence]) -> Path:
    """Escribe un CSV (UTF-8 con BOM, punto y coma) en la carpeta de respaldos y devuelve su ruta."""
    carpeta = _carpeta_respaldo(bd)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{nombre}_{_ahora().replace(':', '')}.csv"
    with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(list(encabezado))
        w.writerows([list(x) for x in filas])
    return ruta


def _codigo_parametros() -> dict[tuple, dict]:
    """Filas de cat_equipo_parametro del programa por (tipo, clave)."""
    return {(f["tipo"], f["clave"]): f for f in CC.filas(TABLA_EQUIPO_PARAMETRO)}


def _valor_antiguo(texto):
    """Valor de la columna valor_defecto (JSON) de parametros_catalogo; el texto mismo si no es JSON."""
    try:
        return None if texto is None else json.loads(texto)
    except (TypeError, ValueError):
        return texto


def _difiere(fila_codigo: Mapping, valor, otros: Mapping) -> bool:
    """True si el valor (con su tipo) o algún texto o límite de un parámetro antiguo no es el del programa."""
    try:
        tv, num, txt = CC.parametro_tipado(valor)
    except ValueError:
        return True
    if (tv, num, txt) != (fila_codigo["tipo_valor"], fila_codigo["valor_num"], fila_codigo["valor_texto"]):
        return True
    return any(k in otros and (otros[k] if otros[k] is not None else None) != fila_codigo[k]
               for k in ("nombre", "unidad", "categoria", "fuente", "justificacion", "minimo", "maximo"))


def migrar_parametros_antiguos(bd) -> dict:
    """Retira la tabla antigua parametros_catalogo (decisión D5). Era la copia de los params_base del código que precargar reescribía en
    cada inicio, sin ediciones del docente; las filas que difieren del programa se respaldan en CSV y la tabla se elimina. Idempotente:
    sin la tabla no hace nada. Devuelve {retirada, filas, distintas, respaldo}."""
    out = dict(retirada=False, filas=0, distintas=0, respaldo="")
    with CAT._conectar(bd, escribir=True) as con:
        if not _existe_tabla(con, TABLA_ANTIGUA):
            return out
        cols = [r[1] for r in con.execute(f"pragma table_info({TABLA_ANTIGUA})")]
        filas = [tuple(r) for r in con.execute(f"select * from {TABLA_ANTIGUA}")]
        codigo = _codigo_parametros()
        distintas = []
        for r in filas:
            d = dict(zip(cols, r))
            fc = codigo.get((d.get("tipo_equipo"), d.get("clave")))
            if fc is None or _difiere(fc, _valor_antiguo(d.get("valor_defecto")), d):
                distintas.append(r)
        if distintas:
            out["respaldo"] = str(_respaldar_csv(bd, TABLA_ANTIGUA, cols, distintas))
        con.execute(f"drop table {TABLA_ANTIGUA}")
    out.update(retirada=True, filas=len(filas), distintas=len(distintas))
    return out


def ediciones_antiguas(bd) -> list[dict]:
    """Parámetros que el docente cambió con la versión anterior del Mantenedor (tabla catalogo_equipos) y que no son los del programa:
    tipo, clave, nombre, valor antiguo, valor del programa, fuente y justificación. Vacía si no hay tabla o no hay cambios."""
    try:
        with CAT._conectar(bd) as con:
            if not _existe_tabla(con, "catalogo_equipos"):
                return []
            filas = list(con.execute("select tipo, parametros_json from catalogo_equipos order by tipo"))
    except (sqlite3.Error, OSError):
        return []
    codigo = _codigo_parametros()
    salida = []
    for tipo, texto in filas:
        for p in json.loads(texto or "[]"):
            fc = codigo.get((tipo, p.get("clave")))
            if fc is not None and _difiere(fc, p.get("valor"), {k: p[k] for k in ("unidad", "categoria", "fuente", "justificacion") if k in p}):
                salida.append(dict(tipo=tipo, clave=p["clave"], nombre=fc["nombre"], valor=p.get("valor"),
                                   valor_programa=CC.valor_de(fc["tipo_valor"], fc["valor_num"], fc["valor_texto"]),
                                   unidad=p.get("unidad", fc["unidad"]), categoria=p.get("categoria") or fc["categoria"],
                                   fuente=p.get("fuente", ""), justificacion=p.get("justificacion", "")))
    return salida


def _fila_de_edicion(fc: Mapping, e: Mapping) -> dict:
    """Fila de cat_equipo_parametro con el valor, la unidad, la categoría, la fuente y la justificación de una edición antigua."""
    tv, num, txt = CC.parametro_tipado(e["valor"])
    categoria = e["categoria"] if e["categoria"] in CATEGORIAS_PARAMETRO else "Usuario"
    return dict(fc, tipo_valor=tv, valor_num=num, valor_texto=txt, unidad=e["unidad"] or fc["unidad"], categoria=categoria,
                fuente=e["fuente"] or fc["fuente"], justificacion=e["justificacion"] or fc["justificacion"])


def pasar_ediciones_antiguas(bd, *, cliente=None, ejecutar: Callable | None = None, estado: MutableMapping | None = None) -> Resultado:
    """Copia a cat_equipo_parametro (nube o copia local, como guardar) las ediciones de ediciones_antiguas. Si se guardaron, deja esos
    parámetros de catalogo_equipos con el valor del programa, para que aplicar_defectos no los vuelva a aplicar."""
    ediciones = ediciones_antiguas(bd)
    if not ediciones:
        return Resultado(TABLA_EQUIPO_PARAMETRO, aviso="No hay ediciones antiguas que pasar")
    actuales = filas_actuales(TABLA_EQUIPO_PARAMETRO, bd)[0]
    codigo = _codigo_parametros()
    por_clave = {(e["tipo"], e["clave"]): e for e in ediciones}
    nuevas = [_fila_de_edicion(f, por_clave[(f["tipo"], f["clave"])]) if (f["tipo"], f["clave"]) in por_clave else f for f in actuales]
    faltan = [k for k in por_clave if k not in {(f["tipo"], f["clave"]) for f in actuales}]
    nuevas += [_fila_de_edicion(codigo[k], por_clave[k]) for k in faltan]
    r = guardar(TABLA_EQUIPO_PARAMETRO, nuevas, bd=bd, cliente=cliente, ejecutar=ejecutar, estado=estado, antes=actuales)
    if r.ok:
        _restituir_antiguas(bd, por_clave, codigo)
    return r


def _restituir_antiguas(bd, por_clave: Mapping[tuple, Mapping], codigo: Mapping[tuple, Mapping]) -> None:
    """Deja en catalogo_equipos el valor del programa de los parámetros que ya se pasaron a cat_equipo_parametro."""
    with CAT._conectar(bd, escribir=True) as con:
        for tipo in sorted({t for t, _k in por_clave}):
            f = con.execute("select parametros_json from catalogo_equipos where tipo = ?", (tipo,)).fetchone()
            ps = json.loads(f[0] or "[]") if f else []
            for p in ps:
                fc = codigo.get((tipo, p.get("clave")))
                if (tipo, p.get("clave")) in por_clave and fc is not None:
                    p.update(valor=CC.valor_de(fc["tipo_valor"], fc["valor_num"], fc["valor_texto"]), unidad=fc["unidad"],
                             categoria=fc["categoria"], fuente=fc["fuente"], justificacion=fc["justificacion"])
            con.execute("update catalogo_equipos set parametros_json = ? where tipo = ?", (json.dumps(ps, ensure_ascii=False), tipo))
