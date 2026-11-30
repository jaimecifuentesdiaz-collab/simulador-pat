# Título: Generador de la referencia de la etapa 4b de los catálogos (línea de tomate, caldera a gas y planta basada en Agrozzi)
"""Genera el diccionario de referencia de la etapa 4b: parámetros por defecto de cada tipo de equipo de la línea de tomate y de la caldera a
gas, balances de la planta basada en Agrozzi con sus variantes (sin capacidades, sin termocompresión, cuatro efectos, sin flash, otra
temperatura de quiebre, otra temporada, otro °Brix, otra razón de arrastre y otro rendimiento del compresor), sus tres cifras de
referencia con repr, las 40 plantas de tomate de catalogos/plantas_tomate.py, los escenarios de agar con la caldera a gas, una caldera
sola, los kW por t/h de referencia_equipos, el desafío de tomate, las plantillas, las plantas automáticas de los diez tipos de planta, la
ida y vuelta por diccionario y lo que entregan las funciones con una planta vacía. Solo usa los nombres públicos que existían antes de la
etapa, para que se pueda correr contra el código original.

Cada número se guarda con el nombre de su tipo de Python y con repr, así la comparación es bit a bit; las estructuras grandes se
comparan por su huella sha256, que incluye el orden de las claves. La referencia (tests/referencia/catalogos_etapa4b.json) se generó con
el código de antes de la etapa 4b (27-11-2026). Para regenerarla a propósito: python3 catalogos_etapa4b_generador.py --guardar"""
import json
from pathlib import Path

from catalogos_etapa2_generador import diferencias
from catalogos_etapa4a_generador import _parametros, _resultado, equipos_de_planta, huella, intento, plano

RUTA_REFERENCIA = Path(__file__).resolve().parent / "referencia" / "catalogos_etapa4b.json"
MODULOS_EQUIPOS = ("pat_sim.catalogos.tomate", "pat_sim.catalogos.servicios")
VARIANTES_AGROZZI = {
    "base": {}, "sin_capacidades": dict(capacidades=False), "sin_tvr": dict(tvr=False), "cuatro_efectos": dict(N=4),
    "sin_flash": dict(flash=False), "quiebre_95": dict(Thb=95.0), "otra_temporada": dict(season=500000.0, days=80),
    "pasta_28": dict(xP=0.28), "arrastre_05": dict(Ra=0.5), "compresor_075": dict(etaMVR=0.75),
}
DEMANDAS_CALDERA = (0.0, 1000.0, 15956.003289473681)
TIPOS_KW = ("hot_break", "esterilizador", "caldera_gas", "refinadora")


def tipos_de_equipo() -> dict:
    """Parámetros por defecto de un equipo nuevo de cada tipo de la línea de tomate y de la caldera a gas, sin huella."""
    from pat_sim.catalogos.registro import TIPOS
    return {t: plano(_parametros(c("X1").params)) for t, c in TIPOS.items() if c.__module__ in MODULOS_EQUIPOS}


def _planta(pl) -> dict:
    """Equipos, resumen del Capítulo 1, resumen de la planta, globales y parámetros de partida de una planta de tomate."""
    from pat_sim.escenarios import agrozzi
    from pat_sim.motor.resumen import resumen_planta
    return dict(equipos=equipos_de_planta(pl), resumen=intento(agrozzi.resumen, pl), planta=intento(resumen_planta, pl),
                globales=plano(pl.globales), p=plano(getattr(pl, "_p", None)), especs=plano([vars(e) for e in pl.especs]))


def agrozzi_y_variantes() -> dict:
    """Balances de la planta basada en Agrozzi y de sus variantes, con las tres cifras de referencia de la base guardadas con repr."""
    from pat_sim.escenarios import agrozzi
    salida = {k: _planta(agrozzi.crear(**kw)) for k, kw in VARIANTES_AGROZZI.items()}
    r = agrozzi.resumen(agrozzi.crear())
    salida["cifras"] = plano(dict(cascada=r["cascada"], pinch=r["pinch"], Qhb=r["Qhb"], gas_base=r["gas_base"], gas_cascada=r["gas_cascada"]))
    salida["base_constante"] = plano(agrozzi.BASE)
    return salida


def plantas_de_tomate() -> dict:
    """Huella de cada una de las 30 plantas modelo por tamaño y de las 10 ids viejas de catalogos/plantas_tomate.py."""
    from pat_sim.catalogos import plantas_tomate as PT
    return {v: huella(_planta(PT.crear_escenario(v))) for v in list(PT.combinaciones()) + list(PT.ids_viejas())}


def agar_con_caldera() -> dict:
    """Balances del escenario de agar (que usa la caldera a gas) y de sus 30 plantas modelo por tamaño."""
    from pat_sim.catalogos import plantas_agar as PA
    from pat_sim.escenarios import agar
    salida = dict(base=equipos_de_planta(agar.crear()), sin_capacidades=equipos_de_planta(agar.crear(capacidades=False)))
    salida.update({v: huella(equipos_de_planta(PA.crear_escenario(v))) for v in PA.combinaciones()})
    return salida


def caldera_sola() -> dict:
    """Balance de una caldera a gas nueva con tres demandas de vapor, su rendimiento sobre el poder calorífico superior y el gas de una
    temporada."""
    from pat_sim.catalogos.servicios import CalderaGas
    from pat_sim.motor import economia as eco
    salida = {}
    for q in DEMANDAS_CALDERA:
        c = CalderaGas("D1")
        salida[repr(q)] = dict(balance=_resultado(c.calcular({"_demanda_vapor_kW": q})), eta=plano(c.eta_pcs), gas=plano(eco.gas(q, 1824.0, c)))
    return salida


def otros_consumidores() -> dict:
    """kW por t/h de referencia_equipos, desafío de tomate del mantenedor, plantillas y ejemplos, e ida y vuelta por diccionario."""
    from pat_sim.catalogos import registro
    from pat_sim.datos import mantenedor, referencia_equipos as RE
    from pat_sim.escenarios import agrozzi, plantillas
    pl = agrozzi.crear()
    vuelta = registro.planta_desde_dict(pl.a_dict())
    vuelta.resolver()
    return dict(kw=plano({t: RE.kw_por_t_h(t) for t in TIPOS_KW}), desafio=intento(mantenedor.desafio_agrozzi),
                plantillas={p.clave: intento(lambda c=p.clave: equipos_de_planta(plantillas.cargar(c))) for p in plantillas.listar("tomate")},
                vuelta=equipos_de_planta(vuelta), dict_planta=huella(pl.a_dict()))


def sintesis() -> dict:
    """Plantas automáticas de los diez tipos de planta (con equipos de tomate y caldera a gas en varias), sin y con alternativas."""
    from pat_sim.catalogos import plantas_genericas as PG
    from pat_sim.motor import sintesis as SI
    salida = {}
    for pid in PG.PLANTAS:
        salida[pid] = dict(sin=intento(lambda: equipos_de_planta(SI.armar_planta(pid, alternativas=False))),
                           con=intento(lambda: equipos_de_planta(SI.armar_planta(pid, alternativas=True))))
    return salida


def planta_vacia() -> dict:
    """Lo que entregan los resúmenes, las capacidades y la ida y vuelta con una planta de tomate sin equipos."""
    from pat_sim.catalogos import registro
    from pat_sim.escenarios import agrozzi, capacidades as CA
    from pat_sim.motor.planta import Planta
    from pat_sim.motor.resumen import resumen_planta
    pl = Planta("Planta vacía", "tomate")
    return dict(resumen=intento(agrozzi.resumen, pl), planta=intento(resumen_planta, pl), capacidades=intento(CA.aplicar, pl),
                resolver=intento(lambda: pl.resolver().a_dict()), vuelta=intento(lambda: registro.planta_desde_dict(pl.a_dict()).a_dict()))


def generar() -> dict:
    """Todo lo que la etapa 4b debe dejar igual, como un diccionario que se puede guardar en JSON."""
    ref = dict(tipos=tipos_de_equipo(), agrozzi=agrozzi_y_variantes(), tomate=plantas_de_tomate(), agar=agar_con_caldera(),
               caldera=caldera_sola(), otros=otros_consumidores(), sintesis=sintesis(), vacia=planta_vacia())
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
