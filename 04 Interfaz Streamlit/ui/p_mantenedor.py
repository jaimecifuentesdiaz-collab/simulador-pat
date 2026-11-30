# Título: Pantalla Mantenedor
"""Pantalla Mantenedor: función reservada al profesor (reunión del 04-11-2026, indicación 5).

Con la clave del profesor se crean, editan y activan los desafíos y se editan los parámetros (CEPCI, dólar, precios de
energía), el catálogo de equipos y la simbología, todo guardado en la base de datos (datos/mantenedor.py). Sin la clave,
todo se ve en solo lectura. La clave se comprueba con PBKDF2 contra st.secrets["PROFESOR_CLAVE_HASH"] o la variable de
entorno del mismo nombre; si ninguna existe, no hay clave por defecto y el Mantenedor queda en solo lectura. Con sesión de la
nube manda el rol de la cuenta: solo una cuenta docente edita y no se pide la clave local (datos/clave_docente.py).
pestaña Precedencia, con la cadena de estados del material por rubro, qué acepta y qué entrega cada tipo de equipo y
la opción «Permitir conexiones libres» (tablas estados_material y precedencia, y la clave conexiones_libres de parametros).
pestaña Catálogo comercial (tabla catalogo_comercial): tamaños comerciales por tipo de equipo con MTBF, MTTR,
precio y dimensiones, cada cifra con su fuente o Supuesto; la usa la pantalla Selección de equipos (motor/seleccion.py).
pestañas Catálogo de equipos y Catálogos (datos/mantenedor_catalogos.py): editan las tablas cat_ que lee el cálculo
(datos/catalogos.py), con validación de tipo, rango y claves. Con sesión de la nube y cuenta docente se escribe en Supabase; sin
nube, en la copia local SQLite (la nube la reemplaza al conectarse). La sesión que guarda calcula de inmediato con lo editado.
"""
from __future__ import annotations
import html, os, re
import streamlit as st
from pat_sim.catalogos.registro import RUBROS, TIPOS
from pat_sim.motor import precedencia as PR
from pat_sim.datos import mantenedor as M
from pat_sim.datos import clave_docente as CD
from pat_sim.datos import mantenedor_catalogos as MC
from pat_sim.motor import desafio as D
from . import comun as C

NUEVO = "(nuevo desafío)"
AYUDA = """
**Para qué sirve.** Es la función reservada al docente: cargar las instrucciones del ejercicio o cambiar lo que quiera que
sea distinto. Lo que se guarda aquí queda en la base de datos y lo leen las demás pantallas (por ejemplo, los catálogos de equipos y de plantas).

**Clave.** Se comprueba con PROFESOR_CLAVE_HASH (hash PBKDF2 con sal) de los secretos de Streamlit o de las variables de entorno.
Si no está configurado, el mantenedor queda en solo lectura. Con la sesión de la nube, edita solo la cuenta con rol docente.

**Cómo editar.** Cada pestaña tiene una tabla editable: cambie las celdas, agregue filas con «+» y presione Guardar. Cada
cifra debe llevar su fuente (autor, año, página o tabla) o la palabra «Supuesto» con su justificación.

**Catálogos.** La pestaña Catálogo de equipos y la pestaña Catálogos editan los mismos datos que usa el cálculo (parámetros de los
equipos, escenarios, costos, plantas, normas y símbolos). Cada guardado se revisa antes de escribir: tipo de cada celda, rangos,
claves repetidas y claves que otras tablas usan. Con la cuenta docente de la nube se guarda en Supabase; sin nube, en la base local.

**Desafíos.** El enunciado se lee después del saludo: «(nombre del estudiante), su desafío es …», así que conviene empezar con
un verbo (por ejemplo «diseñar una planta de secado de agar agar …»). La pantalla Desafío ya no los lista: allí el estudiante elige el modelo de planta y la distribución de la demanda, y el docente reparte las combinaciones del curso en la pestaña Docente. El estado «Activo» solo se refleja en esta tabla.
"""


def _col(tipo: str, titulo: str, alineacion: str | None = None, **kw):
    """Columna del editor con alineación (texto a la izquierda, números al centro, plata a la derecha). Si la versión de
    Streamlit no acepta «alignment», se crea sin ella."""
    fn = getattr(st.column_config, tipo)
    if alineacion:
        try:
            return fn(titulo, alignment=alineacion, **kw)
        except TypeError:
            pass
    return fn(titulo, **kw)


def _editor(filas: list[dict], columnas: list[str], key: str, config: dict | None = None, dinamico: bool = True,
            deshabilitar: list[str] | None = None) -> list[dict]:
    """St.data_editor sobre un DataFrame; devuelve la lista de filas editadas (las originales si el editor no devuelve nada)."""
    import pandas as pd
    df0 = pd.DataFrame(filas, columns=columnas)
    df = st.data_editor(df0, key=key, column_config=config or {}, hide_index=True, width="stretch",
                        num_rows="dynamic" if dinamico else "fixed", disabled=deshabilitar or [])
    df = df0 if df is None else df
    return [{k: (None if _vacio(v) else v) for k, v in r.items()} for r in df.to_dict("records")]


def _vacio(v) -> bool:
    """Indica si el valor es None o un número no válido (NaN)."""
    try:
        return v is None or (isinstance(v, float) and v != v)
    except Exception:
        return False


def _es_plata(unidad: str) -> bool:
    """Indica si la unidad corresponde a plata, es decir, si contiene el signo $."""
    return "$" in (unidad or "")


def _valor_txt(v) -> str:
    """Texto de un valor para mostrar: vacío si es None, «verdadero» o «falso» para los booleanos y los números sin ceros sobrantes."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "verdadero" if v else "falso"
    if isinstance(v, (int, float)):
        return C.fmt(v, 0) if float(v).is_integer() else C.fmt(v, 6).rstrip("0").rstrip(",")
    return str(v)


def _leer_valor(texto, original):
    """Texto del editor al tipo del valor original (número con coma decimal, verdadero/falso o texto)."""
    t = "" if texto is None else str(texto).strip()
    if t == "":
        return None
    if isinstance(original, bool):
        return t.lower() in ("verdadero", "true", "sí", "si", "1")
    if isinstance(original, str):
        return t
    try:
        if "," in t or re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
            x = float(t.replace(".", "").replace(",", "."))
        else:
            x = float(t)
    except ValueError:
        return t
    return int(x) if isinstance(original, int) and x.is_integer() else x


def _valida(key: str, opciones: list):
    """Si el valor guardado de un selector ya no está entre las opciones (se borró o cambió el filtro), se olvida."""
    if key in st.session_state and st.session_state[key] not in opciones:
        st.session_state.pop(key, None)


def _acceso_nube(s) -> bool:
    """Con sesión de la nube manda el rol de la cuenta: solo una cuenta docente edita, sin clave local."""
    if s.es_docente():
        st.success("Cuenta docente: puede editar y guardar.")
        return True
    st.info("Solo las cuentas con rol docente editan el mantenedor. Mientras tanto, todo se ve en solo lectura.")
    return False


def _acceso() -> bool:
    """Con la nube, el rol de la cuenta decide; sin nube pide la clave del docente y la comprueba con PBKDF2 contra el secreto.
    Devuelve True si puede editar; si no, el mantenedor queda en solo lectura."""
    from . import nube_ui as NU
    s = NU.sesion()
    if s is not None:
        return _acceso_nube(s)
    try:
        secretos = st.secrets
    except Exception:
        secretos = None
    esperado, origen = CD.hash_esperado(secretos, os.environ)
    if not CD.acceso_abierto(origen):
        st.warning(C.esc(CD.AVISO_SIN_CLAVE + " Mientras tanto, todo se ve en solo lectura."))
        return False
    clave = st.text_input("Clave del docente", type="password", key="man_clave",
                          help="Sin la clave, el mantenedor queda en solo lectura.")
    ok = CD.verificar_clave_docente(clave, esperado)
    if clave and not ok:
        st.error("Clave incorrecta: el mantenedor queda en solo lectura.")
    elif ok:
        st.success("Acceso de docente: puede editar y guardar.")
        if origen.endswith("_antiguo"):
            st.warning(CD.AVISO_ANTIGUO)
    else:
        st.info("Ingrese la clave del docente para editar. Mientras tanto, todo se ve en solo lectura.")
    return ok


def _tab_desafios(m, ok: bool):
    """Subpestaña Desafíos del mantenedor: lista los desafíos con su demanda total y, con la clave docente, permite activarlos, editarlos, guardarlos y eliminarlos."""
    ds = m.listar_desafios()
    filas = []
    for d in ds:
        try:
            e = D.estadisticas(d); per, tot, u = e["n"], e["total"], d["demanda"]["unidad"]
        except ValueError:
            per, tot, u = None, None, ""
        filas.append(dict(t=d["titulo"], p=d["producto"], r=RUBROS.get(d["rubro"], d["rubro"]), n=per, tot=tot, u=u,
                          a="Sí" if d["activo"] else "No", au=d.get("autor", ""), f=d.get("fecha", "")))
    C.mostrar_tabla(filas, [("t", "Título", "txt", 0), ("p", "Producto", "txt", 0), ("r", "Rubro", "txt", 0), ("n", "Períodos", "num", 0),
                            ("tot", "Demanda total", "num", 1), ("u", "Unidad", "txt", 0), ("a", "Activo", "txt", 0),
                            ("au", "Autor", "txt", 0), ("f", "Fecha", "txt", 0)])
    if not ok:
        return
    st.markdown("##### Activar o desactivar")
    act = _editor([{"id": d["id"], "Título": d["titulo"], "Activo": bool(d["activo"])} for d in ds], ["id", "Título", "Activo"],
                  "man_activos", {"id": None, "Título": _col("TextColumn", "Título", "left"), "Activo": _col("CheckboxColumn", "Activo", "center")},
                  dinamico=False, deshabilitar=["Título"])
    if st.button("Guardar activación", key="man_guardar_activos"):
        for r in act:
            if r.get("id") is not None:
                m.activar_desafio(int(r["id"]), bool(r.get("Activo")))
        st.success("Activación guardada.")

    st.markdown("##### Crear o editar un desafío")
    opciones = [NUEVO] + [d["titulo"] for d in ds]
    _valida("man_des_sel", opciones)
    sel = st.selectbox("Desafío a editar", opciones, key="man_des_sel")
    d0 = next((d for d in ds if d["titulo"] == sel), None) or dict(
        id=None, titulo="", producto="", rubro="general", enunciado="diseñar una planta de ", autor="", activo=True,
        demanda=dict(periodo="mes", unidad="t", valores=[], etiquetas=[], fuente="Supuesto: "), precios=[])
    k = f"_{d0['id'] or 'nuevo'}"
    a, b = st.columns(2)
    titulo = a.text_input("Título", d0["titulo"], key="man_titulo" + k)
    producto = b.text_input("Producto", d0["producto"], key="man_producto" + k)
    rubros = list(RUBROS) + ["todos"]
    rubro = a.selectbox("Rubro de la planta", rubros, index=rubros.index(d0["rubro"]) if d0["rubro"] in rubros else 0,
                        format_func=lambda r: RUBROS.get(r, "Todos los equipos (ISO 10628)"), key="man_rubro" + k)
    autor = b.text_input("Autor", d0.get("autor", ""), key="man_autor" + k)
    enunciado = st.text_area("Enunciado (se lee después de «(nombre del estudiante), su desafío es»)", d0["enunciado"], key="man_enunciado" + k)
    activo = st.checkbox("Activo", bool(d0.get("activo", True)), key="man_activo" + k)
    dem = d0["demanda"]
    a, b = st.columns(2)
    periodos = list(D.PERIODOS); unidades = list(D.UNIDADES)
    periodo = a.selectbox("Período de la demanda", periodos, index=periodos.index(dem.get("periodo")) if dem.get("periodo") in periodos else 4,
                          key="man_periodo" + k)
    unidad = b.selectbox("Unidad de la demanda", unidades, index=unidades.index(dem.get("unidad")) if dem.get("unidad") in unidades else 1,
                         key="man_unidad" + k)
    fuente = st.text_input("Fuente de la demanda (o «Supuesto» con su justificación)", dem.get("fuente", ""), key="man_fuente" + k)
    vals = dem.get("valores") or []; et = dem.get("etiquetas") or [str(i + 1) for i in range(len(vals))]
    st.caption("Demanda por período (una fila por período, en orden)")
    fd = _editor([{"Período": e, "Demanda": v} for e, v in zip(et, vals)], ["Período", "Demanda"], "man_dem" + k,
                 {"Período": _col("TextColumn", "Período", "left"), "Demanda": _col("NumberColumn", f"Demanda ({unidad})", "center", min_value=0.0)})
    st.caption("Precios de venta")
    fp = _editor([{"Producto": p.get("producto"), "Precio": p.get("precio"), "Moneda": p.get("moneda"), "Unidad": p.get("unidad"),
                   "Fuente": p.get("fuente")} for p in d0.get("precios") or []], ["Producto", "Precio", "Moneda", "Unidad", "Fuente"], "man_pre" + k,
                 {"Producto": _col("TextColumn", "Producto", "left"), "Precio": _col("NumberColumn", "Precio", "right", min_value=0.0),
                  "Moneda": _col("SelectboxColumn", "Moneda", "left", options=list(D.MONEDAS)), "Unidad": _col("TextColumn", "Unidad", "left"),
                  "Fuente": _col("TextColumn", "Fuente", "left")})
    nuevo = dict(id=d0["id"], titulo=titulo, producto=producto, rubro=rubro, enunciado=enunciado, autor=autor, activo=activo,
                 demanda=dict(periodo=periodo, unidad=unidad, fuente=fuente,
                              valores=[r["Demanda"] for r in fd if r.get("Demanda") is not None],
                              etiquetas=[str(r.get("Período") or i + 1) for i, r in enumerate(fd) if r.get("Demanda") is not None]),
                 precios=[dict(producto=r.get("Producto") or "", precio=r.get("Precio"), moneda=r.get("Moneda"), unidad=r.get("Unidad") or "",
                               fuente=r.get("Fuente") or "") for r in fp if any(r.get(c) not in (None, "") for c in ("Producto", "Precio"))])
    if st.button("Guardar desafío", type="primary", key="man_guardar_des" + k):
        err = D.validar(nuevo)
        if err:
            st.error("No se guardó: " + "; ".join(err))
        else:
            try:
                i = m.guardar_desafio(nuevo)
                st.success(f"Desafío «{titulo}» guardado (número {i}).")
            except (ValueError, KeyError) as e:
                st.error(f"No se guardó: {e}")
    if d0["id"] is not None:
        conf = st.checkbox("Confirmo que quiero eliminar este desafío", key="man_conf_borrar" + k)
        if st.button("Eliminar desafío", disabled=not conf, key="man_borrar_des" + k):
            m.eliminar_desafio(int(d0["id"]))
            st.success(f"Desafío «{d0['titulo']}» eliminado.")


def _tab_parametros(m, ok: bool):
    """Subpestaña Parámetros del mantenedor: muestra precios, índices y factores con su fuente y, con la clave docente, permite editarlos y guardarlos."""
    ps = m.listar_parametros()
    cols = lambda tipo: [("clave", "Clave", "txt", 0), ("nombre", "Parámetro", "txt", 0), ("valor", "Valor", tipo, 4 if tipo == "num" else 2),
                         ("unidad", "Unidad", "txt", 0), ("fuente", "Fuente", "txt", 0), ("fecha", "Fecha", "txt", 0)]
    st.markdown("##### Precios")
    C.mostrar_tabla([p for p in ps if _es_plata(p["unidad"])], cols("mm"))
    st.markdown("##### Índices y factores")
    C.mostrar_tabla([p for p in ps if not _es_plata(p["unidad"])], cols("num"))
    if not ok:
        return
    st.markdown("##### Editar")
    nombres = ["clave", "nombre", "valor", "unidad", "categoria", "fuente", "fecha"]
    filas = _editor([{c: p.get(c) for c in nombres} for p in ps], nombres, "man_param",
                    {"clave": _col("TextColumn", "Clave", "left", required=True), "nombre": _col("TextColumn", "Parámetro", "left"),
                     "valor": _col("NumberColumn", "Valor", "center", format="%.4f"), "unidad": _col("TextColumn", "Unidad", "left"),
                     "categoria": _col("TextColumn", "Categoría", "left"), "fuente": _col("TextColumn", "Fuente", "left"),
                     "fecha": _col("TextColumn", "Fecha (AAAA-MM-DD)", "left")})
    if st.button("Guardar parámetros", type="primary", key="man_guardar_param"):
        err, vistas = [], set()
        for r in filas:
            if not r.get("clave"):
                continue
            vistas.add(str(r["clave"]).strip())
            if not str(r.get("fuente") or "").strip():
                err.append(f"{r['clave']}: falta la fuente (o «Supuesto» con su justificación)"); continue
            try:
                m.guardar_parametro(r["clave"], r.get("valor"), r.get("unidad") or "", r.get("fuente") or "", r.get("fecha") or "",
                                    r.get("nombre") or "", r.get("categoria") or "")
            except ValueError as e:
                err.append(str(e))
        quitadas = [p["clave"] for p in ps if p["clave"] not in vistas]
        for c in quitadas:
            m.eliminar_parametro(c)
        (st.error if err else st.success)("; ".join(err) if err else
                                          f"Parámetros guardados{' y eliminados: ' + ', '.join(quitadas) if quitadas else ''}.")


def _escritura() -> dict:
    """Dónde escribe el docente: con sesión de la nube, el cliente de su cuenta (Supabase y la RLS deciden) y su función de ejecución
    (renueva el token y traduce los errores); sin nube, la copia local SQLite de la base de la aplicación."""
    from . import nube_ui as NU
    s = NU.sesion()
    return dict(bd=C.obtener_bd(), cliente=getattr(s, "cliente", None) if s is not None else None,
                ejecutar=getattr(s, "_ejecutar", None) if s is not None else None, estado=st.session_state)


def _origen_txt(origen: str, version) -> str:
    """Texto del origen de una tabla de catálogo: Supabase, copia local (con edición local si la versión es negativa) o programa."""
    if origen == "local" and version is not None and int(version) < 0:
        return f"copia local SQLite con cambios del docente (edición local {-int(version)}; al conectarse a la nube, la nube la reemplaza)"
    nombre = {"nube": "Supabase", "local": "copia local SQLite", "codigo": "valores del programa"}.get(origen, origen)
    return f"{nombre}, versión {version}" if version else nombre


def _mostrar_resultado(r) -> None:
    """Mensaje del guardado de un catálogo: errores, sin cambios o guardado con su destino."""
    if not r.ok:
        st.error("No se guardó: " + "; ".join(r.errores))
    elif r.cambios.vacios():
        st.info(r.aviso or "No hay cambios que guardar.")
    else:
        donde = "Supabase" if r.destino == "nube" else "la copia local SQLite"
        st.success(f"{MC.nombre_tabla(r.tabla)}: {r.cambios.texto()}, guardado en {donde}. Esta sesión ya calcula con lo editado; "
                   "las demás sesiones lo toman al actualizar los catálogos.")
        if r.aviso:
            st.warning(r.aviso)


def _config_catalogo(tabla: str) -> dict:
    """Columnas del editor de una tabla de catálogo: texto a la izquierda, números al centro y plata a la derecha."""
    tipos = {c.nombre: c.tipo for c in MC.E.columnas(tabla, con_registro=False)}
    cfg = {}
    for c in MC.columnas_editor(tabla):
        t = tipos.get(c, "texto")
        if c == MC.COLUMNA_VALOR:
            cfg[c] = _col("TextColumn", "valor", "center")
        elif t in ("real", "entero"):
            cfg[c] = _col("NumberColumn", c, "right" if "usd" in c or "precio" in c else "center")
        elif t == "logico":
            cfg[c] = _col("CheckboxColumn", c, "center")
        else:
            cfg[c] = _col("TextColumn", c, "left")
    return cfg


def _tab_catalogo(m, ok: bool):
    """Subpestaña Catálogo de equipos: parámetros por defecto de cada tipo de equipo desde cat_equipo_parametro (el mismo catálogo que
    usa el cálculo) y, con acceso docente, su edición en la nube o en la copia local; también pasa las ediciones de la versión anterior."""
    tabla = MC.TABLA_EQUIPO_PARAMETRO
    rubros = list(RUBROS) + ["todos"]
    a, b = st.columns(2)
    rubro = a.selectbox("Rubro", rubros, format_func=lambda r: RUBROS.get(r, "Todos los equipos (ISO 10628)"), key="man_cat_rubro")
    w = _escritura()
    filas, origen, version = MC.filas_actuales(tabla, w["bd"])
    tipos = [t for t in MC.valores_filtro(tabla, filas) if rubro == "todos" or t not in TIPOS or TIPOS[t].rubro in (rubro, "general")
             or rubro in (getattr(TIPOS[t], "rubros", ()) or ())]
    if not tipos:
        st.info("No hay tipos de equipo con parámetros para este rubro.")
        return
    _valida("man_cat_tipo", tipos)
    tipo = b.selectbox("Tipo de equipo", tipos, format_func=lambda t: f"{TIPOS[t].nombre_tipo} ({t})" if t in TIPOS else t, key="man_cat_tipo")
    st.caption(C.esc(f"Origen de los parámetros: {_origen_txt(origen, version)}. Los equipos nuevos de este tipo y las plantas que se "
                     "creen en esta sesión toman estos valores."))
    propias = MC.filtrar(tabla, filas, tipo)
    ver = [dict(r, vt=r[MC.COLUMNA_VALOR]) for r in MC.a_editor(tabla, propias)]
    C.mostrar_tabla(ver, [("clave", "Clave", "txt", 0), ("nombre", "Parámetro", "txt", 0), ("vt", "Valor por defecto", "cen", 0),
                          ("unidad", "Unidad", "txt", 0), ("categoria", "Categoría", "txt", 0), ("fuente", "Fuente", "txt", 0)])
    if not ok:
        return
    st.markdown("##### Editar")
    cols = ["clave", "nombre", MC.COLUMNA_VALOR, "unidad", "categoria", "fuente", "justificacion", "minimo", "maximo"]
    ed = _editor([{c: r.get(c) for c in cols} for r in MC.a_editor(tabla, propias)], cols, f"man_cat_{tipo}",
                 {**{c: v for c, v in _config_catalogo(tabla).items() if c in cols},
                  "categoria": _col("SelectboxColumn", "categoria", "left", options=list(MC.CATEGORIAS_PARAMETRO))},
                 dinamico=False, deshabilitar=["clave"])
    if st.button("Guardar tipo de equipo", type="primary", key=f"man_cat_guardar_{tipo}"):
        previas = {r["clave"]: r for r in MC.a_editor(tabla, propias)}
        completas = [dict(previas.get(r.get("clave"), {}), **r) for r in ed]
        nuevas, err = MC.desde_editor(tabla, completas, filas)
        if err:
            st.error("No se guardó: " + "; ".join(err))
        else:
            _mostrar_resultado(MC.guardar(tabla, MC.unir_filtro(tabla, filas, nuevas, tipo), antes=filas, **w))
    _ediciones_antiguas(w)


def _ediciones_antiguas(w: dict) -> None:
    """Parámetros que se cambiaron con la versión anterior del mantenedor (catalogo_equipos): se listan y se pasan al catálogo."""
    antiguas = MC.ediciones_antiguas(w["bd"])
    if not antiguas:
        return
    st.markdown("##### Cambios guardados con la versión anterior del mantenedor")
    st.caption("Estos valores solo se aplicaban a los equipos que se agregan en el lienzo. Al pasarlos al catálogo valen para todos los "
               "equipos nuevos de su tipo y quedan a la vista en esta tabla.")
    C.mostrar_tabla([dict(e, v=_valor_txt(e["valor"]), vp=_valor_txt(e["valor_programa"])) for e in antiguas],
                    [("tipo", "Tipo", "txt", 0), ("clave", "Clave", "txt", 0), ("nombre", "Parámetro", "txt", 0),
                     ("v", "Valor guardado", "cen", 0), ("vp", "Valor del programa", "cen", 0), ("fuente", "Fuente", "txt", 0)])
    if st.button("Pasar estos cambios al catálogo", key="man_cat_pasar_antiguas"):
        _mostrar_resultado(MC.pasar_ediciones_antiguas(**w))


def _tab_catalogos(ok: bool):
    """Subpestaña Catálogos: cualquiera de las 34 tablas cat_ que lee el cálculo, con filtro por su columna principal, descarga en CSV
    y, con acceso docente, edición validada (tipo, rango y claves) en la nube o en la copia local SQLite."""
    tablas = list(MC.tablas_editables())
    _valida("man_catx_tabla", tablas)
    tabla = st.selectbox("Catálogo", tablas, format_func=MC.nombre_tabla, key="man_catx_tabla")
    w = _escritura()
    filas, origen, version = MC.filas_actuales(tabla, w["bd"])
    st.caption(C.esc(f"Origen: {_origen_txt(origen, version)}; {len(filas)} filas."))
    opciones = MC.valores_filtro(tabla, filas)
    valor = None
    if opciones:
        col = MC.FILTROS[tabla]
        _valida(f"man_catx_filtro_{tabla}", opciones)
        valor = st.selectbox(f"Filtrar por {col}", opciones, key=f"man_catx_filtro_{tabla}")
    vista = MC.filtrar(tabla, filas, valor)
    st.download_button("Descargar el catálogo completo (CSV)", MC.csv_de(tabla, filas), file_name=f"{tabla}.csv", mime="text/csv",
                       key=f"man_catx_csv_{tabla}")
    cols = MC.columnas_editor(tabla)
    pk = list(MC.E.clave_primaria(tabla))
    ed = _editor(MC.a_editor(tabla, vista), cols, f"man_catx_ed_{tabla}_{valor}", _config_catalogo(tabla), dinamico=ok,
                 deshabilitar=None if ok else cols)
    if not ok:
        st.caption("Solo lectura: las celdas se pueden ver, pero no se guardan.")
        return
    st.caption(C.esc(f"Clave de cada fila: {', '.join(pk)}. Cambiar una clave crea una fila nueva y quita la anterior; una fila que "
                     "otra tabla usa no se puede quitar. Las listas y los objetos se escriben en JSON."))
    if st.button("Guardar catálogo", type="primary", key=f"man_catx_guardar_{tabla}"):
        nuevas, err = MC.desde_editor(tabla, ed, filas)
        if err:
            st.error("No se guardó: " + "; ".join(err[:MC.MAX_ERRORES]))
        else:
            _mostrar_resultado(MC.guardar(tabla, MC.unir_filtro(tabla, filas, nuevas, valor), antes=filas, **w))
    locales = MC.ediciones_locales(w["bd"])
    if locales:
        st.caption(C.esc("Tablas con cambios locales que todavía no están en la nube: " + ", ".join(locales) +
                         ". Al conectarse, la nube las reemplaza y antes se guardan en CSV junto a la base."))


def _vista_svg(s: dict) -> str:
    """Etiqueta HTML con el dibujo SVG de un símbolo, en un recuadro de 96 px."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 60 60" '
            f'style="background:#fff;border:1px solid #ddd;border-radius:6px">{s.get("svg", "")}</svg>')


def _tab_simbolos(m, ok: bool):
    """Subpestaña Símbolos del mantenedor: lista los símbolos de la norma elegida con su dibujo y, con la clave docente, permite editarlos y guardarlos."""
    normas = m.normas()
    if not normas:
        st.info("No hay símbolos en la base. Se llenan con sembrar() al iniciar la aplicación.")
        return
    a, b = st.columns(2)
    _valida("man_sim_norma", normas)
    norma = a.selectbox("Norma", normas, index=normas.index("ISO 10628") if "ISO 10628" in normas else 0, key="man_sim_norma")
    ss_ = m.listar_simbolos(norma)
    C.mostrar_tabla(ss_, [("codigo", "Código", "txt", 0), ("nombre", "Nombre", "txt", 0), ("categoria", "Categoría", "txt", 0),
                          ("letra", "Letra", "txt", 0), ("fuente", "Fuente", "txt", 0)])
    con_dibujo = [s for s in ss_ if s.get("svg")]
    if con_dibujo:
        _valida("man_sim_ver", [s["codigo"] for s in con_dibujo])
        cod = b.selectbox("Ver símbolo", [s["codigo"] for s in con_dibujo], key="man_sim_ver")
        s = next((x for x in con_dibujo if x["codigo"] == cod), con_dibujo[0])
        st.html(_vista_svg(s) + f'<div class="nota">{html.escape(s["nombre"])}</div>')
    if not ok:
        return
    st.markdown("##### Editar")
    nombres = ["codigo", "nombre", "categoria", "letra", "svg", "fuente"]
    ed = _editor([{c: s.get(c) for c in nombres} for s in ss_], nombres, f"man_sim_{norma}",
                 {c: _col("TextColumn", t, "left") for c, t in zip(nombres, ("Código", "Nombre", "Categoría", "Letra", "Dibujo SVG (caja de 60 × 60)", "Fuente"))})
    if st.button("Guardar símbolos", type="primary", key=f"man_sim_guardar_{norma}"):
        par = {s["codigo"]: s.get("parametros") or {} for s in ss_}
        err = []
        for r in ed:
            if not r.get("codigo"):
                continue
            if not str(r.get("fuente") or "").strip():
                err.append(f"{r['codigo']}: falta la fuente"); continue
            try:
                m.guardar_simbolo(norma, r["codigo"], r.get("nombre") or "", r.get("categoria") or "", r.get("letra") or "", r.get("svg") or "",
                                  par.get(r["codigo"], {}), r.get("fuente") or "")
            except ValueError as e:
                err.append(str(e))
        (st.error if err else st.success)("; ".join(err) if err else "Símbolos guardados.")


AYUDA_PRECEDENCIA = """
**Para qué sirve.** En el lienzo de Diseño, una conexión de producto solo se acepta si el estado del material que sale del
equipo de origen está entre los que acepta el equipo de destino. Así no se puede conectar, por ejemplo, la recepción de
tomate directo a la llenadora aséptica: el mensaje nombra las etapas que faltan. La misma regla usan «Secuencia sugerida» y
«Diagnóstico».

**Estados.** Cada rubro tiene una cadena ordenada; «etapa» es la operación que produce ese estado y es lo que se nombra en
«Faltan: …». **Precedencia.** Por tipo de equipo: estados que acepta (códigos separados por coma; vacío o «*» = cualquiera),
estado que entrega (vacío = deja pasar el estado, como una bomba o un estanque) y si es opcional (se puede saltar). Los tipos
sin fila dejan pasar el estado. El rubro «*» vale para todos los rubros que no tengan su propia fila.
"""


def _tab_precedencia(m, ok: bool):
    """Subpestaña Precedencia del mantenedor: explica la precedencia, permite activar las conexiones libres y editar por rubro los estados de material y las reglas."""
    with st.expander("?  Cómo funciona la precedencia"):
        st.markdown(AYUDA_PRECEDENCIA)
    libre = m.conexiones_libres()
    nuevo_libre = st.checkbox("Permitir conexiones libres (sin la restricción de precedencia)", value=libre, disabled=not ok,
                              key="man_prec_libre", help="Opción del docente: con ella el lienzo acepta cualquier conexión de tipos "
                                                         "compatibles y el diagnóstico solo avisa.")
    if ok and bool(nuevo_libre) != libre and st.button("Guardar la opción", key="man_prec_guardar_libre"):
        m.fijar_conexiones_libres(bool(nuevo_libre))
        st.success("Conexiones libres activadas." if nuevo_libre else "Restricción de precedencia activada.")
    estados = m.listar_estados(); filas = m.listar_precedencia()
    rubros = list(dict.fromkeys([r for r in RUBROS if r != "general"] + [e["rubro"] for e in estados] + [f["rubro"] for f in filas]))
    _valida("man_prec_rubro", rubros)
    rubro = st.selectbox("Rubro", rubros, format_func=lambda r: "Todos los rubros (*)" if r == PR.CUALQUIERA else RUBROS.get(r, r),
                         key="man_prec_rubro")
    t = PR.Precedencia(estados, filas)
    es_r = [e for e in estados if e["rubro"] == rubro]; fs_r = [f for f in filas if f["rubro"] == rubro]
    if es_r:
        st.markdown(C.esc("Cadena: " + t.cadena(rubro)))
    st.markdown("##### Estados del material")
    C.mostrar_tabla(es_r, [("orden", "Orden", "num", 0), ("codigo", "Código", "txt", 0), ("nombre", "Nombre", "txt", 0),
                           ("etapa", "Etapa que lo produce", "txt", 0), ("fuente", "Fuente", "txt", 0)])
    st.markdown("##### Qué acepta y qué entrega cada tipo de equipo")
    nom = lambda c: t.nombre(rubro, c) if c != PR.CUALQUIERA else "cualquiera"
    C.mostrar_tabla([dict(tipo=f"{TIPOS[f['tipo']].nombre_tipo} ({f['tipo']})" if f["tipo"] in TIPOS else f["tipo"],
                          acepta=", ".join(nom(c) for c in PR.lista_codigos(f["acepta"])) or "cualquiera",
                          entrega=nom(f["entrega"]) if f["entrega"] else "el mismo que recibe", opc="Sí" if f["opcional"] else "No",
                          fuente=f["fuente"]) for f in fs_r],
                    [("tipo", "Tipo de equipo", "txt", 0), ("acepta", "Acepta", "txt", 0), ("entrega", "Entrega", "txt", 0),
                     ("opc", "Opcional", "txt", 0), ("fuente", "Fuente", "txt", 0)])
    st.caption("Los tipos que no aparecen (bombas, estanques, intercambiadores, válvulas y demás equipos generales) dejan pasar el estado.")
    if not ok:
        return
    st.markdown("##### Editar")
    ce = ["orden", "codigo", "nombre", "etapa", "fuente"]
    ee = _editor([{c: e.get(c) for c in ce} for e in es_r], ce, f"man_prec_est_{rubro}",
                 {"orden": _col("NumberColumn", "Orden", "center"), "codigo": _col("TextColumn", "Código", "left", required=True),
                  "nombre": _col("TextColumn", "Nombre", "left"), "etapa": _col("TextColumn", "Etapa que lo produce", "left"),
                  "fuente": _col("TextColumn", "Fuente", "left")})
    cf = ["tipo", "acepta", "entrega", "opcional", "fuente"]
    codigos = [""] + sorted({str(e.get("codigo")) for e in ee if e.get("codigo")} | {f["entrega"] for f in fs_r if f["entrega"]})
    ef = _editor([{c: f.get(c) for c in cf} for f in fs_r], cf, f"man_prec_fil_{rubro}",
                 {"tipo": _col("SelectboxColumn", "Tipo de equipo", "left", options=sorted(TIPOS), required=True),
                  "acepta": _col("TextColumn", "Acepta (códigos separados por coma)", "left"),
                  "entrega": _col("SelectboxColumn", "Entrega (vacío = deja pasar)", "left", options=codigos),
                  "opcional": _col("CheckboxColumn", "Opcional", "center"), "fuente": _col("TextColumn", "Fuente", "left")})
    if st.button("Guardar estados y precedencia", type="primary", key=f"man_prec_guardar_{rubro}"):
        est_n = [dict(e, rubro=rubro) for e in ee if e.get("codigo")]
        fil_n = [dict(f, rubro=rubro, opcional=bool(f.get("opcional"))) for f in ef if f.get("tipo")]
        otros_e = [e for e in estados if e["rubro"] != rubro]; otros_f = [f for f in filas if f["rubro"] != rubro]
        err = M.validar_precedencia(otros_e + est_n, otros_f + fil_n)
        if err:
            st.error("No se guardó: " + "; ".join(err))
            return
        try:
            for e in est_n:
                m.guardar_estado(rubro, e.get("orden"), e["codigo"], e.get("nombre") or "", e.get("etapa") or "", e.get("fuente") or "")
            for f in fil_n:
                m.guardar_precedencia(rubro, f["tipo"], f.get("acepta") or "", f.get("entrega") or "", f["opcional"], f.get("fuente") or "")
        except ValueError as x:
            st.error(f"No se guardó: {x}")
            return
        for c in {e["codigo"] for e in es_r} - {str(e["codigo"]).strip() for e in est_n}:
            m.eliminar_estado(rubro, c)
        for tp in {f["tipo"] for f in fs_r} - {str(f["tipo"]).strip() for f in fil_n}:
            m.eliminar_precedencia(rubro, tp)
        st.success(f"Estados y precedencia de {RUBROS.get(rubro, rubro)} guardados. El lienzo de Diseño los usa desde la próxima acción.")


_COLS_COM = [("modelo", "Modelo", "txt", 0), ("capacidad", "Capacidad nominal", "num", 1), ("unidad", "Unidad", "txt", 0),
             ("fuente_capacidad", "Fuente de la capacidad", "txt", 0), ("mtbf_h", "MTBF (h)", "num", 0), ("mttr_h", "MTTR (h)", "num", 1),
             ("fuente_confiabilidad", "Fuente del MTBF y el MTTR", "txt", 0), ("precio_usd", "Precio (US$)", "clp", 0),
             ("anio_precio", "Año del precio", "num", 0), ("fuente_precio", "Fuente del precio", "txt", 0),
             ("largo_m", "Largo (m)", "num", 1), ("ancho_m", "Ancho (m)", "num", 1), ("alto_m", "Alto (m)", "num", 1),
             ("fuente_dimensiones", "Fuente de las dimensiones", "txt", 0), ("categoria", "Categoría", "txt", 0)]


def _tab_comercial(m, ok: bool):
    """Subpestaña Catálogo comercial del mantenedor: tamaños comerciales discretos por tipo de equipo, con edición con la clave docente y búsqueda de más tamaños en internet con Tavily."""
    from pat_sim.motor import costeo as CO, seleccion as SEL
    from pat_sim.datos import precios_web as PW
    st.caption("Tamaños comerciales discretos por tipo de equipo para la pantalla Selección de equipos. Cada cifra lleva su fuente "
               "o «Supuesto» con su justificación; el catálogo de partida no viene de fabricantes.")
    filas = m.listar_comercial()
    tipos = sorted({f["tipo"] for f in filas} | set(M.TAMANOS_COMERCIALES))
    _valida("man_com_tipo", tipos)
    tipo = st.selectbox("Tipo de equipo", tipos, key="man_com_tipo",
                        format_func=lambda t: f"{TIPOS[t].nombre_tipo} ({t})" if t in TIPOS else ("Genérico en t/h de carga" if t == "generico" else t))
    ft = [f for f in filas if f["tipo"] == tipo]
    C.mostrar_tabla(ft, _COLS_COM)
    if not ok:
        return
    st.markdown("##### Editar")
    nombres = [c for c, *_ in _COLS_COM]
    num = {"capacidad", "mtbf_h", "mttr_h", "precio_usd", "anio_precio", "largo_m", "ancho_m", "alto_m"}
    cfg = {c: (_col("NumberColumn", t, "right" if c == "precio_usd" else "center") if c in num else _col("TextColumn", t, "left"))
           for c, t, *_ in _COLS_COM}
    ed = _editor([{c: f.get(c) for c in nombres} for f in ft], nombres, f"man_com_ed_{tipo}", cfg)
    if st.button("Guardar catálogo comercial", type="primary", key=f"man_com_guardar_{tipo}"):
        err, vistos = [], set()
        uni = CO._LINEA[tipo][4] if tipo in CO._LINEA else "t/h"
        for r_ in ed:
            if not r_.get("modelo"):
                continue
            vistos.add(str(r_["modelo"]).strip())
            try:
                m.guardar_comercial(dict(r_, tipo=tipo, unidad=r_.get("unidad") or uni,
                                         magnitud=CO._LINEA[tipo][3] if tipo in CO._LINEA else "Capacidad"))
            except ValueError as x:
                err.append(str(x))
        quitados = [f["modelo"] for f in ft if f["modelo"] not in vistos]
        for mo in quitados:
            m.eliminar_comercial(tipo, mo)
        (st.error if err else st.success)("; ".join(err) if err else
                                          f"Catálogo de {tipo} guardado{' y eliminados: ' + ', '.join(quitados) if quitados else ''}.")
    clave = PW.obtener_clave()
    if st.button("Buscar más tamaños en internet (Tavily)", key=f"man_com_web_{tipo}", disabled=not clave,
                 help="Una búsqueda de Tavily; los candidatos se revisan antes de guardarlos. Sin MTBF ni MTTR: la selección usa el Supuesto por tipo."):
        st.session_state["man_com_cand"] = SEL.tamanos_web(tipo, clave)
    cand = [c for c in st.session_state.get("man_com_cand") or [] if c["tipo"] == tipo]
    if cand:
        st.markdown("##### Candidatos de internet")
        C.mostrar_tabla(cand, _COLS_COM[:4] + _COLS_COM[7:10] + [("url", "URL", "txt", 0)])
        if st.button("Guardar los candidatos", key=f"man_com_web_guardar_{tipo}"):
            for c in cand:
                m.guardar_comercial(c)
            st.session_state["man_com_cand"] = []
            st.success(f"{len(cand)} modelos de internet guardados con su URL y fecha.")


def mostrar():
    """Dibuja la pestaña Mantenedor: valida el acceso docente, siembra las tablas vacías de la base y muestra sus siete subpestañas."""
    st.subheader("Mantenedor")
    with st.expander("?  Qué es el mantenedor y cómo se usa"):
        st.markdown(AYUDA)
    ok = _acceso()
    try:
        m = M.mantenedor(C.obtener_bd())
        if not m.contar()["catalogo_equipos"]:
            m.sembrar()
        elif not m.contar()["estados_material"]:
            m.sembrar_precedencia()
        if not m.contar()["catalogo_comercial"]:
            m.sembrar_comercial()
    except Exception as e:
        st.error(f"No se pudo abrir la base de datos del mantenedor: {e}")
        return
    if st.button("Actualizar catálogos de esta sesión", key="man_actualizar_catalogos",
                 help="Vuelve a leer los catálogos (Supabase o copia local) para que esta sesión tome lo que otro docente guardó."):
        from . import nube_ui as NU
        nivel, mensaje, _detalle = NU.actualizar_catalogos()
        (st.warning if nivel == "aviso" else st.info)(mensaje)
    t1, t2, t3, t4, t5, t6, t7 = st.tabs(["Desafíos", "Parámetros", "Catálogo de equipos", "Símbolos", "Precedencia", "Catálogo comercial",
                                          "Catálogos"])
    with t1:
        _tab_desafios(m, ok)
    with t2:
        _tab_parametros(m, ok)
    with t3:
        _tab_catalogo(m, ok)
    with t4:
        _tab_simbolos(m, ok)
    with t5:
        _tab_precedencia(m, ok)
    with t6:
        _tab_comercial(m, ok)
    with t7:
        _tab_catalogos(ok)
