# Título: Base común de la elección de equipos y de auxiliares
"""Base común de la elección de equipos reales (motor/eleccion_viva.py) y de equipos auxiliares (motor/eleccion_auxiliares.py).

Reúne lo que ambos módulos hacían igual: ejecutar un cambio con un paso de deshacer, leer una posición del lienzo, decidir si una
capacidad calza con lo que pide el destino, buscar un candidato por su identificador y armar las acciones «generar» y «quitar»
con su mensaje. Cada módulo conserva lo propio (cómo se guarda la elección y qué candidatos tiene). Las funciones reciben el
estado como argumento; no usa Streamlit.
"""
from __future__ import annotations

from .formato import numero_finito as _num
from . import lienzo as LZ

CALZA = 0.20


def con_historial(pl, hist, etiqueta: str, cambio) -> dict:
    """Ejecuta cambio(pl) y, si la planta cambió, apila el estado anterior con su etiqueta (un solo paso de deshacer).
    Devuelve {ok, cambio, mensaje, valor} con valor lo que devolvió cambio."""
    antes = LZ.instantanea(pl)
    valor = cambio(pl)
    cambio_ok = LZ.instantanea(pl) != antes
    if cambio_ok and hist is not None:
        hist.apilar(antes, etiqueta)
    return dict(ok=True, cambio=cambio_ok, mensaje=None, valor=valor)


def posicion(pos, minimo: float | None = 0.0) -> tuple[float, float] | None:
    """(x, y) de una posición {x, y} del lienzo, o None si no viene o no es numérica. Con minimo (los equipos), no baja de ese valor; un
    auxiliar (minimo None) puede quedar a la izquierda o arriba del primer equipo."""
    if not isinstance(pos, dict):
        return None
    x, y = _num(pos.get("x")), _num(pos.get("y"))
    if x is None or y is None:
        return None
    return (x, y) if minimo is None else (max(minimo, x), max(minimo, y))


def calza(capacidad_total, requerida, unidad: str = "", tol: float = CALZA) -> tuple[bool, str]:
    """¿La capacidad de las k unidades en operación calza con lo que pide el destino (±tol)? Devuelve (calza, motivo en palabras)."""
    cap, req = _num(capacidad_total), _num(requerida)
    if cap is None or req is None or req <= 0 or cap <= 0:
        return False, "no se conoce la capacidad que necesita"
    r = cap / req
    if abs(r - 1.0) <= tol + 1e-9:
        return True, ""
    f = lambda v: f"{v:,.{0 if (v >= 100 or abs(v - round(v)) < 1e-9) else 1}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    u = f" {unidad}" if unidad else ""
    if r < 1:
        return False, (f"entrega {f(cap)}{u} y necesita {f(req)}{u}: le falta un {f(100 * (1 - r))} % (se acepta hasta "
                       f"{f(100 * tol)} % de diferencia)")
    return False, (f"entrega {f(cap)}{u} y necesita {f(req)}{u}: queda un {f(100 * (r - 1))} % sobredimensionado (se acepta hasta "
                   f"{f(100 * tol)} % de diferencia)")


def buscar_en_listas(listas, cid: str) -> dict | None:
    """Candidato con identificador cid entre varias listas de candidatos; None si no existe."""
    for cs in listas:
        for c in cs or []:
            if c.get("id") == cid:
                return c
    return None


def generar_con_historial(pl, hist, mejores: dict, etiqueta: str, cambio, mensajes: dict, n: int | None = None) -> dict:
    """«Generar automáticamente»: aplica la mejor opción de cada elemento de mejores con cambio(pl), en un solo paso de deshacer.
    mensajes trae «vacio» (sin candidatos), «ok» y «igual» (usan {n}). n es la cantidad de elegidos; si falta, lo que devuelve cambio."""
    if not mejores:
        return dict(ok=False, cambio=False, n=0, mensaje=mensajes["vacio"])
    r = con_historial(pl, hist, etiqueta, cambio)
    r["n"] = int(r["valor"] or 0) if n is None else n
    r["mensaje"] = mensajes["ok"].format(n=r["n"]) if r["cambio"] else mensajes["igual"]
    return r


def quitar_con_historial(pl, hist, etiqueta: str, quitar, mensajes: dict) -> dict:
    """Quita las elecciones con quitar(pl) y un paso de deshacer; mensajes trae «ok» (había algo que quitar) y «igual»."""
    r = con_historial(pl, hist, etiqueta, quitar)
    r["mensaje"] = mensajes["ok"] if r["cambio"] else mensajes["igual"]
    return r


def resultado_evento(r: dict) -> dict:
    """Resultado de un evento del lienzo a partir del de una acción: {ok, mensaje, recalcular=False}."""
    return dict(ok=r["ok"], mensaje=r.get("mensaje"), recalcular=False)


def evento_elegir(d: dict, c: dict | None, clave: str, mensaje_otro, destino, directo) -> dict:
    """Evento «elegir» común a la Planta real y a Equipos auxiliares. c es el candidato ya buscado (None si no está en la lista);
    clave, el campo del candidato que dice su objetivo («equipo» o «objetivo»); mensaje_otro(c), el aviso cuando se suelta en
    otro objetivo; destino(c, dest) y directo(c), lo que se hace al soltarlo sobre otro elemento o en un lugar libre."""
    if c is None:
        return dict(ok=False, mensaje="El candidato ya no está en la lista: vuelva a elegirlo.", recalcular=False)
    objetivo = c.get(clave)
    if d.get("objetivo") and d["objetivo"] != objetivo:
        return dict(ok=False, mensaje=mensaje_otro(c), recalcular=False)
    dest = d.get("destino")
    if dest and dest != objetivo:
        return destino(c, dest)
    return directo(c)


def aplicado_en_destino(r: dict, motivo: str, dest: str, complemento: str) -> dict:
    """Resultado de aplicar un candidato adaptado a otro elemento (dest): suma al mensaje el aviso «No calza» si hubo motivo."""
    msg = r["mensaje"] + (f" No calza: {motivo}; la advertencia lo marca si no alcanza {complemento}." if motivo and r["ok"] else "")
    return dict(ok=r["ok"], mensaje=msg, recalcular=False, id=dest)
