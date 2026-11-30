# Título: Catálogo de plantas de pasta de tomate
"""Catálogo de plantas de pasta de tomate: (13-11-2026).

La planta se describe con dos elecciones independientes.
- MODELO (10): lo que distingue a una planta por su producto y su proceso, sin tamaño: los °Brix de la pasta, el quiebre (hot
  break o cold break), el evaporador con o sin termocompresión del vapor (TVR) y el número de efectos.
- TAMAÑO (3): chica, mediana y grande: tomate por temporada, días de temporada y horas de proceso por día. La mediana es la
  temporada de Agrozzi (450.000 t en 76 días, tres turnos).
La combinación modelo × tamaño (30 plantas) se identifica con una id compuesta «modelo|tamano», por ejemplo «agrozzi|mediana».
El modelo «agrozzi» con el tamaño «mediana» repite exactamente los valores de agrozzi.BASE: crear_escenario("agrozzi|mediana")
da la misma planta que agrozzi.crear (hot break 15.956,0 kW, cascada 9.073,8 kW y pinch 9.722,9 kW).

Las plantas son variantes de la planta basada en Agrozzi (escenarios/agrozzi.py, el tipo «tomate» de catalogos/plantas_genericas.py):
la misma cadena de operaciones (recepción, lavado, trituración, quiebre, refinado, MVR, múltiple efecto, esterilización,
enfriamiento flash y llenado aséptico) con otra capacidad y otra especificación. Solo se cambian parámetros que el motor ya
soporta en agrozzi.crear:
- season (tomate fresco procesado por temporada), days (días de temporada) y hpd (horas de proceso por día): el tamaño.
- xP (°Brix final de la pasta, que fija la especificación de diseño del evaporador de múltiple efecto): el modelo.
- Thb (temperatura del quiebre: hot break o cold break; el equipo es el mismo calentador de inactivación enzimática): el modelo.
- tvr (termocompresión del vapor en el primer efecto) y N (número de efectos del evaporador de múltiple efecto): el modelo.
  Los dos evaporadores MVR de preconcentración se mantienen en todas.

Compatibilidad: VARIANTES, IDS, tabla, variante(id), capacidad_media_t_h, fuentes, kw_escenario y crear_escenario
siguen funcionando con las 10 ids viejas (pequena_28, pequena_36cb, mediana_28, mediana_30, mediana_36cb, agrozzi, grande_28,
grande_36cb, muy_grande_30, muy_grande_36cb), con sus mismas toneladas, así los proyectos guardados dan lo mismo. Todas las
funciones aceptan además la id compuesta «modelo|tamano» y el id de un modelo solo (tamaño mediano). traducir(id) lleva una id
vieja a (modelo, tamaño más cercano) y separar_id(id) lleva cualquier id a (modelo, tamaño).

Cada parámetro trae su fuente o la marca «Supuesto» con su justificación (FUENTES). No hay en la carpeta del proyecto datos de
otras plantas chilenas de pasta: las capacidades distintas de Agrozzi son una escala didáctica para comparar tamaños.
"""
from __future__ import annotations

import sys
from functools import lru_cache

from . import plantas_comun as _PC
from ..datos import catalogos as _CAT, catalogos_adaptadores_etapa1 as _AD, catalogos_adaptadores_etapa3 as _AD3

_SD = "sin dato de otra planta chilena en la carpeta del proyecto"
_ODEPA = "contrastar con ODEPA, 2013, «La industria de la pasta de tomate»"
FUENTES = {
    "season_agrozzi": "DIA_Agrozzi_rev0.pdf, p. 47: 450.000 t de tomate por temporada",
    "season_sup": ("Supuesto: escala didáctica de 30.000 t a 900.000 t por temporada (de una planta pequeña al doble de Agrozzi) "
                   "para comparar tamaños; " + _SD + " (" + _ODEPA + ")"),
    "season_chica": ("Supuesto: un tercio de la temporada de Agrozzi (150.000 t de 450.000 t), una planta de una sola línea que recibe "
                     "la cosecha de menos superficie; " + _SD + " (" + _ODEPA + ")"),
    "season_grande": ("Supuesto: el doble de la temporada de Agrozzi (900.000 t), la cota alta didáctica para comparar tamaños; "
                      + _SD + " (" + _ODEPA + ")"),
    "days_agrozzi": "Balance de Masa_Rev0.pdf, p. 6: febrero a abril, lunes a sábado (76 días)",
    "days_sup": ("Supuesto: una planta pequeña recibe la cosecha de menos superficie y opera menos días; una grande estira la "
                 "temporada de enero a abril (lunes a sábado, como Agrozzi); " + _SD),
    "days_chica": ("Supuesto: 60 días, menos que los 76 de Agrozzi (Balance de Masa_Rev0.pdf, p. 6), porque una planta chica recibe la "
                   "cosecha de menos superficie; " + _SD),
    "days_grande": ("Supuesto: 95 días, más que los 76 de Agrozzi (Balance de Masa_Rev0.pdf, p. 6), porque una planta grande estira la "
                    "temporada de enero a abril (lunes a sábado); " + _SD),
    "hpd_agrozzi": "Tres turnos, Balance de Masa_Rev0.pdf, p. 6",
    "hpd_sup": ("Supuesto: 20 h de proceso y 4 h de limpieza diaria en una planta pequeña sin línea de respaldo; " + _SD),
    "xP_agrozzi": "Pasta de 30 °Brix de la planta basada en Agrozzi (escenarios/agrozzi.py)",
    "xP_sup": ("Supuesto: grados comerciales habituales de la pasta, 28 a 30 °Brix (hot break) y 36 a 38 °Brix (cold break); "
               "sin documento revisado en la carpeta del proyecto"),
    "hot": "Hot break a 90 °C, dentro de 75 a 96 °C (DIA_Agrozzi_rev0.pdf, p. 48)",
    "cold": ("Supuesto: el cold break calienta el tomate triturado a menor temperatura que el hot break para conservar color y "
             "sabor, con una pasta menos viscosa (Fito, Clemente y Sanz, 1983, comparan concentrados hot break y cold break, "
             "Fito_1983.pdf). Se usa 70 °C, la cota alta del cold break, para que el jugo llegue a la ebullición del MVR (70 °C) "
             "sin calor externo; la temperatura es Supuesto"),
    "tvr": "Venus T1500 de triple efecto con termocompresión (TVR), CFT (2024a), como en la planta basada en Agrozzi",
    "sin_tvr": ("Supuesto: múltiple efecto sin termocompresión, como una línea más antigua o más simple; el motor ya lo calcula "
                "(parámetro tvr del evaporador de múltiple efecto)"),
    "n4": ("Supuesto: una planta muy grande justifica un cuarto efecto para bajar el vapor por t evaporada; el motor calcula N "
           "efectos entre las mismas temperaturas del primero y el último efecto (75 °C y 55,57 °C)"),
    "n4_modelo": ("Supuesto: un cuarto efecto baja el vapor por t evaporada a cambio de más equipo; el motor calcula N efectos entre "
                  "las mismas temperaturas del primero y el último efecto (75 °C y 55,57 °C)"),
}

QUIEBRES = {"hot": "Hot break", "cold": "Cold break"}
EVAPORADORES = {
    "tvr3": "Dos MVR y triple efecto con termocompresión (TVR)",
    "me3": "Dos MVR y triple efecto sin termocompresión",
    "tvr4": "Dos MVR y cuádruple efecto con termocompresión (TVR)",
}
_EVAP_CORTO = {"tvr3": "3 efectos con TVR", "me3": "3 efectos sin TVR", "tvr4": "4 efectos con TVR"}


def _m(id_, brix, quiebre, evap, descripcion, agrozzi=False):
    """Define un modelo de planta de tomate: °Brix, quiebre (hot o cold), tipo de evaporador, temperatura de quiebre y
    número de efectos. Devuelve el diccionario del modelo."""
    corto = f"{brix:.0f} °Brix {quiebre} break, {_EVAP_CORTO[evap]}"
    return dict(id=id_, nombre=f"Pasta {brix:.0f} °Brix, {quiebre} break, {_EVAP_CORTO[evap]}" + (" (como Agrozzi)" if agrozzi else ""),
                corto=corto, brix=float(brix), quiebre=quiebre, T_quiebre=90.0 if quiebre == "hot" else 70.0, evaporador=evap,
                tvr=evap != "me3", N=4 if evap == "tvr4" else 3, descripcion=descripcion)


_MODELOS = [
    _m("hot28_me3", 28, "hot", "me3", "Pasta hot break de 28 °Brix con un evaporador simple, sin termocompresión."),
    _m("hot28_tvr3", 28, "hot", "tvr3", "Pasta hot break de 28 °Brix con triple efecto y termocompresión del vapor."),
    _m("hot30_me3", 30, "hot", "me3", "Pasta hot break de 30 °Brix con triple efecto sin termocompresión."),
    _m("agrozzi", 30, "hot", "tvr3", "El modelo de referencia: pasta hot break de 30 °Brix con triple efecto y termocompresión, como Agrozzi.",
       agrozzi=True),
    _m("hot30_tvr4", 30, "hot", "tvr4", "Pasta hot break de 30 °Brix con un cuarto efecto en el evaporador."),
    _m("cold36_me3", 36, "cold", "me3", "Pasta cold break de 36 °Brix para salsas y kétchup, sin termocompresión."),
    _m("cold36_tvr3", 36, "cold", "tvr3", "Pasta cold break de 36 °Brix con triple efecto y termocompresión."),
    _m("cold36_tvr4", 36, "cold", "tvr4", "Pasta cold break de 36 °Brix con un cuarto efecto en el evaporador."),
    _m("cold38_me3", 38, "cold", "me3", "Pasta cold break de 38 °Brix, la más concentrada, sin termocompresión."),
    _m("cold38_tvr3", 38, "cold", "tvr3", "Pasta cold break de 38 °Brix con triple efecto y termocompresión."),
]
MODELOS = {m["id"]: m for m in _MODELOS}
IDS_MODELOS = tuple(MODELOS)
MODELO_BASE = "agrozzi"


_CLAVES_TAMANO: dict[str, tuple[str, str, str]] = {}


def _t(id_, nombre, season, days, hpd, descripcion, fuente_season, fuente_days, fuente_hpd):
    """Define un tamaño de planta de tomate con su temporada, días, horas por día, media horaria y las fuentes de cada
    valor, y guarda las claves de cita de esas tres fuentes en _CLAVES_TAMANO. Devuelve el diccionario del tamaño."""
    _CLAVES_TAMANO[id_] = (fuente_season, fuente_days, fuente_hpd)
    return dict(id=id_, nombre=nombre, temporada_t=float(season), dias=int(days), horas_dia=float(hpd), descripcion=descripcion,
                media_t_h=float(season) / (int(days) * float(hpd)),
                fuentes=dict(temporada_t=FUENTES[fuente_season], dias=FUENTES[fuente_days], horas_dia=FUENTES[fuente_hpd]))


_TAMANOS = [
    _t("chica", "Chica", 150000, 60, 20, "Un tercio de la temporada de Agrozzi, 60 días y dos turnos y medio (20 h).",
       "season_chica", "days_chica", "hpd_sup"),
    _t("mediana", "Mediana", 450000, 76, 24, "La temporada de Agrozzi: 450.000 t en 76 días y tres turnos.",
       "season_agrozzi", "days_agrozzi", "hpd_agrozzi"),
    _t("grande", "Grande", 900000, 95, 24, "El doble de la temporada de Agrozzi, 95 días y tres turnos.",
       "season_grande", "days_grande", "hpd_agrozzi"),
]
TAMANOS = {t["id"]: t for t in _TAMANOS}
IDS_TAMANOS = tuple(TAMANOS)
TAMANO_BASE = "mediana"
SEP = "|"


def _citas_base() -> dict[str, str]:
    """Citas de ámbito plantas_tomate desde cat_cita; sin catálogo, FUENTES del código (el mismo objeto)."""
    return _CAT.catalogo("cat_cita", _AD.citas_tomate, lambda: FUENTES)


@lru_cache(maxsize=None)
def _tamanos_del_codigo() -> dict[str, dict]:
    """Los tamaños del código con la forma que entrega el adaptador: sin las fuentes y con las claves de cita de cada una."""
    return {t["id"]: {**{k: v for k, v in t.items() if k != "fuentes"}, "citas": _CLAVES_TAMANO[t["id"]]} for t in _TAMANOS}


def modelos() -> dict[str, dict]:
    """Los modelos vigentes (id a diccionario) desde cat_modelo_planta; sin catálogo, MODELOS del código (el mismo objeto)."""
    return _CAT.catalogo("cat_modelo_planta", _AD3.modelos_tomate, lambda: MODELOS)


def ids_modelos() -> tuple[str, ...]:
    """Ids de los modelos en el orden del catálogo."""
    return tuple(modelos())


def variantes_viejas() -> dict[str, dict]:
    """Las 10 variantes antiguas (id a diccionario) desde cat_modelo_planta; sin catálogo, _LEGADAS del código (el mismo objeto)."""
    return _CAT.catalogo("cat_modelo_planta", _AD3.variantes_tomate, lambda: _LEGADAS)


def ids_viejas() -> tuple[str, ...]:
    """Ids de las variantes antiguas en el orden del catálogo."""
    return tuple(variantes_viejas())


def tamanos() -> dict[str, dict]:
    """Los tamaños (id a diccionario con las fuentes) desde cat_tamano_planta y cat_cita; sin catálogo, TAMANOS del código (el mismo objeto)."""
    base = _CAT.catalogo("cat_tamano_planta", _AD3.tamanos_tomate, lambda: None)
    citas_ = _citas_base()
    if base is None and citas_ is FUENTES:
        return TAMANOS
    return _AD3.unida("plantas_tomate.tamanos", (base if base is not None else _tamanos_del_codigo(), citas_),
                      lambda b, c: _AD3.con_fuentes(b, {**FUENTES, **c}, "temporada_t"))


def ids_tamanos() -> tuple[str, ...]:
    """Ids de los tamaños en el orden del catálogo."""
    return tuple(tamanos())


def modelo(modelo_id: str | None) -> dict:
    """El modelo (None da el modelo Agrozzi)."""
    return _PC.buscar_por_id(modelos(), MODELO_BASE, modelo_id, "el modelo de planta de tomate")


def tamano(tamano_id: str | None) -> dict:
    """El tamaño (None da el mediano, el de Agrozzi)."""
    return _PC.buscar_por_id(tamanos(), TAMANO_BASE, tamano_id, "el tamaño de planta de tomate")


def id_compuesta(modelo_id: str | None, tamano_id: str | None = None) -> str:
    """«modelo|tamano» (valida los dos; sin tamaño, el mediano)."""
    return _PC.id_compuesta(sys.modules[__name__], modelo_id, tamano_id)


def _v(id_, nombre, corto, season, days, hpd, brix, quiebre, evap, descripcion):
    """Define una variante de planta de tomate con temporada, días, horas por día, °Brix, quiebre y evaporador.
    Devuelve el diccionario de la variante."""
    return dict(id=id_, nombre=nombre, corto=corto, temporada_t=float(season), dias=int(days), horas_dia=float(hpd),
                brix=float(brix), quiebre=quiebre, T_quiebre=90.0 if quiebre == "hot" else 70.0, evaporador=evap,
                tvr=evap != "me3", N=4 if evap == "tvr4" else 3, descripcion=descripcion)


_VARIANTES = [
    _v("pequena_28", "Planta pequeña de pasta 28 °Brix (30.000 t por temporada)", "Pequeña 28 °Brix", 30000, 60, 20, 28, "hot", "me3",
       "Planta pequeña de dos turnos y medio, pasta hot break de 28 °Brix y evaporador sin termocompresión."),
    _v("pequena_36cb", "Planta pequeña de pasta 36 °Brix cold break (60.000 t por temporada)", "Pequeña 36 °Brix cold break",
       60000, 65, 20, 36, "cold", "me3", "Planta pequeña de pasta cold break de 36 °Brix para salsas y kétchup."),
    _v("mediana_28", "Planta mediana de pasta 28 °Brix (120.000 t por temporada)", "Mediana 28 °Brix", 120000, 70, 24, 28, "hot", "me3",
       "Planta mediana de tres turnos, pasta hot break de 28 °Brix, sin termocompresión."),
    _v("mediana_30", "Planta mediana de pasta 30 °Brix (200.000 t por temporada)", "Mediana 30 °Brix", 200000, 70, 24, 30, "hot", "tvr3",
       "Planta mediana con la misma tecnología de Agrozzi y menos de la mitad de su capacidad."),
    _v("mediana_36cb", "Planta mediana de pasta 36 °Brix cold break (300.000 t por temporada)", "Mediana 36 °Brix cold break",
       300000, 72, 24, 36, "cold", "tvr3", "Planta mediana de pasta cold break de 36 °Brix con termocompresión."),
    _v("agrozzi", "Planta basada en Agrozzi, pasta 30 °Brix (450.000 t por temporada)", "Basada en Agrozzi 30 °Brix",
       450000, 76, 24, 30, "hot", "tvr3", "La planta de referencia: Agrozzi en Teno, con las cifras de Modelo Agrozzi v2."),
    _v("grande_28", "Planta grande de pasta 28 °Brix (550.000 t por temporada)", "Grande 28 °Brix", 550000, 80, 24, 28, "hot", "me3",
       "Planta grande de pasta hot break de 28 °Brix con evaporador sin termocompresión."),
    _v("grande_36cb", "Planta grande de pasta 36 °Brix cold break (650.000 t por temporada)", "Grande 36 °Brix cold break",
       650000, 85, 24, 36, "cold", "tvr3", "Planta grande de pasta cold break de 36 °Brix con termocompresión."),
    _v("muy_grande_30", "Planta muy grande de pasta 30 °Brix, cuádruple efecto (750.000 t por temporada)", "Muy grande 30 °Brix",
       750000, 90, 24, 30, "hot", "tvr4", "Planta muy grande de pasta hot break con un cuarto efecto en el evaporador."),
    _v("muy_grande_36cb", "Planta muy grande de pasta 36 °Brix cold break, cuádruple efecto (900.000 t por temporada)",
       "Muy grande 36 °Brix cold break", 900000, 95, 24, 36, "cold", "tvr4",
       "Planta muy grande de pasta cold break con un cuarto efecto: el doble de la capacidad de Agrozzi."),
]
_LEGADAS = {v["id"]: v for v in _VARIANTES}
IDS = tuple(_LEGADAS)
BASE = "agrozzi"


def _modelo_de(v: dict, modelos_: dict | None = None) -> str:
    """Modelo con los mismos °Brix, quiebre, evaporador y efectos de una variante vieja; sin ninguno igual, el modelo base."""
    lista = (modelos_ or MODELOS).values()
    return next((m["id"] for m in lista if (m["brix"], m["quiebre"], m["tvr"], m["N"]) == (v["brix"], v["quiebre"], v["tvr"], v["N"])), MODELO_BASE)


def _tamano_cercano(toneladas: float, tamanos_: dict | None = None) -> str:
    """Id del tamaño de planta cuya temporada es la más cercana, en escala logarítmica, a las toneladas dadas."""
    import math
    return min((tamanos_ or TAMANOS).values(), key=lambda t: abs(math.log(t["temporada_t"] / toneladas)))["id"]


LEGADAS = {k: (_modelo_de(v), _tamano_cercano(v["temporada_t"])) for k, v in _LEGADAS.items()}
LEGADAS["agrozzi"] = (MODELO_BASE, TAMANO_BASE)


def _armar_legadas(viejas: dict, modelos_: dict, tamanos_: dict) -> dict[str, tuple[str, str]]:
    """Modelo y tamaño más cercano de cada variante antigua, con el modelo y el tamaño base para la id «agrozzi»."""
    d = {k: (_modelo_de(v, modelos_), _tamano_cercano(v["temporada_t"], tamanos_)) for k, v in viejas.items()}
    d["agrozzi"] = (MODELO_BASE, TAMANO_BASE)
    return d


def legadas() -> dict[str, tuple[str, str]]:
    """Traducción de cada id antigua a (modelo, tamaño más cercano) con los modelos, tamaños y variantes del catálogo; sin catálogo, LEGADAS."""
    viejas, modelos_, tamanos_ = variantes_viejas(), modelos(), tamanos()
    if viejas is _LEGADAS and modelos_ is MODELOS and tamanos_ is TAMANOS:
        return LEGADAS
    return _AD3.unida("plantas_tomate.legadas", (viejas, modelos_, tamanos_), _armar_legadas)


class _Variantes(dict):
    """Las 10 variantes de la versión 2 de los proyectos (iteración, len e items); además reconoce con [] y con «in» la id compuesta «modelo|tamano» y el
    id de un modelo solo (tamaño mediano), para que el código (ui/comun.tomate_sesion, p_proyectos, pruebas) siga
    funcionando con las ids."""

    def __contains__(self, k):
        """Indica si la clave es una variante del diccionario o una id compuesta válida."""
        if dict.__contains__(self, k):
            return True
        try:
            return isinstance(k, str) and bool(_compuesta(k))
        except KeyError:
            return False

    def __missing__(self, k):
        """Devuelve la variante para una clave ausente, resolviendo ids compuestas."""
        return variante(k)

    def get(self, k, defecto=None):
        """Variante de la clave k; devuelve el valor por defecto si no existe o la clave no es válida."""
        try:
            return self[k]
        except (KeyError, TypeError):
            return defecto


VARIANTES = _Variantes(_LEGADAS)


def variantes() -> dict:
    """Las variantes antiguas con la búsqueda por id compuesta de _Variantes, desde cat_modelo_planta; sin catálogo, VARIANTES del código."""
    viejas = variantes_viejas()
    return VARIANTES if viejas is _LEGADAS else _AD3.unida("plantas_tomate.variantes", (viejas,), _Variantes)


def es_legada(variante_id: str | None) -> bool:
    """True si es una de las 10 ids de planta (el id «agrozzi» cuenta como vieja y como modelo)."""
    return variante_id in variantes_viejas()


def es_solo_legada(variante_id: str | None) -> bool:
    """True si es una de las 10 idsque no es un modelo (todas menos «agrozzi»): solo existe con las toneladas de antes."""
    return variante_id in variantes_viejas() and variante_id not in modelos()


def separar_id(variante_id: str | None, tamano_id: str | None = None) -> tuple[str, str]:
    """(modelo, tamaño) de cualquier id: compuesta «modelo|tamano», un modelo solo (con tamano_id o el mediano), una id vieja
    (traducción al tamaño más cercano, ver LEGADAS) o None (Agrozzi mediana)."""
    if variante_id is not None and not (isinstance(variante_id, str) and (SEP in variante_id or variante_id in modelos() or variante_id in legadas())):
        raise KeyError(f"No existe el tipo de planta de tomate «{variante_id}». Use un modelo ({', '.join(modelos())}), "
                       f"«modelo{SEP}tamano» o una de las ids de planta ({', '.join(variantes_viejas())})")
    return _PC.separar_id(sys.modules[__name__], variante_id, tamano_id, _traducir_vieja)


def _traducir_vieja(variante_id: str, tamano_id: str | None) -> tuple[str, str] | None:
    """(modelo, tamaño) de una id vieja de planta de tomate (con tamano_id si se da, o el tamaño más cercano); None si no es una id vieja."""
    if variante_id in modelos() or variante_id not in legadas():
        return None
    m, t = legadas()[variante_id]
    return m, tamano(tamano_id)["id"] if tamano_id else t


def traducir(variante_id: str | None) -> tuple[str, str]:
    """Id vieja (o cualquier id) -> (modelo, tamaño más cercano). Solo es aproximada en las toneladas: la id vieja
    sigue dando su planta exacta en variante y crear_escenario."""
    return separar_id(variante_id)


def _compuesta(k: str) -> dict:
    """Variante armada con un modelo y un tamaño (id compuesta o modelo solo). KeyError si no existe."""
    m, t = separar_id(k)
    if k not in modelos() and SEP not in k:
        raise KeyError(k)
    M, T = modelo(m), tamano(t)
    toneladas = f"{T['temporada_t']:,.0f}".replace(",", ".")
    return dict(id=id_compuesta(m, t), modelo=m, tamano=t, legada=False, nombre=f"Planta {T['nombre'].lower()} de pasta {M['corto']} ({toneladas} t por temporada)",
                corto=f"{T['nombre']} {M['corto']}", temporada_t=T["temporada_t"], dias=T["dias"], horas_dia=T["horas_dia"], brix=M["brix"],
                quiebre=M["quiebre"], T_quiebre=M["T_quiebre"], evaporador=M["evaporador"], tvr=M["tvr"], N=M["N"],
                descripcion=f"{M['descripcion']} Tamaño {T['nombre'].lower()}: {T['descripcion']}")


def variante(variante_id: str | None) -> dict:
    """La planta de tomate de una id: una de las 10 ids, la id compuesta «modelo|tamano» o un modelo solo (tamaño
    mediano). None da la planta basada en Agrozzi. El dict trae temporada_t, dias, horas_dia, brix, quiebre, T_quiebre, evaporador,
    tvr, N, nombre, corto y descripcion, más modelo y tamano (en una id vieja, el tamaño más cercano)."""
    k = BASE if variante_id is None else variante_id
    viejas = variantes_viejas()
    if isinstance(k, str) and k in viejas:
        return dict(viejas[k], modelo=legadas()[k][0], tamano=legadas()[k][1], legada=True)
    try:
        if isinstance(k, str) and (k in modelos() or SEP in k):
            return _compuesta(k)
    except KeyError as e:
        raise KeyError(f"No existe el tipo de planta de tomate «{variante_id}»: {e.args[0]}") from None
    raise KeyError(f"No existe el tipo de planta de tomate «{variante_id}». Use un modelo ({', '.join(modelos())}), "
                   f"«modelo{SEP}tamano» o una de las ids de planta ({', '.join(viejas)})")


def es_base(variante_id: str | None) -> bool:
    """True si la planta es exactamente la de Agrozzi (id «agrozzi» o «agrozzi|mediana»)."""
    v = variante(variante_id)
    return v["id"] in (BASE, id_compuesta(MODELO_BASE, TAMANO_BASE))


def capacidad_media_t_h(variante_id: str | None) -> float:
    """T/h de tomate fresco en promedio de la temporada = temporada / (días × horas por día)."""
    v = variante(variante_id)
    return v["temporada_t"] / (v["dias"] * v["horas_dia"])


def citas() -> dict[str, str]:
    """Citas cortas de las plantas de tomate desde cat_cita (ámbito plantas_tomate); sin catálogo, FUENTES del código. Una cita que el
    catálogo no trae conserva la del código."""
    return {**FUENTES, **_citas_base()}


def _claves_de_modelo(m: dict) -> dict[str, str]:
    """Clave de cita de los °Brix, el quiebre y el evaporador de un modelo según sus valores (la regla del código)."""
    evap = "tvr" if m["evaporador"] == "tvr3" else "sin_tvr" if m["evaporador"] == "me3" else "n4_modelo"
    return dict(brix="xP_agrozzi" if m["brix"] == 30 else "xP_sup", quiebre=m["quiebre"], evaporador=evap)


def _claves_de_variante(v: dict) -> dict[str, str]:
    """Clave de cita de los seis valores de una variante antigua según sus valores (la regla del código)."""
    base = v["id"] == BASE
    evap = "tvr" if v["evaporador"] == "tvr3" else "sin_tvr" if v["evaporador"] == "me3" else "n4"
    return dict(temporada_t="season_agrozzi" if base else "season_sup", dias="days_agrozzi" if base else "days_sup",
                horas_dia="hpd_agrozzi" if v["horas_dia"] == 24 else "hpd_sup", brix="xP_agrozzi" if v["brix"] == 30 else "xP_sup",
                quiebre=v["quiebre"], evaporador=evap)


def _textos(claves: dict, orden: tuple[str, ...]) -> dict[str, str]:
    """Texto de cada cita por su clave, en el orden dado; una clave que no está en las citas se muestra tal cual."""
    F = citas()
    return {k: F.get(claves[k], claves[k]) for k in orden}


def fuentes_modelo(modelo_id: str | None) -> dict:
    """Fuente o Supuesto de cada parámetro del modelo: °Brix, quiebre y evaporador. Las claves de cita salen de cat_modelo_planta; el
    modelo que la tabla no trae usa la regla del código."""
    m = modelo(modelo_id)
    tabla_ = _CAT.catalogo("cat_modelo_planta", _AD3.citas_de_modelos_tomate, lambda: {})
    return _textos({**_claves_de_modelo(m), **tabla_.get(m["id"], {})}, ("brix", "quiebre", "evaporador"))


def fuentes_tamano(tamano_id: str | None) -> dict:
    """Fuente o Supuesto de cada parámetro del tamaño: tomate por temporada, días y horas por día."""
    return dict(tamano(tamano_id)["fuentes"])


def fuentes(variante_id: str | None) -> dict:
    """Fuente o Supuesto de cada parámetro de la planta (id vieja, compuesta o modelo solo)."""
    v = variante(variante_id)
    if not v["legada"]:
        return dict(fuentes_tamano(v["tamano"]), **fuentes_modelo(v["modelo"]))
    tabla_ = _CAT.catalogo("cat_modelo_planta", _AD3.citas_de_variantes_tomate, lambda: {})
    return _textos({**_claves_de_variante(v), **tabla_.get(v["id"], {})}, ("temporada_t", "dias", "horas_dia", "brix", "quiebre", "evaporador"))


def kw_escenario(variante_id: str | None) -> dict:
    """Argumentos de escenarios/agrozzi.crear para la planta (los nombres de agrozzi.BASE)."""
    v = variante(variante_id)
    return dict(season=v["temporada_t"], days=v["dias"], hpd=v["horas_dia"], xP=v["brix"] / 100.0, Thb=v["T_quiebre"],
                tvr=v["tvr"], N=v["N"])


def crear_escenario(variante_id: str | None = None, capacidades: bool = True):
    """Planta calculada: escenarios/agrozzi.crear con los parámetros de la planta (id vieja, compuesta o modelo solo). El modelo
    «agrozzi» con el tamaño «mediana» es exactamente agrozzi.crear."""
    from ..escenarios import agrozzi as A
    v = variante(variante_id)
    pl = A.crear(capacidades=capacidades, **kw_escenario(variante_id))
    _PC.nombrar_si_no_es_base(pl, v, es_base(v["id"]))
    ajustar_nombres(pl, variante_id)
    return pl


def ajustar_nombres(pl, variante_id: str | None) -> None:
    """En las plantas cold break, el calentador de inactivación enzimática se llama «cold break» (el equipo es el mismo)."""
    v = variante(variante_id)
    if v["quiebre"] != "cold":
        return
    for e in pl.equipos.values():
        if e.tipo == "hot_break":
            e.nombre = f"Cold break ({v['T_quiebre']:.0f} °C)"


def tabla() -> list[dict]:
    """Las 10 idscon su capacidad (para el informe y la pantalla)."""
    return [dict(id=k, nombre=v["nombre"], temporada_t=v["temporada_t"], dias=v["dias"], horas_dia=v["horas_dia"],
                 media_t_h=capacidad_media_t_h(k), brix=v["brix"], quiebre=QUIEBRES[v["quiebre"]], T_quiebre=v["T_quiebre"],
                 evaporador=EVAPORADORES[v["evaporador"]]) for k, v in variantes_viejas().items()]


def tabla_modelos() -> list[dict]:
    """Los 10 modelos con sus °Brix, quiebre, evaporador y la fuente de cada parámetro."""
    return [dict(id=m["id"], nombre=m["nombre"], brix=m["brix"], quiebre=QUIEBRES[m["quiebre"]], T_quiebre=m["T_quiebre"],
                 evaporador=EVAPORADORES[m["evaporador"]], efectos=m["N"], tvr=m["tvr"], fuentes=fuentes_modelo(m["id"]))
            for m in modelos().values()]


def tabla_tamanos() -> list[dict]:
    """Los 3 tamaños con su tomate por temporada, días, horas por día, t/h media y la fuente de cada parámetro."""
    return [dict(id=t["id"], nombre=t["nombre"], temporada_t=t["temporada_t"], dias=t["dias"], horas_dia=t["horas_dia"],
                 media_t_h=t["media_t_h"], fuentes=dict(t["fuentes"])) for t in tamanos().values()]


def combinaciones() -> list[str]:
    """Las 30 plantas modelo × tamaño como ids compuestas, en el orden del catálogo."""
    return _PC.combinaciones(sys.modules[__name__])
