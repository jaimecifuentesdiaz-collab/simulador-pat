# Título: Franja del proceso de diseño iterativo
"""Franja del proceso de diseño iterativo: las nueve etapas como pasos numerados arriba de cada pantalla.

Gris: pendiente; verde: hecha; naranjo: por revisar (cambió una etapa anterior); la etapa actual va resaltada con borde oscuro.
Cada paso es un botón que lleva a la primera pantalla de la etapa. «Etapa anterior» y «Etapa siguiente» recorren el proceso.
Desde app.py, después de la barra lateral y antes de mostrar la pantalla: FL.barra(ss.pagina, PAGINAS)
si la pantalla de construcción de la etapa actual (o de una anterior) tiene errores de diseño según el validador
(ui/validacion.py), «Etapa siguiente» y los pasos de las etapas siguientes quedan deshabilitados; volver atrás siempre se puede.
"""
from __future__ import annotations
import streamlit as st
from pat_sim.motor import flujo as F

_COLOR = {F.PENDIENTE: ("#e4e6e5", "#555555", "#c9ccca"), F.HECHA: ("#d6efe2", "#14583f", "#1b7a5a"),
          F.POR_REVISAR: ("#fde3c4", "#8a4b00", "#e0891a")}

def _css(est: dict, actual) -> str:
    """Arma el CSS de la franja de pasos: tamaño de los botones y color de cada paso según su estado, con borde destacado en el paso actual."""
    r = ['div[class*="st-key-flujo_"] button{min-height:1.85rem;padding:0.1rem 0.3rem;line-height:1.1}',
         'div[class*="st-key-flujo_"] button p{font-size:0.78rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
         'div[class*="st-key-flujo_"]{margin:0}',
         'div.st-key-flujo_franja [data-testid="stHorizontalBlock"]{gap:0.25rem;margin-bottom:0.2rem}']
    for n, e in est.items():
        f, l, b = _COLOR[e]
        borde = f"2px solid #1f2a26;box-shadow:0 0 0 1px #1f2a26;font-weight:700" if n == actual else f"1px solid {b}"
        r.append(f'.st-key-flujo_paso_{n} button{{background:{f};color:{l};border:{borde}}}')
        r.append(f'.st-key-flujo_paso_{n} button:hover{{border-color:#1f2a26;color:{l}}}')
    r.append('@media (max-width:640px){div.st-key-flujo_franja [data-testid="stHorizontalBlock"]{flex-wrap:wrap}'
             'div.st-key-flujo_franja [data-testid="stColumn"]{min-width:30% !important}}')
    return "<style>" + "".join(r) + "</style>"


def registrar(etapa: int) -> None:
    """Guarda la huella de la etapa (y la de las anteriores) al completarse; la llaman las pantallas o la propia franja."""
    F.registrar_huella(st.session_state, etapa)


def _ir(pagina: str, etapa: int, clave: str = "") -> None:
    """Cambia la página de la sesión y fija la etapa del flujo de trabajo. La clave del botón queda como marca de que el cambio
    ya se hizo en el on_click, para que solo ese botón la consuma (si no, «Etapa anterior», que se dibuja primero, la consumía)."""
    ss = st.session_state
    ss["pagina"] = pagina
    ss[F.CLAVE_ETAPA] = etapa
    ss["_flujo_cambio_hecho"] = clave


def _paso(etapa: int, validas, key: str, texto: str, ayuda: str, tipo: str = "secondary", bloqueo: str | None = None):
    """Botón que lleva a la primera pantalla de la etapa. Con on_click la sesión cambia antes de dibujar el índice (Streamlit
    no deja cambiar el valor de un widget ya dibujado); si el cambio no ocurrió (sustituto de pruebas), se hace aquí y se
    relanza la ejecución. bloqueo (texto) deja el botón deshabilitado con ese texto de ayuda (validador del diseño)."""
    pag = F.pagina_de_etapa(etapa, validas) if etapa else None
    if bloqueo:
        pag = None
    clic = st.button(texto, key=key, help=bloqueo or ayuda, disabled=pag is None, width="stretch",
                     on_click=_ir, args=(pag, etapa, key) if pag else None)
    ss = st.session_state
    hecho = bool(key) and ss.get("_flujo_cambio_hecho") == key
    if hecho:
        ss.pop("_flujo_cambio_hecho", None)
    if clic and pag and not hecho:
        if ss.get("pagina") != pag or ss.get(F.CLAVE_ETAPA) != etapa:
            _ir(pag, etapa)
            st.rerun()
    return clic


def barra(pagina_actual: str, paginas=None) -> None:
    """Dibuja la franja. pagina_actual: nombre de la pantalla elegida; paginas: nombres del índice (PAGINAS de app.py) para
    saltar las pantallas que aún no existen (por ejemplo «Selección de equipos»)."""
    ss = st.session_state
    validas = set(paginas) if paginas is not None else None
    if validas is not None:
        ss["flujo_paginas"] = sorted(validas)
    F.sincronizar(ss)
    est = F.estados(ss)
    actual = F.etapa_de_pagina(pagina_actual, ss.get(F.CLAVE_ETAPA))
    bloqueo = None
    try:
        from . import validacion as VAL
        b_ = VAL.bloqueo_etapa(actual)
        if b_:
            bloqueo = (f"No se puede avanzar: {b_[0]} tiene {b_[1]} error{'es' if b_[1] > 1 else ''} de diseño. Vea la advertencia "
                       "de esa pantalla y su botón «Pista».")
    except Exception:
        bloqueo = None
    st.html(_css(est, actual))
    with st.container(key="flujo_franja"):
        cols = st.columns([1.15] + [1] * len(F.ETAPAS) + [1.15], gap="small")
        with cols[0]:
            _paso(F.etapa_vecina(actual, -1, validas), validas, "flujo_ant", "‹ Etapa anterior", "Volver a la etapa anterior")
        for c, e in zip(cols[1:-1], F.ETAPAS):
            with c:
                _paso(e.num, validas, f"flujo_paso_{e.num}", f"{e.num} {e.corto}",
                      f"Etapa {e.num}: {e.nombre} ({est[e.num]})", "primary" if e.num == actual else "secondary",
                      bloqueo if (bloqueo and actual is not None and e.num > actual) else None)
        with cols[-1]:
            _paso(F.etapa_vecina(actual, +1, validas), validas, "flujo_sig", "Etapa siguiente ›", "Ir a la etapa siguiente",
                  bloqueo=bloqueo)
    if actual is not None and est[actual] == F.POR_REVISAR:
        cambiadas = ", ".join(f"{k} {F.etapa(k).corto}" for k in F.etapas_cambiadas(actual, ss))
        a, b = st.columns([5, 1.4], gap="small")
        a.caption(f"Esta etapa quedó por revisar porque cambió: {cambiadas}. Revísela y márquela como revisada.")
        if b.button("Marcar revisada", key="flujo_revisada", width="stretch"):
            registrar(actual)
            st.rerun()
