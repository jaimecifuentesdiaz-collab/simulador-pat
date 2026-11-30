# Título: Mantenedor de la base de datos
"""Mantenedor de la base de datos: simbología, catálogo de equipos, parámetros y desafíos.

El profesor Torres pidió (reunión del 04-11-2026, indicaciones 4 y 5) «una base de datos con un mantenedor que modifica cosas
(no puede tener cosas hardcodeadas)». Este módulo agrega cinco tablas a la misma SQLite de BaseDatos, sin editar bd.py:

- simbolos: norma, código, nombre, categoría, letra, dibujo SVG y parámetros de dibujo (ISO 10628 e ISA-5.1).
- catalogo_equipos: rubro, tipo, símbolo y parámetros por defecto de cada tipo de equipo, cada uno con su fuente.
- parametros: clave, valor, unidad, fuente y fecha (CEPCI, dólar, Henry Hub, precios de energía y de biomasa).
- desafios: título, enunciado, producto, rubro, demanda por período con su unidad, precios de venta, autor, fecha y activo.
- usuarios_rol: usuarios con rol y clave guardada solo como hash con sal (opcional).
- estados_material y precedencia: cadena ordenada de estados del material por rubro y, por tipo
  de equipo, qué estados acepta en su entrada de producto y qué estado entrega (motor/precedencia.py). La opción del profesor
  «Permitir conexiones libres» se guarda en parametros con la clave «conexiones_libres» (1 = libres).
- catalogo_comercial: tamaños comerciales discretos de
  cada tipo de equipo (modelo, capacidad nominal con su unidad, MTBF y MTTR, precio de referencia con año y dimensiones), cada
  cifra con su fuente o marcada Supuesto. La usa motor/seleccion.py para elegir un equipo más grande o varios en paralelo.

Sembrar copia a la base lo que hoy está escrito en catalogos/, simbolos/, motor/calculadoras.py y ui/comun.py, sin borrar
esos archivos (quedan como semilla), y crea dos desafíos de ejemplo. Es idempotente: solo agrega lo que falta y nunca pisa
lo que el profesor ya editó. obtener lee desde la base y, si la base no responde o no tiene la fila, usa la semilla.
"""
from __future__ import annotations
import ast, hashlib, json, math, os, sqlite3
from datetime import date, datetime
from pathlib import Path

from . import catalogos as _CAT, catalogos_adaptadores_etapa2 as _AD, catalogos_adaptadores_etapa3 as _AD3
from . import clave_docente as _CD
from .bd import BaseDatos, a_json
from .mantenedor_catalogos import revisar_svg

AQUI = Path(__file__).resolve().parent
COMUN_UI = AQUI.parents[2] / "04 Interfaz Streamlit" / "ui" / "comun.py"

NOMBRE_SECRETO = _CD.NOMBRE_SECRETO
CLAVE_GAS_IMPORTACION = "precio_gas_importacion"
CLAVE_GAS_CHILE = "precio_gas_industrial_chile"

ROLES = ("profesor", "estudiante")
TABLAS = ("simbolos", "catalogo_equipos", "parametros", "desafios", "usuarios_rol", "estados_material", "precedencia",
          "catalogo_comercial")
CLAVE_LIBRE = "conexiones_libres"

ESQUEMA_MANTENEDOR = """
CREATE TABLE IF NOT EXISTS simbolos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    norma TEXT NOT NULL,
    codigo TEXT NOT NULL,
    nombre TEXT NOT NULL DEFAULT '',
    categoria TEXT NOT NULL DEFAULT '',
    letra TEXT NOT NULL DEFAULT '',
    svg TEXT NOT NULL DEFAULT '',
    parametros_json TEXT NOT NULL DEFAULT '{}',
    fuente TEXT NOT NULL DEFAULT '',
    modificado TEXT NOT NULL,
    UNIQUE (norma, codigo)
);
CREATE TABLE IF NOT EXISTS catalogo_equipos (
    tipo TEXT PRIMARY KEY,
    rubro TEXT NOT NULL DEFAULT 'general',
    rubros_json TEXT NOT NULL DEFAULT '[]',
    nombre TEXT NOT NULL DEFAULT '',
    simbolo TEXT NOT NULL DEFAULT '',
    iso_categoria INTEGER,
    iso_letra TEXT NOT NULL DEFAULT '',
    parametros_json TEXT NOT NULL DEFAULT '[]',
    fuente TEXT NOT NULL DEFAULT '',
    modificado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS parametros (
    clave TEXT PRIMARY KEY,
    nombre TEXT NOT NULL DEFAULT '',
    valor REAL,
    unidad TEXT NOT NULL DEFAULT '',
    categoria TEXT NOT NULL DEFAULT '',
    fuente TEXT NOT NULL DEFAULT '',
    fecha TEXT NOT NULL DEFAULT '',
    modificado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS desafios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo TEXT NOT NULL UNIQUE,
    enunciado TEXT NOT NULL DEFAULT '',
    producto TEXT NOT NULL DEFAULT '',
    rubro TEXT NOT NULL DEFAULT 'general',
    demanda_json TEXT NOT NULL DEFAULT '{}',
    precios_json TEXT NOT NULL DEFAULT '[]',
    autor TEXT NOT NULL DEFAULT '',
    fecha TEXT NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1,
    modificado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usuarios_rol (
    usuario TEXT PRIMARY KEY,
    rol TEXT NOT NULL DEFAULT 'estudiante',
    clave_hash TEXT NOT NULL DEFAULT '',
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS estados_material (
    rubro TEXT NOT NULL,
    orden REAL NOT NULL DEFAULT 0,
    codigo TEXT NOT NULL,
    nombre TEXT NOT NULL DEFAULT '',
    etapa TEXT NOT NULL DEFAULT '',
    fuente TEXT NOT NULL DEFAULT '',
    modificado TEXT NOT NULL,
    PRIMARY KEY (rubro, codigo)
);
CREATE TABLE IF NOT EXISTS precedencia (
    rubro TEXT NOT NULL,
    tipo TEXT NOT NULL,
    acepta TEXT NOT NULL DEFAULT '',
    entrega TEXT NOT NULL DEFAULT '',
    opcional INTEGER NOT NULL DEFAULT 0,
    fuente TEXT NOT NULL DEFAULT '',
    modificado TEXT NOT NULL,
    PRIMARY KEY (rubro, tipo)
);
CREATE TABLE IF NOT EXISTS catalogo_comercial (
    tipo TEXT NOT NULL,
    modelo TEXT NOT NULL,
    magnitud TEXT NOT NULL DEFAULT '',
    capacidad REAL NOT NULL,
    unidad TEXT NOT NULL DEFAULT '',
    fuente_capacidad TEXT NOT NULL DEFAULT '',
    mtbf_h REAL,
    mttr_h REAL,
    fuente_confiabilidad TEXT NOT NULL DEFAULT '',
    precio_usd REAL,
    anio_precio INTEGER,
    fuente_precio TEXT NOT NULL DEFAULT '',
    largo_m REAL,
    ancho_m REAL,
    alto_m REAL,
    fuente_dimensiones TEXT NOT NULL DEFAULT '',
    categoria TEXT NOT NULL DEFAULT 'Supuesto',
    url TEXT NOT NULL DEFAULT '',
    modificado TEXT NOT NULL,
    PRIMARY KEY (tipo, modelo)
);
CREATE INDEX IF NOT EXISTS ix_simbolos_norma ON simbolos (norma, codigo);
CREATE INDEX IF NOT EXISTS ix_desafios_activo ON desafios (activo, titulo);
"""


def _ahora() -> str:
    """Fecha y hora actuales en formato ISO, con precisión de segundos."""
    return datetime.now().isoformat(timespec="seconds")


def _num(v):
    """Número finito o None (las celdas vacías del editor llegan como None, '' o NaN)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(str(v).replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _txt(v) -> str:
    """Texto sin espacios en los extremos; vacío si el valor es None o un número no finito."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return ""
    return str(v).strip()


def _constantes_comun() -> dict:
    """Constantes de ui/comun.py leídas como texto (ast), para no importar Streamlit desde el motor. {} si no está."""
    try:
        arbol = ast.parse(COMUN_UI.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return {}
    out = {}
    for n in arbol.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                out[n.targets[0].id] = ast.literal_eval(n.value)
            except (ValueError, SyntaxError, TypeError):
                pass
    return out


def semilla_parametros() -> list[dict]:
    """Parámetros económicos y de energía que hoy están fijos en motor/calculadoras.py y ui/comun.py, con su fuente y fecha."""
    from ..motor import calculadoras as K
    F = []
    F.append(dict(clave="cepci", nombre="Índice de costos de plantas químicas (CEPCI)", valor=K.CEPCI_ACTUAL, unidad="—",
                  categoria="Literatura", fuente=K.FUENTE_CEPCI, fecha="2024-03-25"))
    F.append(dict(clave="factor_red_sen", nombre="Factor de emisión del Sistema Eléctrico Nacional", valor=K.FACTOR_RED_SEN,
                  unidad="t CO2e/MWh", categoria="Oficial", fuente=K.FUENTE_FACTOR_RED, fecha="2024-01-11"))
    for tipo, f in K.LANG.items():
        F.append(dict(clave="lang_" + tipo.lower().replace(" y ", "_").replace(" ", "_").replace("ó", "o"),
                      nombre=f"Factor de Lang, planta de {tipo.lower()}", valor=f, unidad="—", categoria="Literatura",
                      fuente="Lang (1948), factor por tipo de planta (motor/calculadoras.py)", fecha="1948-01-01"))
    c = _constantes_comun()
    if "HENRY_HUB" in c:
        F.append(dict(clave="henry_hub", nombre="Precio del gas natural Henry Hub", valor=c["HENRY_HUB"], unidad="US$/MMBtu",
                      categoria="Oficial", fuente=c.get("FUENTE_HH", ""), fecha="2026-08-31"))
    if "DOLAR" in c:
        F.append(dict(clave="dolar", nombre="Dólar observado", valor=c["DOLAR"], unidad="$/US$", categoria="Oficial",
                      fuente=c.get("FUENTE_DOLAR", ""), fecha="2026-10-26"))
    for nombre, v in c.get("PMM", ()):
        clave = "pmm_" + nombre.lower().replace(" de ", "_").replace(" ", "_")
        F.append(dict(clave=clave, nombre=f"Precio medio de mercado de la electricidad, {nombre.lower()}", valor=v, unidad="$/kWh",
                      categoria="Oficial", fuente=c.get("FUENTE_PMM", ""), fecha="2026-08-07"))
    if "PRECIO_BIOMASA" in c:
        F.append(dict(clave="precio_biomasa", nombre="Astilla de pino con corteza puesta en planta, sin IVA", valor=c["PRECIO_BIOMASA"],
                      unidad="$/m³ estéreo", categoria="Oficial", fuente=c.get("FUENTE_BIOMASA", ""), fecha="2025-06-30"))
    F.append(dict(clave="tasa_descuento", nombre="Tasa de descuento de la evaluación económica", valor=0.10, unidad="fracción",
                  categoria="Supuesto", fuente="Supuesto: 10 % real anual, valor de partida del simulador (ui/comun.py); el docente lo ajusta según el proyecto",
                  fecha="2026-11-04"))
    F.append(dict(clave="anios_evaluacion", nombre="Horizonte de la evaluación económica", valor=20, unidad="años", categoria="Supuesto",
                  fuente="Supuesto: 20 años, valor de partida del simulador (ui/comun.py); el docente lo ajusta según la vida útil del proyecto",
                  fecha="2026-11-04"))
    F.append(dict(clave=CLAVE_GAS_IMPORTACION, nombre="Precio del gas natural de importación (FOB)", valor=round(6.89 / 1.037, 3),
                  unidad="US$/MMBtu", categoria="Oficial",
                  fuente="Modelo económico de la planta basada en Agrozzi (v1), hoja PARAMETROS: fob_mcf 6,89 US$/mcf dividido por mcf_mmbtu 1,037; "
                         "precio FOB de importación, sin regasificación, transporte ni distribución",
                  fecha="2026-11-04"))
    return F


def semilla_simbolos() -> list[dict]:
    """Símbolos de equipos ISO 10628, elementos ISA-5.1 y ISA-5.4, letras código y señales, tal como están en simbolos/."""
    from ..simbolos import iso10628 as ISO, isa51 as ISA
    F = []
    f_iso = "UNE-EN ISO 10628:2001, Tabla C.1 y Anexo D (simbolos/iso10628.py)"
    for sid, (nombre, cat, letra, dib) in ISO.SIMBOLOS.items():
        F.append(dict(norma="ISO 10628", codigo=sid, nombre=nombre, categoria=f"{cat}. {ISO.CATEGORIAS.get(cat, '')}".strip(),
                      letra=letra, svg=dib, parametros=dict(caja="60 x 60", modulo="1 módulo = 5 unidades", categoria_tabla_c1=cat), fuente=f_iso))
    for k, e in ISA.ELEMENTOS.items():
        try:
            svg = ISA.simbolo_svg(e["simbolo"], e["letras"], "", 30, 30, e["ubicacion"])
        except Exception:
            svg = ""
        F.append(dict(norma="ISA-5.1", codigo=k, nombre=e["nombre"], categoria=e["grupo"], letra=e["letras"], svg=svg,
                      parametros={x: e[x] for x in ("simbolo", "ubicacion", "isa51")}, fuente=e["fuente"]))
    f_tab3 = "ISA-5.1 (Carballo y Romero, 2011, Tabla 3, p. 18)"
    for letra, sig in ISA.PRIMERA_LETRA.items():
        F.append(dict(norma="ISA-5.1 primera letra", codigo=letra, nombre=sig, categoria="Variable medida", letra=letra, svg="", parametros={}, fuente=f_tab3))
    for letra, sig in ISA.LETRAS_SUCESIVAS.items():
        F.append(dict(norma="ISA-5.1 letra sucesiva", codigo=letra, nombre=sig, categoria="Función", letra=letra, svg="", parametros={}, fuente=f_tab3))
    for letra, sig in ISA.MODIFICADORES.items():
        F.append(dict(norma="ISA-5.1 modificador", codigo=letra, nombre=sig, categoria="Modificador de la primera letra", letra=letra, svg="",
                      parametros={}, fuente=f_tab3))
    for k, (nombre, trazo, marca) in ISA.SENALES.items():
        F.append(dict(norma="ISA-5.1 señal", codigo=k, nombre=nombre, categoria="Línea de conexión", letra="", svg="",
                      parametros=dict(trazo=trazo, marca=marca), fuente="ISA-5.1 (Carballo y Romero, 2011, Tabla 15, p. 34)"))
    for letra, sig in ISO.LETRAS_EQUIPO.items():
        F.append(dict(norma="ISO 10628 letra de equipo", codigo=letra, nombre=sig, categoria="Anexo D.2", letra=letra, svg="", parametros={},
                      fuente="UNE-EN ISO 10628:2001, Anexo D.2"))
    for letra, sig in ISO.LETRAS_VALVULA.items():
        F.append(dict(norma="ISO 10628 letra de válvula", codigo=letra, nombre=sig, categoria="Anexo D.3", letra=letra, svg="", parametros={},
                      fuente="UNE-EN ISO 10628:2001, Anexo D.3"))
    return F


def semilla_catalogo() -> list[dict]:
    """Cada tipo de equipo de catalogos/ con sus parámetros por defecto (valor, unidad, categoría, fuente, justificación, rango)."""
    from ..catalogos.registro import TIPOS
    F = []
    for tipo, cls in TIPOS.items():
        mod = cls.__module__.rsplit(".", 1)[-1]
        F.append(dict(tipo=tipo, rubro=cls.rubro, rubros=list(getattr(cls, "rubros", ()) or ()), nombre=cls.nombre_tipo, simbolo=cls.simbolo,
                      iso_categoria=int(cls.iso_categoria), iso_letra=cls.iso_letra,
                      parametros=[p.a_dict() for p in cls.params_base], fuente=f"catalogos/{mod}.py (semilla del 04-11-2026)"))
    return F


TAMANOS_COMERCIALES = {
    "recepcion_seleccion": (100, 200, 300, 400, 600),
    "trituradora": (50, 100, 150, 200, 300),
    "hot_break": (4000, 8000, 12000, 16000, 20000),
    "refinadora": (50, 100, 150, 200, 300),
    "evaporador_mvr": (10000, 20000, 40000, 60000, 90000),
    "evaporador_multiefecto": (10000, 20000, 30000, 40000, 60000),
    "esterilizador": (500, 1000, 1500, 2500, 4000),
    "enfriamiento_flash": (10, 20, 40, 60, 80),
    "llenadora_aseptica": (5, 10, 20, 30, 40),
    "secador_biomasa": (1000, 2500, 5000, 7500, 10000),
    "secador_banda": (1000, 2500, 5000, 7500, 10000),
    "secador_lena": (250, 500, 1000, 1500, 2000),
    "molino_martillos": (1, 2, 3, 5, 8),
    "astilladora": (5, 10, 20, 30, 40),
    "pelletizadora": (0.5, 1, 1.5, 2, 3),
    "enfriador_pellet": (2, 4, 6, 8, 10),
    "criba_biomasa": (5, 10, 20, 30, 40),
    "sierra_lena": (1, 2, 3, 4, 6),
    "generico": (1, 2, 5, 10, 20, 50, 100, 200, 500),
}
SUP_TAMANOS = ("Supuesto: tamaño comercial discreto escalonado alrededor de la carga de diseño de los escenarios base, para que haya "
               "alternativas de un equipo más grande y de varios en paralelo; no hay catálogo de fabricante en las fuentes consultadas. "
               "Se reemplaza con el catálogo del proveedor o con la búsqueda en internet")
SUP_DIMENSIONES = "Sin dato: no hay catálogo de fabricante en las fuentes consultadas"


def _fmt_cl(v: float) -> str:
    """Formatea un número en convención chilena, con punto de miles y coma decimal; sin decimales si es entero y con
    uno en otro caso."""
    return (f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}").replace(",", "X").replace(".", ",").replace("X", ".")


def semilla_catalogo_comercial() -> list[dict]:
    """Tamaños comerciales de TAMANOS_COMERCIALES. Capacidad: Supuesto (SUP_TAMANOS). MTBF y MTTR: los de
    motor/linea_fluida.FALLAS_TIPO por categoría (Supuesto), iguales en todos los tamaños. Precio: la referencia de
    motor/costeo.py (también Supuesto) escalada al tamaño con Williams y su exponente (regla de los seis décimos salvo dato).
    Dimensiones: sin dato. Ninguna cifra es de un fabricante: todo va marcado Supuesto con su justificación."""
    from ..motor import costeo as CO, linea_fluida as LF
    out = []
    for tipo, tamanos in TAMANOS_COMERCIALES.items():
        if tipo == "generico":
            clave, nombre, magnitud, unidad = "generico", "Equipo genérico", "Capacidad", "t/h"
        else:
            clave, nombre, _q, magnitud, unidad, _d, _s, _c = CO._LINEA[tipo]
        ref = CO.REFERENCIAS[clave]
        n, fuente_n, _cat = CO.exponente(clave)
        cat = LF.categoria(tipo); mtbf, mttr = LF.FALLAS_TIPO[cat]
        f_conf = (f"Supuestoe motor/linea_fluida.py (FALLAS_TIPO, {LF.NOMBRE_CATEGORIA[cat].lower()}): orden de magnitud "
                  "didáctico, igual para todos los tamaños; sin dato de fabricante ni base de confiabilidad en la carpeta")
        f_precio = (f"Supuesto: referencia de motor/costeo.py ({_fmt_cl(ref['S'])} {unidad}, US$ {_fmt_cl(ref['C'])} de {ref['anio']}, "
                    f"también Supuesto) escalada a este tamaño con Williams, n = {str(n).replace('.', ',')} ({fuente_n})")
        for S in tamanos:
            precio = round(CO.williams(ref["C"], ref["S"], float(S), n), -2)
            out.append(dict(tipo=tipo, modelo=f"{nombre} {_fmt_cl(S)} {unidad}", magnitud=magnitud, capacidad=float(S), unidad=unidad,
                            fuente_capacidad=SUP_TAMANOS, mtbf_h=float(mtbf), mttr_h=float(mttr), fuente_confiabilidad=f_conf,
                            precio_usd=float(precio), anio_precio=int(ref["anio"]), fuente_precio=f_precio, largo_m=None, ancho_m=None,
                            alto_m=None, fuente_dimensiones=SUP_DIMENSIONES, categoria="Supuesto", url=""))
    return out


COLUMNAS_COMERCIAL = ("tipo", "modelo", "magnitud", "capacidad", "unidad", "fuente_capacidad", "mtbf_h", "mttr_h", "fuente_confiabilidad",
                      "precio_usd", "anio_precio", "fuente_precio", "largo_m", "ancho_m", "alto_m", "fuente_dimensiones", "categoria", "url")


def tamanos_comerciales() -> dict[str, tuple]:
    """Capacidades comerciales de cada tipo de equipo desde cat_tamano_comercial; sin catálogo, TAMANOS_COMERCIALES del código."""
    return _CAT.catalogo("cat_tamano_comercial", _AD.tamanos_comerciales, lambda: TAMANOS_COMERCIALES)


def modelos_comerciales() -> list[dict]:
    """Modelos del catálogo comercial (la semilla de la base) desde cat_tamano_comercial; sin catálogo, semilla_catalogo_comercial()."""
    return _CAT.catalogo("cat_tamano_comercial", _AD.filas_comerciales, semilla_catalogo_comercial)


def parametros_semilla() -> list[dict]:
    """Parámetros económicos y de energía (la semilla de la base) desde cat_parametro_global; sin catálogo, semilla_parametros()."""
    return _CAT.catalogo("cat_parametro_global", _AD.semilla_parametros, semilla_parametros)


def estados_semilla() -> list[dict]:
    """Estados del material de los rubros de la semilla desde cat_estado_material; sin catálogo, semilla_estados()."""
    return _CAT.catalogo("cat_estado_material", _AD3.estados_del_mantenedor, semilla_estados)


def precedencia_semilla() -> list[dict]:
    """Precedencia entre equipos de la semilla desde cat_precedencia; sin catálogo, semilla_precedencia()."""
    return _CAT.catalogo("cat_precedencia", _AD3.precedencias_del_mantenedor, semilla_precedencia)


def desafios_semilla() -> list[dict]:
    """Desafíos de la semilla desde cat_desafio; sin catálogo, semilla_desafios()."""
    return _CAT.catalogo("cat_desafio", _AD3.desafios_del_mantenedor, semilla_desafios)


def demanda_mensual_agar() -> tuple[float, ...]:
    """Demanda mensual de agar del desafío en blanco (doce valores) desde cat_desafio; sin catálogo, AGAR_DEMANDA_T."""
    return _CAT.catalogo("cat_desafio", _AD3.demanda_mensual_agar, lambda: AGAR_DEMANDA_T)


_SUP_AGAR = ("Supuesto ilustrativo para el desafío de ejemplo: no hay dato de una planta ni fuente segura en la carpeta del "
             "proyecto. El docente lo reemplaza en el mantenedor")
AGAR_MESES = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre")
AGAR_DEMANDA_T = (42.0, 40.0, 45.0, 50.0, 55.0, 58.0, 60.0, 58.0, 54.0, 50.0, 46.0, 44.0)
TITULO_DESAFIO_TOMATE = "Planta basada en Agrozzi: pasta de tomate"
TITULO_DESAFIO_AGAR = "Secado de agar agar (desafío en blanco)"


def desafio_agrozzi() -> dict:
    """Desafío de la planta basada en Agrozzi: la pasta que sale cada día de la temporada, derivada del modelo del simulador."""
    from ..escenarios import agrozzi
    from ..motor import temporada as T
    pl = agrozzi.crear(capacidades=False)
    B = agrozzi.base(); tomate = float(B["season"]); dias = int(B["days"])
    pasta_t = pl.salidas[("A1", "producto")].m * pl.equipos["B1"].horas() / 1000.0
    llegada = T.curva_llegada(pl)
    serie = [round(x * pasta_t / tomate, 3) for x in llegada]
    sp = {s.clave: s for s in T.supuestos_por_rubro()["tomate"]}
    fmt = lambda v, d=0: f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    enunciado = (f"diseñar la línea de pasta de tomate de una planta basada en Agrozzi (Teno) que procese la temporada de febrero a abril: "
                 f"{fmt(tomate)} t de tomate fresco en {dias} días, con pasta de {fmt(100 * B['xP'])} °Brix envasada en forma aséptica. "
                 f"La demanda de pasta sigue la llegada del tomate durante la temporada ({fmt(pasta_t)} t en total). Ponga los equipos, "
                 "revise las restricciones, decida si incorpora recuperación de calor y evalúe si conviene: si la inversión es muy alta "
                 "o la energía muy barata, quizás no se justifica el recuperador.")
    return dict(
        titulo="Planta basada en Agrozzi: pasta de tomate", producto=f"Pasta de tomate de {fmt(100 * B['xP'])} °Brix en envase aséptico",
        rubro="tomate", enunciado=enunciado, autor="Semilla del simulador", activo=True,
        demanda=dict(periodo="día", unidad="t", valores=serie, etiquetas=[f"Día {i + 1}" for i in range(len(serie))],
                     fuente=("Derivado: 450.000 t de tomate en 76 días (DIA_Agrozzi_rev0.pdf, p. 47; Balance de Masa_Rev0.pdf, p. 6) por el "
                             "balance de la línea a pasta de 30 °Brix (Modelo Agrozzi v2). La forma de campana de la temporada es "
                             f"Supuesto de motor/temporada.py: peak a {fmt(100 * sp['pico'].valor)} % de la temporada y ancho "
                             f"{fmt(100 * sp['ancho'].valor)} %, sin registro diario de la recepción")),
        precios=[dict(producto="Pasta de tomate 28 a 30 °Brix, tambor aséptico", precio=1000.0, moneda="US$", unidad="t",
                      fuente=("Supuesto: orden de magnitud del precio internacional de la pasta de tomate en tambor aséptico; no hay "
                              "precio de venta de Agrozzi ni fuente segura en la carpeta del proyecto. Reemplazarlo en el mantenedor"))])


def desafio_agar() -> dict:
    """Desafío de secado de agar agar en blanco, con su enunciado y su demanda. Devuelve el diccionario de la semilla."""
    return dict(
        titulo="Secado de agar agar (desafío en blanco)", producto="Agar agar en polvo, grado alimentario", rubro="general",
        enunciado=("diseñar una planta de secado de agar agar a partir del gel prensado que llega de la extracción de algas rojas. "
                   "Su demanda tiene el comportamiento mensual del gráfico. Parta en blanco: elija los equipos (por ejemplo prensa, "
                   "secador, molino, tamiz y envasado), dimensione los servicios, revise las restricciones y decida si incorpora "
                   "recuperación de calor; la evaluación económica dirá si conviene."),
        autor="Semilla del simulador", activo=True,
        demanda=dict(periodo="mes", unidad="t", valores=list(AGAR_DEMANDA_T), etiquetas=list(AGAR_MESES),
                     fuente="Supuesto ilustrativo: demanda mensual de ejemplo con peak en invierno; " + _SUP_AGAR),
        precios=[dict(producto="Agar agar en polvo, grado alimentario", precio=18.0, moneda="US$", unidad="kg", fuente="Supuesto: " + _SUP_AGAR),
                 dict(producto="Agar agar bacteriológico", precio=35.0, moneda="US$", unidad="kg", fuente="Supuesto: " + _SUP_AGAR)])


_F_TOMATE = ("Supuesto: orden de la línea de la planta basada en Agrozzi (escenarios/agrozzi.py): recepción, lavado, "
             "trituradora, hot break, refinadora, evaporadores, esterilizador, enfriamiento y llenado aséptico")
_F_PELLET = "Supuesto: orden de la línea de escenarios/pellet.py (secado, molienda, pelletizado, enfriamiento, cribado y ensacado)"
_F_CHIP = "Supuesto: orden de la línea de escenarios/chip.py (astillado, cribado, secado y acopio)"
_F_LENA = "Supuesto: orden de la línea de escenarios/lena.py (trozado y partido, secado y acopio)"

_ESTADOS = [
    ("tomate", 1, "tomate_fresco", "tomate fresco", "recepción", _F_TOMATE),
    ("tomate", 2, "tomate_lavado", "tomate lavado y seleccionado", "lavado", _F_TOMATE),
    ("tomate", 3, "tomate_triturado", "tomate triturado", "trituración", _F_TOMATE),
    ("tomate", 4, "jugo_caliente", "jugo caliente", "*hot break*", _F_TOMATE),
    ("tomate", 5, "jugo_refinado", "jugo refinado", "refinado", _F_TOMATE),
    ("tomate", 6, "pasta_concentrada", "pasta concentrada", "evaporación", _F_TOMATE),
    ("tomate", 7, "pasta_esteril", "pasta estéril", "esterilización", _F_TOMATE),
    ("tomate", 8, "pasta_enfriada", "pasta enfriada", "enfriamiento", _F_TOMATE),
    ("tomate", 9, "pasta_envasada", "pasta envasada", "llenado aséptico", _F_TOMATE),
    ("pellet", 1, "biomasa_humeda", "biomasa húmeda", "recepción", _F_PELLET),
    ("pellet", 2, "biomasa_seca", "biomasa seca", "secado", _F_PELLET),
    ("pellet", 3, "biomasa_molida", "biomasa molida", "molienda", _F_PELLET),
    ("pellet", 4, "pellet_caliente", "pellet caliente", "pelletizado", _F_PELLET),
    ("pellet", 5, "pellet_enfriado", "pellet enfriado", "enfriamiento", _F_PELLET),
    ("pellet", 6, "pellet_cribado", "pellet cribado", "cribado", _F_PELLET),
    ("pellet", 7, "pellet_ensacado", "pellet ensacado", "ensacado", _F_PELLET),
    ("chip", 1, "rollizo_verde", "rollizos verdes", "recepción", _F_CHIP),
    ("chip", 2, "astilla_verde", "astilla verde", "astillado", _F_CHIP),
    ("chip", 3, "astilla_cribada", "astilla cribada", "cribado", _F_CHIP),
    ("chip", 4, "astilla_seca", "astilla seca", "secado", _F_CHIP),
    ("chip", 5, "chip_acopiado", "chip acopiado", "acopio", _F_CHIP),
    ("lena", 1, "trozas_verdes", "trozas verdes", "recepción", _F_LENA),
    ("lena", 2, "lena_partida", "leña trozada y partida", "trozado y partido", _F_LENA),
    ("lena", 3, "lena_seca", "leña seca", "secado", _F_LENA),
    ("lena", 4, "lena_acopiada", "leña acopiada", "acopio", _F_LENA),
]
_SECADORES = ("secador_biomasa", "secador_banda", "secador_lena")
_OPC_FLASH = ("Supuesto: la pasta estéril también se puede enfriar en la sección de enfriamiento del propio esterilizador, sin una "
              "cámara aparte, y llegar enfriada a la llenadora")
_OPC_CRIBA = "Supuesto: la criba de finos es habitual pero no indispensable; sin ella el producto sigue sin cribar a la etapa siguiente"
_OPC_LENA = ("Supuesto: la leña trozada y partida también se seca al aire en el acopio (secado natural); el acopio revisa la humedad "
             "con el límite de la NCh2907")
_PRECEDENCIA = [
    ("tomate", "alimentacion_tomate", "", "tomate_fresco", False, _F_TOMATE),
    ("tomate", "recepcion_seleccion", "tomate_fresco", "tomate_lavado", False, _F_TOMATE),
    ("tomate", "trituradora", "tomate_lavado", "tomate_triturado", False, _F_TOMATE),
    ("tomate", "hot_break", "tomate_triturado", "jugo_caliente", False, _F_TOMATE),
    ("tomate", "refinadora", "jugo_caliente", "jugo_refinado", False, _F_TOMATE),
    ("tomate", "evaporador_mvr", "jugo_refinado, pasta_concentrada", "pasta_concentrada", False, _F_TOMATE + "; varias etapas de evaporación en serie"),
    ("tomate", "evaporador_multiefecto", "jugo_refinado, pasta_concentrada", "pasta_concentrada", False, _F_TOMATE + "; varias etapas de evaporación en serie"),
    ("tomate", "esterilizador", "pasta_concentrada", "pasta_esteril", False, _F_TOMATE),
    ("tomate", "enfriamiento_flash", "pasta_esteril", "pasta_enfriada", True, _OPC_FLASH),
    ("tomate", "llenadora_aseptica", "pasta_enfriada", "pasta_envasada", False, _F_TOMATE),
    ("pellet", "alimentacion_biomasa", "", "biomasa_humeda", False, _F_PELLET),
    *[("pellet", t, "biomasa_humeda", "biomasa_seca", False, _F_PELLET) for t in _SECADORES],
    ("pellet", "molino_martillos", "biomasa_seca", "biomasa_molida", False, _F_PELLET),
    ("pellet", "pelletizadora", "biomasa_molida", "pellet_caliente", False, _F_PELLET),
    ("pellet", "enfriador_pellet", "pellet_caliente", "pellet_enfriado", False, _F_PELLET),
    ("pellet", "criba_biomasa", "pellet_enfriado", "pellet_cribado", True, _OPC_CRIBA),
    ("pellet", "despacho_biomasa", "pellet_cribado", "pellet_ensacado", False, _F_PELLET),
    ("chip", "alimentacion_biomasa", "", "rollizo_verde", False, _F_CHIP),
    ("chip", "astilladora", "rollizo_verde", "astilla_verde", False, _F_CHIP),
    ("chip", "criba_biomasa", "astilla_verde", "astilla_cribada", True, _OPC_CRIBA),
    *[("chip", t, "astilla_cribada", "astilla_seca", False, _F_CHIP) for t in _SECADORES],
    ("chip", "despacho_biomasa", "astilla_seca", "chip_acopiado", False, _F_CHIP),
    ("lena", "alimentacion_biomasa", "", "trozas_verdes", False, _F_LENA),
    ("lena", "sierra_lena", "trozas_verdes", "lena_partida", False, _F_LENA),
    *[("lena", t, "lena_partida", "lena_seca", True, _OPC_LENA) for t in _SECADORES],
    ("lena", "despacho_biomasa", "lena_seca", "lena_acopiada", False, _F_LENA),
]


def semilla_estados() -> list[dict]:
    """Filas de la semilla de estados del material, como diccionarios con rubro, orden, código, nombre, etapa y
    fuente."""
    return [dict(rubro=r, orden=o, codigo=c, nombre=n, etapa=e, fuente=f) for r, o, c, n, e, f in _ESTADOS]


def semilla_precedencia() -> list[dict]:
    """Filas de la semilla de precedencia entre equipos, como diccionarios con rubro, tipo, lo que acepta, lo que
    entrega, si es opcional y la fuente."""
    return [dict(rubro=r, tipo=t, acepta=a, entrega=e, opcional=o, fuente=f) for r, t, a, e, o, f in _PRECEDENCIA]


def validar_precedencia(estados: list[dict], filas: list[dict]) -> list[str]:
    """Errores de la tabla: códigos repetidos, estados que no existen en su rubro y filas sin fuente."""
    from ..motor.precedencia import lista_codigos, CUALQUIERA
    err, por_rubro = [], {}
    for e in estados:
        r, c = _txt(e.get("rubro")), _txt(e.get("codigo"))
        if not r or not c:
            err.append("Cada estado necesita rubro y código"); continue
        if c in por_rubro.setdefault(r, set()):
            err.append(f"Estado repetido en {r}: {c}")
        por_rubro[r].add(c)
        if _num(e.get("orden")) is None:
            err.append(f"{r}.{c}: el orden debe ser un número")
    for f in filas:
        r, t = _txt(f.get("rubro")), _txt(f.get("tipo"))
        if not r or not t:
            err.append("Cada fila de precedencia necesita rubro y tipo de equipo"); continue
        validos = set().union(*por_rubro.values()) if r == CUALQUIERA else por_rubro.get(r, set())
        for c in lista_codigos(f.get("acepta")):
            if c != CUALQUIERA and c not in validos:
                err.append(f"{r}.{t}: acepta «{c}», que no es un estado de {r}")
        e = _txt(f.get("entrega"))
        if e and e not in validos:
            err.append(f"{r}.{t}: entrega «{e}», que no es un estado de {r}")
        if not _txt(f.get("fuente")):
            err.append(f"{r}.{t}: falta la fuente (o «Supuesto» con su justificación)")
    return err


def semilla_desafios() -> list[dict]:
    """Semilla de desafíos: el de tomate (Agrozzi) y el de agar. Devuelve una lista de diccionarios."""
    return [desafio_agrozzi(), desafio_agar()]


class Mantenedor:
    """CRUD de las tablas del mantenedor sobre la misma SQLite (y la misma conexión) de una instancia de BaseDatos."""

    def __init__(self, bd: BaseDatos | str | os.PathLike | None = None):
        """Abre el mantenedor sobre la base de datos dada (o la de por defecto) y crea sus tablas si no existen."""
        self.bd = bd if isinstance(bd, BaseDatos) else BaseDatos(bd)
        self.ruta = self.bd.ruta
        with self.bd._con() as con:
            con.executescript(ESQUEMA_MANTENEDOR)

    def _con(self):
        """Conexión a la base de datos de la instancia de BaseDatos."""
        return self.bd._con()

    def contar(self) -> dict:
        """Cantidad de filas de cada tabla del mantenedor. Devuelve un diccionario tabla a conteo."""
        with self._con() as con:
            return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLAS}

    def guardar_parametro(self, clave: str, valor, unidad: str = "", fuente: str = "", fecha: str = "", nombre: str = "",
                          categoria: str = "") -> None:
        """Inserta o actualiza un parámetro por su clave; lanza ValueError si falta la clave o el valor no es
        numérico."""
        clave = _txt(clave)
        if not clave:
            raise ValueError("El parámetro necesita una clave")
        x = _num(valor)
        if x is None:
            raise ValueError(f"El valor de «{clave}» debe ser un número")
        with self._con() as con:
            con.execute("INSERT INTO parametros (clave, nombre, valor, unidad, categoria, fuente, fecha, modificado) VALUES (?,?,?,?,?,?,?,?) "
                        "ON CONFLICT(clave) DO UPDATE SET nombre=excluded.nombre, valor=excluded.valor, unidad=excluded.unidad, "
                        "categoria=excluded.categoria, fuente=excluded.fuente, fecha=excluded.fecha, modificado=excluded.modificado",
                        (clave, _txt(nombre), x, _txt(unidad), _txt(categoria), _txt(fuente), _txt(fecha) or date.today().isoformat(), _ahora()))

    def obtener_parametro(self, clave: str) -> dict | None:
        """Fila del parámetro con la clave dada; devuelve None si no existe."""
        with self._con() as con:
            f = con.execute("SELECT * FROM parametros WHERE clave = ?", (clave,)).fetchone()
        return dict(f) if f else None

    def listar_parametros(self) -> list[dict]:
        """Lista los parámetros ordenados por clave. Devuelve una lista de diccionarios."""
        with self._con() as con:
            return [dict(f) for f in con.execute("SELECT * FROM parametros ORDER BY clave")]

    def eliminar_parametro(self, clave: str) -> None:
        """Elimina el parámetro con la clave dada."""
        with self._con() as con:
            con.execute("DELETE FROM parametros WHERE clave = ?", (clave,))

    def guardar_simbolo(self, norma: str, codigo: str, nombre: str = "", categoria: str = "", letra: str = "", svg: str = "",
                        parametros: dict | None = None, fuente: str = "") -> int:
        """Inserta o actualiza un símbolo por norma y código; rechaza dibujos SVG con código o enlaces externos (<script>, on…=,
        javascript:, <foreignObject>, <iframe>, href externo; mantenedor_catalogos.revisar_svg). Devuelve la id del símbolo; lanza
        ValueError si faltan norma o código o si el dibujo no es seguro."""
        norma, codigo = _txt(norma), _txt(codigo)
        if not norma or not codigo:
            raise ValueError("El símbolo necesita norma y código")
        revisar_svg(svg or "")
        with self._con() as con:
            con.execute("INSERT INTO simbolos (norma, codigo, nombre, categoria, letra, svg, parametros_json, fuente, modificado) "
                        "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(norma, codigo) DO UPDATE SET nombre=excluded.nombre, "
                        "categoria=excluded.categoria, letra=excluded.letra, svg=excluded.svg, parametros_json=excluded.parametros_json, "
                        "fuente=excluded.fuente, modificado=excluded.modificado",
                        (norma, codigo, _txt(nombre), _txt(categoria), _txt(letra), svg or "", a_json(parametros or {}), _txt(fuente), _ahora()))
            return int(con.execute("SELECT id FROM simbolos WHERE norma = ? AND codigo = ?", (norma, codigo)).fetchone()["id"])

    @staticmethod
    def _simbolo(f) -> dict:
        """Convierte una fila de símbolo en diccionario, decodificando sus parámetros desde JSON."""
        d = dict(f); d["parametros"] = json.loads(d.pop("parametros_json") or "{}"); return d

    def obtener_simbolo(self, codigo: str, norma: str = "ISO 10628") -> dict | None:
        """Símbolo por código y norma (por defecto ISO 10628); devuelve None si no existe."""
        with self._con() as con:
            f = con.execute("SELECT * FROM simbolos WHERE norma = ? AND codigo = ?", (norma, codigo)).fetchone()
        return self._simbolo(f) if f else None

    def listar_simbolos(self, norma: str | None = None) -> list[dict]:
        """Lista los símbolos, opcionalmente solo los de una norma. Devuelve una lista de diccionarios."""
        sql, args = "SELECT * FROM simbolos", ()
        if norma:
            sql += " WHERE norma = ?"; args = (norma,)
        with self._con() as con:
            return [self._simbolo(f) for f in con.execute(sql + " ORDER BY norma, id", args)]

    def normas(self) -> list[str]:
        """Lista las normas que tienen símbolos guardados, ordenadas."""
        with self._con() as con:
            return [f[0] for f in con.execute("SELECT DISTINCT norma FROM simbolos ORDER BY norma")]

    def eliminar_simbolo(self, codigo: str, norma: str) -> None:
        """Elimina el símbolo con el código y la norma dados."""
        with self._con() as con:
            con.execute("DELETE FROM simbolos WHERE norma = ? AND codigo = ?", (norma, codigo))

    def guardar_equipo(self, tipo: str, rubro: str = "general", nombre: str = "", simbolo: str = "", parametros: list | None = None,
                       fuente: str = "", rubros: list | None = None, iso_categoria: int | None = None, iso_letra: str = "") -> None:
        """Inserta o actualiza un tipo de equipo del catálogo con sus rubros, símbolo, categoría ISO y parámetros;
        lanza ValueError si falta el código."""
        tipo = _txt(tipo)
        if not tipo:
            raise ValueError("El tipo de equipo necesita un código")
        ps = []
        for p in parametros or []:
            if not _txt(p.get("clave")):
                continue
            q = dict(p); q["clave"] = _txt(p["clave"])
            for k in ("minimo", "maximo"):
                q[k] = _num(p.get(k))
            ps.append(q)
        with self._con() as con:
            con.execute("INSERT INTO catalogo_equipos (tipo, rubro, rubros_json, nombre, simbolo, iso_categoria, iso_letra, parametros_json, fuente, modificado) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(tipo) DO UPDATE SET rubro=excluded.rubro, rubros_json=excluded.rubros_json, "
                        "nombre=excluded.nombre, simbolo=excluded.simbolo, iso_categoria=excluded.iso_categoria, iso_letra=excluded.iso_letra, "
                        "parametros_json=excluded.parametros_json, fuente=excluded.fuente, modificado=excluded.modificado",
                        (tipo, _txt(rubro) or "general", a_json(list(rubros or [])), _txt(nombre), _txt(simbolo),
                         None if iso_categoria is None or _num(iso_categoria) is None else int(_num(iso_categoria)), _txt(iso_letra),
                         a_json(ps), _txt(fuente), _ahora()))

    @staticmethod
    def _equipo(f) -> dict:
        """Convierte una fila del catálogo de equipos en diccionario, decodificando rubros y parámetros desde JSON."""
        d = dict(f); d["rubros"] = json.loads(d.pop("rubros_json") or "[]"); d["parametros"] = json.loads(d.pop("parametros_json") or "[]")
        return d

    def obtener_equipo(self, tipo: str) -> dict | None:
        """Tipo de equipo del catálogo; devuelve None si no existe."""
        with self._con() as con:
            f = con.execute("SELECT * FROM catalogo_equipos WHERE tipo = ?", (tipo,)).fetchone()
        return self._equipo(f) if f else None

    def listar_catalogo(self, rubro: str | None = None) -> list[dict]:
        """Lista el catálogo de equipos; con rubro conserva los de ese rubro, los generales y los que lo incluyen.
        Devuelve una lista de diccionarios."""
        with self._con() as con:
            filas = [self._equipo(f) for f in con.execute("SELECT * FROM catalogo_equipos ORDER BY rubro, tipo")]
        if rubro:
            filas = [f for f in filas if f["rubro"] in (rubro, "general") or rubro in f["rubros"]]
        return filas

    def eliminar_equipo(self, tipo: str) -> None:
        """Elimina el tipo de equipo del catálogo."""
        with self._con() as con:
            con.execute("DELETE FROM catalogo_equipos WHERE tipo = ?", (tipo,))

    @staticmethod
    def _desafio(f) -> dict:
        """Convierte una fila de desafío en diccionario, decodificando la demanda y los precios desde JSON."""
        d = dict(f); d["demanda"] = json.loads(d.pop("demanda_json") or "{}"); d["precios"] = json.loads(d.pop("precios_json") or "[]")
        d["activo"] = bool(d["activo"]); return d

    def guardar_desafio(self, d: dict) -> int:
        """Crea el desafío (sin id) o actualiza el que tiene ese id. Valida antes con motor/desafio.py. Devuelve el id."""
        from ..motor.desafio import exigir_valido
        exigir_valido(d)
        args = (_txt(d["titulo"]), _txt(d.get("enunciado")), _txt(d.get("producto")), _txt(d.get("rubro")) or "general",
                a_json(d.get("demanda") or {}), a_json(d.get("precios") or []), _txt(d.get("autor")),
                _txt(d.get("fecha")) or date.today().isoformat(), 1 if d.get("activo", True) else 0, _ahora())
        with self._con() as con:
            try:
                if d.get("id"):
                    cur = con.execute("UPDATE desafios SET titulo=?, enunciado=?, producto=?, rubro=?, demanda_json=?, precios_json=?, autor=?, "
                                      "fecha=?, activo=?, modificado=? WHERE id = ?", args + (int(d["id"]),))
                    if cur.rowcount == 0:
                        raise KeyError(f"No existe el desafío {d['id']}")
                    return int(d["id"])
                cur = con.execute("INSERT INTO desafios (titulo, enunciado, producto, rubro, demanda_json, precios_json, autor, fecha, activo, modificado) "
                                  "VALUES (?,?,?,?,?,?,?,?,?,?)", args)
                return int(cur.lastrowid)
            except sqlite3.IntegrityError:
                raise ValueError(f"Ya existe un desafío llamado «{_txt(d['titulo'])}»") from None

    def obtener_desafio(self, ref: int | str) -> dict | None:
        """Desafío por id numérica o por título; devuelve None si no existe."""
        col = "id" if isinstance(ref, int) else "titulo"
        with self._con() as con:
            f = con.execute(f"SELECT * FROM desafios WHERE {col} = ?", (ref,)).fetchone()
        return self._desafio(f) if f else None

    def listar_desafios(self, solo_activos: bool = False) -> list[dict]:
        """Lista los desafíos, opcionalmente solo los activos. Devuelve una lista de diccionarios."""
        sql = "SELECT * FROM desafios" + (" WHERE activo = 1" if solo_activos else "") + " ORDER BY id"
        with self._con() as con:
            return [self._desafio(f) for f in con.execute(sql)]

    def activar_desafio(self, desafio_id: int, activo: bool = True) -> None:
        """Marca un desafío como activo o inactivo y actualiza su fecha de modificación."""
        with self._con() as con:
            con.execute("UPDATE desafios SET activo = ?, modificado = ? WHERE id = ?", (1 if activo else 0, _ahora(), int(desafio_id)))

    def eliminar_desafio(self, desafio_id: int) -> None:
        """Elimina el desafío con la id dada."""
        with self._con() as con:
            con.execute("DELETE FROM desafios WHERE id = ?", (int(desafio_id),))

    def guardar_usuario(self, usuario: str, rol: str = "estudiante", clave: str | None = None) -> None:
        """Inserta o actualiza un usuario con su rol y el hash de la clave (si no se da clave, conserva la anterior);
        lanza ValueError si falta el identificador o el rol no existe."""
        from ..motor.curso import hash_clave
        usuario = _txt(usuario).lower()
        if not usuario:
            raise ValueError("El usuario necesita un identificador")
        if rol not in ROLES:
            raise ValueError(f"Rol desconocido: {rol}. Use {', '.join(ROLES)}")
        h = hash_clave(clave) if clave else ""
        with self._con() as con:
            con.execute("INSERT INTO usuarios_rol (usuario, rol, clave_hash, creado) VALUES (?,?,?,?) ON CONFLICT(usuario) DO UPDATE SET "
                        "rol=excluded.rol, clave_hash=CASE WHEN excluded.clave_hash = '' THEN usuarios_rol.clave_hash ELSE excluded.clave_hash END",
                        (usuario, rol, h, _ahora()))

    def rol_de(self, usuario: str, clave: str) -> str | None:
        """Rol del usuario si la clave coincide con su hash; None si no existe o la clave no coincide. Si lo guardado está en el
        formato antiguo (SHA-256 con sal) o con menos iteraciones que las vigentes, se vuelve a guardar con PBKDF2 al ingresar bien."""
        from ..motor.curso import verificar_clave, hash_clave
        from .genericos import necesita_rehash
        u = _txt(usuario).lower()
        with self._con() as con:
            f = con.execute("SELECT rol, clave_hash FROM usuarios_rol WHERE usuario = ?", (u,)).fetchone()
        if not f or not verificar_clave(clave, f["clave_hash"]):
            return None
        if necesita_rehash(f["clave_hash"]):
            with self._con() as con:
                con.execute("UPDATE usuarios_rol SET clave_hash = ? WHERE usuario = ?", (hash_clave(clave), u))
        return f["rol"]

    def listar_usuarios(self) -> list[dict]:
        """Lista los usuarios con su rol, si tienen clave y su fecha de creación. Devuelve una lista de diccionarios."""
        with self._con() as con:
            return [dict(usuario=f["usuario"], rol=f["rol"], con_clave=bool(f["clave_hash"]), creado=f["creado"])
                    for f in con.execute("SELECT * FROM usuarios_rol ORDER BY rol, usuario")]

    def listar_estados(self, rubro: str | None = None) -> list[dict]:
        """Lista los estados del material, opcionalmente solo los de un rubro. Devuelve una lista de diccionarios."""
        sql, args = "SELECT * FROM estados_material", ()
        if rubro:
            sql += " WHERE rubro = ?"; args = (rubro,)
        with self._con() as con:
            return [dict(f) for f in con.execute(sql + " ORDER BY rubro, orden, codigo", args)]

    def guardar_estado(self, rubro: str, orden, codigo: str, nombre: str = "", etapa: str = "", fuente: str = "") -> None:
        """Inserta o actualiza un estado del material por rubro y código; lanza ValueError si faltan rubro o código o
        el orden no es numérico."""
        rubro, codigo = _txt(rubro), _txt(codigo)
        if not rubro or not codigo:
            raise ValueError("El estado necesita rubro y código")
        o = _num(orden)
        if o is None:
            raise ValueError(f"El orden de «{codigo}» debe ser un número")
        with self._con() as con:
            con.execute("INSERT INTO estados_material (rubro, orden, codigo, nombre, etapa, fuente, modificado) VALUES (?,?,?,?,?,?,?) "
                        "ON CONFLICT(rubro, codigo) DO UPDATE SET orden=excluded.orden, nombre=excluded.nombre, etapa=excluded.etapa, "
                        "fuente=excluded.fuente, modificado=excluded.modificado",
                        (rubro, o, codigo, _txt(nombre) or codigo, _txt(etapa), _txt(fuente), _ahora()))

    def eliminar_estado(self, rubro: str, codigo: str) -> None:
        """Elimina el estado del material con el rubro y el código dados."""
        with self._con() as con:
            con.execute("DELETE FROM estados_material WHERE rubro = ? AND codigo = ?", (rubro, codigo))

    def listar_precedencia(self, rubro: str | None = None) -> list[dict]:
        """Lista las reglas de precedencia, opcionalmente solo las de un rubro, con el campo opcional como booleano.
        Devuelve una lista de diccionarios."""
        sql, args = "SELECT * FROM precedencia", ()
        if rubro:
            sql += " WHERE rubro = ?"; args = (rubro,)
        with self._con() as con:
            filas = [dict(f) for f in con.execute(sql + " ORDER BY rubro, tipo", args)]
        for f in filas:
            f["opcional"] = bool(f["opcional"])
        return filas

    def guardar_precedencia(self, rubro: str, tipo: str, acepta="", entrega: str = "", opcional: bool = False, fuente: str = "") -> None:
        """Inserta o actualiza la regla de precedencia de un tipo de equipo en un rubro; lanza ValueError si faltan
        rubro o tipo."""
        from ..motor.precedencia import lista_codigos
        rubro, tipo = _txt(rubro), _txt(tipo)
        if not rubro or not tipo:
            raise ValueError("La fila de precedencia necesita rubro y tipo de equipo")
        with self._con() as con:
            con.execute("INSERT INTO precedencia (rubro, tipo, acepta, entrega, opcional, fuente, modificado) VALUES (?,?,?,?,?,?,?) "
                        "ON CONFLICT(rubro, tipo) DO UPDATE SET acepta=excluded.acepta, entrega=excluded.entrega, opcional=excluded.opcional, "
                        "fuente=excluded.fuente, modificado=excluded.modificado",
                        (rubro, tipo, ", ".join(lista_codigos(acepta)), _txt(entrega), 1 if opcional else 0, _txt(fuente), _ahora()))

    def eliminar_precedencia(self, rubro: str, tipo: str) -> None:
        """Elimina la regla de precedencia del tipo de equipo en el rubro dado."""
        with self._con() as con:
            con.execute("DELETE FROM precedencia WHERE rubro = ? AND tipo = ?", (rubro, tipo))

    def conexiones_libres(self) -> bool:
        """True si el docente habilitó las conexiones libres, sin restricción de precedencia."""
        p = self.obtener_parametro(CLAVE_LIBRE)
        return bool(p and p["valor"])

    def fijar_conexiones_libres(self, libre: bool) -> None:
        """Guarda la opción del docente de permitir conexiones libres."""
        self.guardar_parametro(CLAVE_LIBRE, 1 if libre else 0, "—", "Opción del docente en el mantenedor (1 = conexiones libres, "
                               "sin la restricción de precedencia)", date.today().isoformat(), "Permitir conexiones libres", "Usuario")

    def sembrar_precedencia(self) -> dict:
        """Copia la semilla de estados y precedencia sin pisar lo editado (INSERT OR IGNORE)."""
        out = dict(estados_material=0, precedencia=0); ahora = _ahora()
        with self._con() as con:
            for e in estados_semilla():
                out["estados_material"] += con.execute(
                    "INSERT OR IGNORE INTO estados_material (rubro, orden, codigo, nombre, etapa, fuente, modificado) VALUES (?,?,?,?,?,?,?)",
                    (e["rubro"], e["orden"], e["codigo"], e["nombre"], e["etapa"], e["fuente"], ahora)).rowcount
            for f in precedencia_semilla():
                out["precedencia"] += con.execute(
                    "INSERT OR IGNORE INTO precedencia (rubro, tipo, acepta, entrega, opcional, fuente, modificado) VALUES (?,?,?,?,?,?,?)",
                    (f["rubro"], f["tipo"], f["acepta"], f["entrega"], 1 if f["opcional"] else 0, f["fuente"], ahora)).rowcount
        return out

    def tabla_precedencia(self) -> dict:
        """Lo que recibe el motor (motor/precedencia.Precedencia.desde): {estados, precedencia, libre}."""
        return dict(estados=self.listar_estados(), precedencia=self.listar_precedencia(), libre=self.conexiones_libres())

    def listar_comercial(self, tipo: str | None = None) -> list[dict]:
        """Lista el catálogo comercial, opcionalmente solo los modelos del tipo dado, ordenados por tipo, capacidad y
        modelo. Devuelve una lista de diccionarios."""
        sql, args = "SELECT * FROM catalogo_comercial", ()
        if tipo:
            sql += " WHERE tipo = ?"; args = (tipo,)
        with self._con() as con:
            return [dict(f) for f in con.execute(sql + " ORDER BY tipo, capacidad, modelo", args)]

    def guardar_comercial(self, fila: dict) -> None:
        """Agrega o reemplaza un modelo (tipo, modelo). Exige capacidad positiva, MTBF positivo, MTTR no negativo y la fuente de
        la capacidad y de la confiabilidad (o «Supuesto» con su justificación)."""
        f = {c: fila.get(c) for c in COLUMNAS_COMERCIAL}
        tipo, modelo = _txt(f["tipo"]), _txt(f["modelo"])
        if not tipo or not modelo:
            raise ValueError("El modelo comercial necesita tipo de equipo y nombre de modelo")
        cap = _num(f["capacidad"])
        if cap is None or cap <= 0:
            raise ValueError(f"{modelo}: la capacidad debe ser un número positivo")
        mtbf, mttr = _num(f["mtbf_h"]), _num(f["mttr_h"])
        if mtbf is not None and mtbf <= 0 or mttr is not None and mttr < 0:
            raise ValueError(f"{modelo}: MTBF debe ser positivo y MTTR no negativo")
        if not _txt(f["fuente_capacidad"]):
            raise ValueError(f"{modelo}: falta la fuente de la capacidad (o «Supuesto» con su justificación)")
        if (mtbf is not None or mttr is not None) and not _txt(f["fuente_confiabilidad"]):
            raise ValueError(f"{modelo}: falta la fuente del MTBF y el MTTR (o «Supuesto» con su justificación)")
        precio = _num(f["precio_usd"])
        if precio is not None and not _txt(f["fuente_precio"]):
            raise ValueError(f"{modelo}: falta la fuente del precio (o «Supuesto» con su justificación)")
        anio = _num(f["anio_precio"])
        vals = (tipo, modelo, _txt(f["magnitud"]), cap, _txt(f["unidad"]), _txt(f["fuente_capacidad"]), mtbf, mttr,
                _txt(f["fuente_confiabilidad"]), precio, None if anio is None else int(anio), _txt(f["fuente_precio"]), _num(f["largo_m"]),
                _num(f["ancho_m"]), _num(f["alto_m"]), _txt(f["fuente_dimensiones"]), _txt(f["categoria"]) or "Supuesto", _txt(f["url"]), _ahora())
        with self._con() as con:
            con.execute("INSERT OR REPLACE INTO catalogo_comercial (" + ", ".join(COLUMNAS_COMERCIAL) + ", modificado) VALUES ("
                        + ",".join("?" * (len(COLUMNAS_COMERCIAL) + 1)) + ")", vals)

    def eliminar_comercial(self, tipo: str, modelo: str) -> None:
        """Elimina el modelo del catálogo comercial con el tipo y el modelo dados."""
        with self._con() as con:
            con.execute("DELETE FROM catalogo_comercial WHERE tipo = ? AND modelo = ?", (tipo, modelo))

    def sembrar_comercial(self) -> dict:
        """Copia la semilla del catálogo comercial sin pisar lo editado (INSERT OR IGNORE)."""
        n = 0; ahora = _ahora()
        with self._con() as con:
            for f in modelos_comerciales():
                n += con.execute("INSERT OR IGNORE INTO catalogo_comercial (" + ", ".join(COLUMNAS_COMERCIAL) + ", modificado) VALUES ("
                                 + ",".join("?" * (len(COLUMNAS_COMERCIAL) + 1)) + ")",
                                 tuple(f[c] for c in COLUMNAS_COMERCIAL) + (ahora,)).rowcount
        return dict(catalogo_comercial=n)

    def sembrar(self, desafios: bool = True) -> dict:
        """Copia la semilla a la base sin pisar lo editado (INSERT OR IGNORE). Devuelve cuántas filas agregó en cada tabla."""
        out = dict(parametros=0, simbolos=0, catalogo_equipos=0, desafios=0)
        ahora = _ahora()
        with self._con() as con:
            for p in parametros_semilla():
                out["parametros"] += con.execute(
                    "INSERT OR IGNORE INTO parametros (clave, nombre, valor, unidad, categoria, fuente, fecha, modificado) VALUES (?,?,?,?,?,?,?,?)",
                    (p["clave"], p["nombre"], float(p["valor"]), p["unidad"], p["categoria"], p["fuente"], p["fecha"], ahora)).rowcount
            for s in semilla_simbolos():
                out["simbolos"] += con.execute(
                    "INSERT OR IGNORE INTO simbolos (norma, codigo, nombre, categoria, letra, svg, parametros_json, fuente, modificado) VALUES (?,?,?,?,?,?,?,?,?)",
                    (s["norma"], s["codigo"], s["nombre"], s["categoria"], s["letra"], s["svg"], a_json(s["parametros"]), s["fuente"], ahora)).rowcount
            for e in semilla_catalogo():
                out["catalogo_equipos"] += con.execute(
                    "INSERT OR IGNORE INTO catalogo_equipos (tipo, rubro, rubros_json, nombre, simbolo, iso_categoria, iso_letra, parametros_json, fuente, modificado) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (e["tipo"], e["rubro"], a_json(e["rubros"]), e["nombre"], e["simbolo"], e["iso_categoria"], e["iso_letra"],
                     a_json(e["parametros"]), e["fuente"], ahora)).rowcount
            titulos = {f[0] for f in con.execute("SELECT titulo FROM desafios")}
        out.update({k: v for k, v in self.sembrar_precedencia().items() if v})
        out.update({k: v for k, v in self.sembrar_comercial().items() if v})
        if desafios and not {TITULO_DESAFIO_TOMATE, TITULO_DESAFIO_AGAR} <= titulos:
            for semilla in desafios_semilla():
                if semilla["titulo"] in titulos:
                    continue
                d = dict(semilla, fecha=date.today().isoformat())
                self.guardar_desafio(d); out["desafios"] += 1
        return out


_CACHE: dict = {}


def mantenedor(bd=None) -> Mantenedor:
    """Mantenedor de una BaseDatos (o de una ruta). Sin argumento, la base predeterminada (o PAT_SIM_DB). Se reutiliza por ruta."""
    if isinstance(bd, Mantenedor):
        return bd
    if isinstance(bd, BaseDatos):
        m = _CACHE.get(id(bd))
        if m is None or m.bd is not bd:
            m = _CACHE[id(bd)] = Mantenedor(bd)
        return m
    clave = str(bd or os.environ.get("PAT_SIM_DB") or "")
    if clave not in _CACHE:
        _CACHE[clave] = Mantenedor(bd)
    return _CACHE[clave]


def sembrar(bd=None, desafios: bool = True) -> dict:
    """Llamar una vez al iniciar la aplicación (después de BaseDatos.precargar). Idempotente."""
    return mantenedor(bd).sembrar(desafios)


def tabla_precedencia(bd=None) -> dict:
    """Tabla de precedencia para el motor, desde la base; si la base no tiene estados, los siembra; si falla, la semilla."""
    try:
        m = mantenedor(bd)
        t = m.tabla_precedencia()
        if not t["estados"] and not t["precedencia"]:
            m.sembrar_precedencia(); t = m.tabla_precedencia()
        return t
    except (sqlite3.Error, OSError):
        return dict(estados=estados_semilla(), precedencia=precedencia_semilla(), libre=False)


def catalogo_comercial(bd=None, tipo: str | None = None) -> list[dict]:
    """Filas del catálogo comercial desde la base (la siembra si está vacía); si la base falla, la semilla."""
    try:
        m = mantenedor(bd)
        filas = m.listar_comercial()
        if not filas:
            m.sembrar_comercial(); filas = m.listar_comercial()
    except (sqlite3.Error, OSError):
        filas = modelos_comerciales()
    return [dict(f) for f in filas if tipo is None or f["tipo"] == tipo]


def _de_semilla(tipo: str, clave, norma: str | None):
    """Fila de la semilla (parámetro, símbolo, equipo o desafío) con la clave dada; devuelve None si no está y lanza
    ValueError si el tipo es desconocido."""
    if tipo == "parametro":
        return next((dict(p) for p in parametros_semilla() if p["clave"] == clave), None)
    if tipo == "simbolo":
        norma = norma or "ISO 10628"
        return next((s for s in semilla_simbolos() if s["norma"] == norma and s["codigo"] == clave), None)
    if tipo == "equipo":
        return next((e for e in semilla_catalogo() if e["tipo"] == clave), None)
    if tipo == "desafio":
        return next((d for d in desafios_semilla() if d["titulo"] == clave), None)
    raise ValueError(f"Tipo desconocido: {tipo}. Use parametro, simbolo, equipo o desafio")


def obtener(tipo: str, clave, bd=None, norma: str | None = None, defecto=None, fila: bool = False):
    """Lee desde la base con respaldo a la semilla (y al final a «defecto»).

    Tipo: "parametro" (devuelve el valor numérico, o la fila completa con fila=True), "simbolo" (dict con svg; norma por
    defecto ISO 10628), "equipo" (dict del tipo con sus parámetros) o "desafio" (por id o por título).
    bd: BaseDatos, Mantenedor, ruta o None (base predeterminada). Si la base falla, se usa la semilla sin detener la aplicación."""
    if tipo not in ("parametro", "simbolo", "equipo", "desafio"):
        raise ValueError(f"Tipo desconocido: {tipo}. Use parametro, simbolo, equipo o desafio")
    r = None
    try:
        m = mantenedor(bd)
        if tipo == "parametro":
            r = m.obtener_parametro(clave)
        elif tipo == "simbolo":
            r = m.obtener_simbolo(clave, norma or "ISO 10628")
        elif tipo == "equipo":
            r = m.obtener_equipo(clave)
        else:
            r = m.obtener_desafio(clave)
    except (sqlite3.Error, OSError):
        r = None
    if r is None and not (tipo == "desafio" and isinstance(clave, int)):
        r = _de_semilla(tipo, clave, norma)
    if r is None:
        return defecto
    if tipo == "parametro" and not fila:
        return float(r["valor"])
    return r


def parametro(clave: str, defecto: float | None = None, bd=None) -> float | None:
    """Atajo: valor de un parámetro (CEPCI, dólar, henry_hub, pmm_sen, precio_biomasa…)."""
    return obtener("parametro", clave, bd=bd, defecto=defecto)


def svg_equipo(codigo: str, x: float = 0, y: float = 0, ancho: float = 60, alto: float | None = None, bd=None) -> str:
    """Como simbolos/iso10628.svg, pero con el dibujo que está en la base (editable en el mantenedor)."""
    s = obtener("simbolo", codigo, bd=bd, norma="ISO 10628") or obtener("simbolo", "equipo_general", bd=bd, norma="ISO 10628")
    alto = alto or ancho
    t = f"{s['nombre']} (ISO 10628, categoría {s['categoria'].split('.')[0]}, letra {s['letra']})"
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<g transform="translate({x},{y}) scale({ancho / 60},{alto / 60})"><title>{t}</title>{s["svg"]}</g>'


def defectos_equipo(tipo: str, bd=None) -> dict:
    """{clave: valor} de los parámetros por defecto de un tipo de equipo según la base (o la semilla)."""
    e = obtener("equipo", tipo, bd=bd)
    return {p["clave"]: p.get("valor") for p in (e or {}).get("parametros", [])}


def aplicar_defectos(eq, bd=None) -> int:
    """Aplica a un equipo recién creado los valores por defecto que el docente cambió con la versión anterior del mantenedor (tabla
    catalogo_equipos, con su fuente). Solo aplica los que difieren del valor del programa (params_base de la clase): así no deshace lo
    que el equipo ya trae de cat_equipo_parametro, que ahora edita el mantenedor. Devuelve cuántos parámetros cambió."""
    e = obtener("equipo", eq.tipo, bd=bd)
    programa = {p.clave: p.valor for p in getattr(type(eq), "params_base", ())}
    n = 0
    for p in (e or {}).get("parametros", []):
        k = p.get("clave")
        if k in programa and programa[k] == p.get("valor") and type(programa[k]) is type(p.get("valor")):
            continue
        if k in eq.params and p.get("valor") is not None and eq.params[k].valor != p["valor"]:
            eq.set(k, p["valor"], categoria=p.get("categoria") or "Usuario", fuente=p.get("fuente") or "", justificacion=p.get("justificacion") or "")
            n += 1
    return n


def hash_sha256(texto: str) -> str:
    """Hash SHA-256 del texto, en hexadecimal; el texto vacío se trata como cadena vacía. Solo para comparar el secreto antiguo."""
    return hashlib.sha256((texto or "").encode("utf-8")).hexdigest()


def hash_esperado(secretos=None, entorno=None) -> tuple[str, str]:
    """(hash esperado, origen) de la clave docente única, desde datos/clave_docente.py: PROFESOR_CLAVE_HASH (PBKDF2) de los secretos o
    del entorno, o el secreto antiguo con origen «…_antiguo». Sin secreto devuelve ("", "sin_clave"): no hay clave por defecto."""
    return _CD.hash_esperado(secretos, entorno)


def verificar_profesor(clave: str, esperado: str | None = None) -> bool:
    """True si la clave coincide con el hash esperado (PBKDF2 o, por compatibilidad, SHA-256 simple); False si la clave o el hash
    están vacíos. Sin hash esperado nunca abre el acceso."""
    return _CD.verificar_clave_docente(clave, esperado or "")
