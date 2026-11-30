# Título: Ingreso a la nube en la barra lateral
"""Ingreso a la nube en la barra lateral. Motor: pat_sim/datos/nube.py.

Con SUPABASE_URL y SUPABASE_KEY (clave publicable) en los secretos y el paquete supabase instalado, la barra lateral ofrece
«Ingresar a la nube» con usuario (corto o correo) y contraseña. Con sesión, Proyectos guarda y abre desde la nube
(ui/proyectos.almacen) y Docente usa el rol de la cuenta. Sin claves, sin paquete o sin red, la aplicación sigue en modo local
con SQLite y la barra lateral lo dice en una línea.

Con la nube configurada el ingreso es obligatorio, en una pantalla propia (ui/acceso.pantalla_ingreso_nube,
llamada desde acceso.exigir antes de construir la navegación). La barra lateral ya no tiene el desplegable de ingreso: solo muestra
la cuenta con su rol y «Salir», que limpia toda la sesión de Streamlit y vuelve a la pantalla de ingreso.

La sesión queda en st.session_state (cada persona tiene la suya; nunca en st.cache_resource, que comparten todas las sesiones del
servidor). La contraseña se lee de un formulario que se vacía al enviarlo y no se guarda en ninguna parte.

Catálogos (pat_sim/datos/catalogos.py): al ingresar se revisan las versiones en Supabase, se bajan las tablas que cambiaron y la
sesión queda fija en esas versiones; «Actualizar catálogos» repite la revisión. Sin nube, la sesión fija las versiones de la copia
local SQLite o de los valores del programa la primera vez que corre (preparar_catalogos, desde comun.iniciar_estado).
"""
from __future__ import annotations
import streamlit as st
from pat_sim.datos import catalogos as CAT
from pat_sim.datos import nube as N
from . import comun as C

CLAVE_SESION = "_nube_sesion"
CLAVE_USUARIO = "usuario_nube"
CLAVE_ESTADO = "_nube_estado"
CLAVE_CATALOGOS = "_nube_catalogos"
AYUDA_CATALOGOS = ("Revisa en Supabase la versión de cada catálogo (normas, equipos, costos, plantas y parámetros) y baja solo las "
                   "tablas que cambiaron. Hasta presionarlo, esta sesión sigue con las versiones que tenía al ingresar, para que "
                   "un cálculo no cambie a mitad de camino.")


def estado() -> dict:
    """Estado de la nube, guardado en la sesión; si la consulta falla, queda como no disponible con un aviso de modo local."""
    ss = st.session_state
    if CLAVE_ESTADO not in ss:
        try:
            ss[CLAVE_ESTADO] = N.estado()
        except Exception as e:
            ss[CLAVE_ESTADO] = dict(disponible=False, motivo="error", aviso=f"Modo local: {e}")
    return ss[CLAVE_ESTADO]


def sesion():
    """SesionNube de esta persona o None (modo local)."""
    return st.session_state.get(CLAVE_SESION)


def activa() -> bool:
    """Indica si hay una sesión de nube iniciada."""
    return sesion() is not None


def datos() -> dict:
    """Datos del usuario de la sesión de nube, o un diccionario vacío si no hay."""
    return st.session_state.get(CLAVE_USUARIO) or {}


def rol() -> str | None:
    """Rol del usuario de la nube, o None si no hay sesión."""
    s = sesion()
    return s.rol if s else None


def almacen():
    """Almacén de proyectos de la nube con sesión, o None (se usa la base local)."""
    s = sesion()
    return s.almacen() if s else None


def solo_lectura() -> bool:
    """Indica si hay sesión de nube y su usuario no puede editar."""
    s = sesion()
    return bool(s) and not s.puede_editar()


def _limpiar_proyecto():
    """Al entrar o salir cambia dónde viven los proyectos: se cierra el proyecto abierto (la planta de la sesión sigue igual)."""
    from . import proyectos as PRY
    ss = st.session_state
    PRY.cerrar()
    for k in (PRY.CLAVE_OFERTA, PRY.CLAVE_PENDIENTE, "_pys_confirmar", "pys_sel", "_pys_repetido"):
        ss.pop(k, None)


def ingresar(usuario: str, clave: str) -> tuple[bool, str]:
    """Inicia sesión en la nube con usuario y clave, guarda la sesión y los catálogos y limpia el proyecto abierto; devuelve (éxito, mensaje de error)."""
    try:
        s = N.SesionNube.ingresar(usuario, clave)
    except N.ErrorNube as e:
        return False, str(e)
    except Exception as e:
        return False, f"No se pudo ingresar a la nube ({type(e).__name__})."
    ss = st.session_state
    ss[CLAVE_SESION] = s; ss[CLAVE_USUARIO] = s.datos_sesion()
    _limpiar_proyecto()
    ss[CLAVE_CATALOGOS] = actualizar_catalogos()
    return True, ""


def salir():
    """Cierra la sesión de nube, borra sus datos de la sesión y limpia el proyecto abierto."""
    ss = st.session_state
    s = ss.pop(CLAVE_SESION, None); ss.pop(CLAVE_USUARIO, None); ss.pop(CLAVE_CATALOGOS, None); ss.pop(CAT.CLAVE_SESION, None)
    if s is not None:
        s.cerrar()
    _limpiar_proyecto()


def panel_lateral():
    """Arriba del proyecto abierto en la barra lateral: modo local o la cuenta con su rol y «Salir»."""
    s = sesion()
    if s is not None:
        a, b = st.columns([3, 2], vertical_alignment="center")
        a.caption(C.esc(f"Nube: **{s.usuario}**, rol {N.NOMBRE_ROL.get(s.rol, s.rol)}"))
        if b.button("Salir", key="nube_salir", width="stretch", help="Cierra la sesión y vuelve a la pantalla de ingreso."):
            salir()
            from . import acceso as ACC
            ACC.limpiar_sesion()
            st.rerun()
        _panel_catalogos()
        return
    e = estado()
    if not e.get("disponible"):
        st.caption(":gray[Modo local]", help=e.get("aviso") or "Sin conexión a la nube configurada.")
        return
    st.caption(":gray[Sin sesión en la nube]")


def _cliente():
    """Cliente de Supabase de la sesión de esta persona, o None en modo local."""
    s = sesion()
    return getattr(s, "cliente", None) if s is not None else None


def actualizar_catalogos() -> tuple[str, str, str]:
    """Sincroniza los catálogos (Supabase con sesión; si no, la copia local o los valores del programa), fija sus versiones en la
    sesión y devuelve (nivel, mensaje, detalle): nivel «ok», «programa» o «aviso». Nunca detiene la página."""
    ss = st.session_state
    try:
        lecturas = CAT.sincronizar(_cliente(), C.obtener_bd())
    except Exception as e:
        CAT.fijar_sesion(ss, {})
        return "aviso", f"No se pudieron preparar los catálogos ({type(e).__name__}): se usan los valores del programa.", ""
    CAT.fijar_sesion(ss, CAT.versiones_de(lecturas))
    av = CAT.avisos(lecturas)
    detalle = "\n\n".join(av[:12]) + (f"\n\n… y {len(av) - 12} avisos más." if len(av) > 12 else "")
    return _nivel_catalogos(lecturas, av), CAT.resumen(lecturas) + ".", detalle


def _nivel_catalogos(lecturas, av: list) -> str:
    """«ok» sin avisos; «programa» si todas las tablas tienen datos pero ninguna salió de Supabase (catálogos aún no cargados en
    la nube), que se muestra en gris; «aviso» si falta alguna tabla o hubo otro problema, que se muestra en naranjo."""
    if not av:
        return "ok"
    todas = all(l.filas for l in lecturas.values())
    return "programa" if todas and not any(l.origen == "nube" for l in lecturas.values()) else "aviso"


def preparar_catalogos() -> None:
    """En cada ejecución: si la sesión todavía no fijó las versiones de los catálogos, las fija; después las deja activas en el
    hilo de esta ejecución, que es lo que lee catalogos.catalogo()."""
    ss = st.session_state
    if CAT.versiones_sesion(ss) is None:
        r = actualizar_catalogos()
        if activa():
            ss[CLAVE_CATALOGOS] = r
    CAT.activar(ss)


def _panel_catalogos() -> None:
    """Con sesión en la nube: el resultado de la última revisión de catálogos y el botón «Actualizar catálogos»."""
    ss = st.session_state
    if st.button("Actualizar catálogos", key="nube_catalogos", width="stretch", help=AYUDA_CATALOGOS):
        ss[CLAVE_CATALOGOS] = actualizar_catalogos()
    r = ss.get(CLAVE_CATALOGOS)
    if r:
        nivel, mensaje, detalle = r
        color = "orange" if nivel == "aviso" else "gray"
        st.caption(C.esc(f":{color}[{mensaje}]"), help=C.esc(detalle) if detalle else None)
