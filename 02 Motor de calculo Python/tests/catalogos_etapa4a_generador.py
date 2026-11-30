# Título: Generador de la referencia de la etapa 4a de los catálogos (equipos de biomasa y agar, escenarios, temporada, dinámico y layout)
"""Genera el diccionario de referencia de la etapa 4a: parámetros por defecto de cada tipo de equipo de biomasa, agar y genérico de la
ISO 10628, balances de los escenarios de pellet, chip, leña y agar (y de la planta basada en Agrozzi como control), capacidades de
partida, temporada (llegadas, cola y programa), modelo dinámico (arranque, parada y secado por cargas) y layout (dimensiones,
posiciones, tuberías y red eléctrica), además de lo que entregan esas funciones con una planta vacía. Solo usa los nombres públicos que
existían antes de la etapa, para que se pueda correr contra el código original.

Cada número se guarda con el nombre de su tipo de Python y con repr, así la comparación es bit a bit; las estructuras grandes se
comparan por su huella sha256, que incluye el orden de las claves. La referencia (tests/referencia/catalogos_etapa4a.json) se generó con
el código de antes de la etapa 4a (27-11-2026). Para regenerarla a propósito: python3 catalogos_etapa4a_generador.py --guardar"""
import dataclasses
import hashlib
import json
from pathlib import Path

from catalogos_etapa2_generador import diferencias, redondear

RUTA_REFERENCIA = Path(__file__).resolve().parent / "referencia" / "catalogos_etapa4a.json"
RUBROS = ("pellet", "chip", "lena", "agar")
MODULOS_EQUIPOS = ("pat_sim.catalogos.biomasa", "pat_sim.catalogos.agar", "pat_sim.catalogos.iso_generico")
RUBROS_VACIOS = ("pellet", "chip", "lena", "agar", "tomate", "general")


def plano(x):
    """Valor anidado listo para JSON con el tipo de cada número y el orden de cada diccionario (lista de pares)."""
    if isinstance(x, bool):
        return ["bool", x]
    if isinstance(x, int):
        return ["int", x]
    if isinstance(x, float):
        return [type(x).__name__, repr(float(x))]
    if x is None or isinstance(x, str):
        return x
    if isinstance(x, dict):
        return [[plano(k), plano(v)] for k, v in x.items()]
    if isinstance(x, (list, tuple, set, frozenset)):
        return [type(x).__name__] + [plano(v) for v in (sorted(x, key=repr) if isinstance(x, (set, frozenset)) else x)]
    if dataclasses.is_dataclass(x):
        return [type(x).__name__, plano(vars(x))]
    return [type(x).__name__, str(x)]


def huella(x) -> str:
    """sha256 del valor plano en JSON, con el orden de las claves y los decimales redondeados (tolerancia entre entornos)."""
    return hashlib.sha256(json.dumps(redondear(plano(x)), ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def intento(f, *args, **kwargs):
    """Huella del resultado de f, o el tipo y el mensaje de la excepción que levanta."""
    try:
        return huella(f(*args, **kwargs))
    except Exception as e:
        return ["error", type(e).__name__, str(e)]


def _parametros(params: dict) -> list:
    """Cada parámetro de un equipo con su valor tipado, unidad, categoría, fuente, justificación y rango, en su orden."""
    return [[k, plano(p.valor), p.nombre, p.unidad, p.categoria, p.fuente, p.justificacion, plano(p.minimo), plano(p.maximo)]
            for k, p in params.items()]


def _resultado(r) -> list | None:
    """Balance de un equipo: salidas, servicios, residuales, sumideros, energías, detalle y avisos."""
    if r is None:
        return None
    return plano([r.salidas, r.servicios, r.residuales, r.sumideros, r.energia_in, r.energia_out, r.detalle, r.avisos])


def equipos_de_planta(pl) -> dict:
    """Huella de los parámetros y del balance de cada equipo de una planta, por su id."""
    return {k: huella([e.tipo, e.nombre, e.x, e.y, _parametros(e.params), _resultado(e.resultado)]) for k, e in pl.equipos.items()}


def tipos_de_equipo() -> dict:
    """Parámetros por defecto de un equipo nuevo de cada tipo de biomasa, agar y genérico de la ISO 10628."""
    from pat_sim.catalogos.registro import TIPOS
    return {t: huella(_parametros(c("X1").params)) for t, c in TIPOS.items() if c.__module__ in MODULOS_EQUIPOS}


def _modulo(rubro: str):
    """Módulo del escenario de un rubro (agrozzi para tomate)."""
    import importlib
    return importlib.import_module(f"pat_sim.escenarios.{'agrozzi' if rubro == 'tomate' else rubro}")


def balances() -> dict:
    """Balances de los escenarios con y sin capacidades y con una producción distinta: equipos, resumen corto y resumen de la planta."""
    from pat_sim.escenarios import biomasa_comun
    from pat_sim.motor.resumen import resumen_planta
    salida = {}
    for rubro in RUBROS:
        mod = _modulo(rubro)
        pl, sin = mod.crear(), mod.crear(capacidades=False)
        otra = mod.crear(produccion=float(mod.BASE["produccion"]) * 1.3)
        salida[rubro] = dict(equipos=equipos_de_planta(pl), sin_capacidades=equipos_de_planta(sin), otra=equipos_de_planta(otra),
                             corto=plano(getattr(mod, "resumen_corto", biomasa_comun.resumen_corto)(pl)), resumen=huella(resumen_planta(pl)), globales=plano(pl.globales),
                             p=plano(getattr(pl, "_p", None)))
    return salida


def _temporada_de(pl) -> dict:
    """Supuestos, datos, capacidad, curva, programa y llegadas de la temporada de una planta."""
    from pat_sim.motor import temporada as T
    prog = T.programa_temporada(pl)
    return dict(supuestos=plano(T.supuestos(pl)), datos=intento(T.datos_planta, pl), capacidad=intento(T.capacidad_linea, pl),
                curva=intento(T.curva_llegada, pl), programa=huella(prog), gantt=huella(T.gantt_svg(prog)),
                llegadas=intento(T.llegadas_temporada, pl, semilla=3), llegadas_camion=intento(T.llegadas_temporada, pl, semilla=1, camion_t=12.0))


def _dinamico_de(pl) -> dict:
    """Supuestos, arranque y parada y secado por cargas del modelo dinámico de una planta."""
    from pat_sim.motor import dinamico as DI
    return dict(supuestos=plano(DI.supuestos(pl)), arranque=intento(DI.arranque_parada, pl),
                arranque_cambio=intento(DI.arranque_parada, pl, ganancia=2.0), cargas=intento(DI.secado_cargas_planta, pl),
                cargas_cambio=intento(DI.secado_cargas_planta, pl, Xc=0.4))


def _layout_de(pl) -> dict:
    """Dimensiones, propuesta de posiciones y estado completo del layout de una planta."""
    from pat_sim.motor import layout as LA
    return dict(dimensiones=intento(LA.dimensiones_planta, pl), propuesta=intento(LA.proponer_layout, pl),
                estado=intento(LA.estado_layout, pl), familias={k: LA.familia(e) for k, e in pl.equipos.items()})


def temporada_dinamico_layout() -> dict:
    """Temporada, modelo dinámico y layout de los cuatro escenarios y de la planta basada en Agrozzi."""
    salida = {}
    for rubro in RUBROS + ("tomate",):
        pl = _modulo(rubro).crear()
        salida[rubro] = dict(temporada=_temporada_de(pl), dinamico=_dinamico_de(pl), layout=_layout_de(pl))
    return salida


def planta_vacia() -> dict:
    """Lo que entregan capacidades, temporada, modelo dinámico y layout con una planta sin equipos de cada rubro."""
    from pat_sim.escenarios import capacidades as CA
    from pat_sim.motor import dinamico as DI, layout as LA, temporada as T
    from pat_sim.motor.planta import Planta
    salida = {}
    for rubro in RUBROS_VACIOS:
        pl = Planta("Planta vacía", rubro)
        salida[rubro] = dict(capacidades=intento(CA.aplicar, pl), temporada=plano(T.supuestos(pl)), datos=intento(T.datos_planta, pl),
                             programa=intento(T.programa_temporada, pl), llegadas=intento(T.llegadas_temporada, pl),
                             dinamico=plano(DI.supuestos(pl)), arranque=intento(DI.arranque_parada, pl),
                             cargas=intento(DI.secado_cargas_planta, pl), dimensiones=intento(LA.dimensiones_planta, pl),
                             propuesta=intento(LA.proponer_layout, pl), estado=intento(LA.estado_layout, pl))
    return salida


def sintesis() -> dict:
    """Planta automática de un tipo con balance simplificado (alimentación genérica y equipos simple_), con sus balances."""
    from pat_sim.motor import sintesis as SI
    return {pid: equipos_de_planta(SI.armar_planta(pid, alternativas=False)) for pid in ("jugo_manzana", "agar", "pellet")}


def generar() -> dict:
    """Todo lo que la etapa 4a debe dejar igual, como un diccionario que se puede guardar en JSON."""
    ref = dict(tipos=tipos_de_equipo(), balances=balances(), rubros=temporada_dinamico_layout(), vacia=planta_vacia(), sintesis=sintesis())
    return json.loads(json.dumps(ref, ensure_ascii=False, sort_keys=True))


def referencia() -> dict:
    """La referencia guardada, leída del JSON."""
    return json.loads(RUTA_REFERENCIA.read_text(encoding="utf-8"))


if __name__ == "__main__":
    import sys
    if "--guardar" in sys.argv:
        RUTA_REFERENCIA.write_text(json.dumps(generar(), ensure_ascii=False, sort_keys=True, indent=0) + "\n", encoding="utf-8")
        print("Referencia guardada en", RUTA_REFERENCIA)
    else:
        malas = diferencias(generar(), referencia())
        print("Sin diferencias con la referencia" if not malas else "\n".join(malas))
