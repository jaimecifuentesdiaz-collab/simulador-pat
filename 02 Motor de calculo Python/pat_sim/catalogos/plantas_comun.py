# Título: Funciones comunes de los catálogos de plantas de tomate y de agar
"""Funciones comunes de plantas_tomate.py y plantas_agar.py.

Ambos catálogos arman sus plantas como «modelo × tamaño»: buscan un modelo o un tamaño por su id (con un valor base si no se da),
componen la id «modelo|tamano», listan todas las combinaciones y renombran la planta calculada cuando no es la base. Aquí queda lo
que es igual en los dos; cada catálogo conserva sus datos, sus fuentes y su manera de crear el escenario. No usa Streamlit.
"""
from __future__ import annotations


def buscar_por_id(catalogo: dict, base: str, ident, que: str) -> dict:
    """Entrada de catalogo con la id dada (la base si ident es None). Con una id desconocida lanza KeyError que nombra lo buscado
    (que: «el modelo de planta de agar», «el tamaño de planta de tomate») y las ids válidas."""
    k = base if ident is None else ident
    if k not in catalogo:
        raise KeyError(f"No existe {que} «{ident}». Use uno de: {', '.join(catalogo)}")
    return catalogo[k]


def id_compuesta(mod, modelo_id: str | None, tamano_id: str | None = None) -> str:
    """«modelo|tamano» con el módulo de catálogo mod (valida los dos; sin tamaño, el base)."""
    return f"{mod.modelo(modelo_id)['id']}{mod.SEP}{mod.tamano(tamano_id)['id']}"


def combinaciones(mod) -> list[str]:
    """Todas las ids compuestas modelo × tamaño del módulo mod, en el orden de su catálogo."""
    return [mod.id_compuesta(m, t) for m in mod.ids_modelos() for t in mod.ids_tamanos()]


def nombrar_si_no_es_base(pl, v: dict, es_base: bool) -> None:
    """Pone en la planta el nombre de la variante v cuando no es la planta base (que conserva el nombre del escenario)."""
    if not es_base:
        pl.nombre = v["nombre"]


def separar_id(mod, variante_id, tamano_id: str | None = None, vieja=None) -> tuple[str, str]:
    """(modelo, tamaño) de una id compuesta «modelo|tamano», de un modelo solo (con tamano_id o el mediano) o de None (el modelo base
    de mod). vieja(variante_id, tamano_id), si se da, traduce las ids de versiones anteriores y devuelve None cuando no es una."""
    if variante_id is None:
        return mod.MODELO_BASE, mod.tamano(tamano_id)["id"]
    if isinstance(variante_id, str) and mod.SEP in variante_id:
        m, t = variante_id.split(mod.SEP, 1)
        return mod.modelo(m)["id"], mod.tamano(t)["id"]
    traducida = vieja(variante_id, tamano_id) if vieja else None
    if traducida:
        return traducida
    return mod.modelo(variante_id)["id"], mod.tamano(tamano_id)["id"]
