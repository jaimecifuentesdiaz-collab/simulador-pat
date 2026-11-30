# Título: Corre el banco de pruebas con los catálogos de las etapas 1, 2, 3, 4a y 4b leídos desde la copia local o desde Supabase falso
"""Corre el banco de pruebas sin internet con los catálogos de las etapas 1, 2, 3, 4a y 4b leídos desde la copia local (SQLite) o desde Supabase falso.

El banco, por sí solo, no lee ningún catálogo: sin una lectura previa los módulos entregan las constantes del código. Este script lee
las 34 tablas de las etapas 1, 2, 3, 4a y 4b antes de empezar (la etapa 4b lee de nuevo cat_equipo_parametro y cat_parametro_defecto, que ya
estaban en la lista), deja PAT_SIM_CATALOGOS con ese origen y corre todas las pruebas del banco salvo test_catalogos_lectura.py,
test_catalogos_etapa1.py a test_catalogos_etapa4b.py, test_mantenedor_catalogos.py y test_control_catalogos.py, que vacían o reemplazan la caché a propósito. Así test_agrozzi.py corre con los parámetros de la
línea de tomate, de la caldera y de la partida de la planta basada en Agrozzi leídos del origen. Al final informa cuántas llamadas a
catalogos.catalogo() se atendieron desde el origen.

Uso, desde la raíz del proyecto:
    B="$PWD/05 Pruebas y capturas/Banco de pruebas sin internet"
    PYTHONPATH="$B:$PWD/02 Motor de calculo Python" python3 "02 Motor de calculo Python/tests/banco_con_origen.py" local
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
CORRER = RAIZ / "05 Pruebas y capturas" / "Banco de pruebas sin internet" / "correr.py"
EXCLUIDOS = ("test_catalogos_lectura", "test_catalogos_etapa1", "test_catalogos_etapa2", "test_catalogos_etapa3", "test_catalogos_etapa4a",
             "test_catalogos_etapa4b", "test_mantenedor_catalogos", "test_control_catalogos")
TABLAS = ("cat_fuente", "cat_cita", "cat_grupo_funcion", "cat_funcion_proceso", "cat_iso_categoria", "cat_norma_letra", "cat_simbolo",
          "cat_isa_senal", "cat_isa_pista", "cat_lazo_tipico", "cat_lazo_miembro",
          "cat_costo_referencia", "cat_equipo", "cat_equipo_referencia", "cat_tamano_comercial", "cat_diametro_nominal", "cat_factor_costo",
          "cat_internacion_pais", "cat_parametro_global",
          "cat_tipo_demanda", "cat_tipo_planta", "cat_operacion_tipo", "cat_compatibilidad", "cat_modelo_planta", "cat_tamano_planta",
          "cat_estado_material", "cat_precedencia", "cat_perfil_demanda", "cat_distribucion_llegada", "cat_desafio", "cat_calidad_variable",
          "cat_parametro_defecto", "cat_layout_familia", "cat_equipo_parametro")


def leer_tablas(origen: str) -> dict:
    """Lee las tablas de las etapas 1, 2, 3, 4a y 4b desde el origen (local o nube) y devuelve las lecturas; falla si alguna viene de otro origen."""
    from pat_sim.datos import catalogos as CAT, catalogos_carga as CC
    from test_catalogos_lectura import _servidor
    bd = str(pathlib.Path(tempfile.mkdtemp()) / "espejo.db")
    if origen == "local":
        for t in TABLAS:
            CAT.escribir_espejo(bd, t, list(reversed(CC.filas(t))), 1)
        lecturas = {t: CAT.leer(t, bd=bd, origen="local") for t in TABLAS}
    else:
        lecturas = CAT.sincronizar(_servidor(*TABLAS).cliente(), bd=bd, tablas=list(TABLAS))
    assert all(l.origen == origen for l in lecturas.values()), {t: l.origen for t, l in lecturas.items()}
    return lecturas


def correr_banco(carpeta: str) -> None:
    """Ejecuta correr.py sobre la carpeta de pruebas sin los archivos excluidos."""
    texto = CORRER.read_text(encoding="utf-8")
    original = 'sorted(carpeta.glob("test_*.py"))'
    assert original in texto, "correr.py cambió: actualice este script"
    texto = texto.replace(original, f'sorted(f for f in carpeta.glob("test_*.py") if f.stem not in {EXCLUIDOS!r})')
    sys.argv = ["correr.py", carpeta]
    exec(compile(texto, str(CORRER), "exec"), {"__name__": "__main__", "__file__": str(CORRER)})


def principal(origen: str) -> None:
    """Lee los catálogos desde el origen, corre el banco y cuenta las llamadas a catalogo() atendidas."""
    if origen not in ("local", "nube"):
        raise SystemExit("Uso: banco_con_origen.py local|nube")
    sys.path.insert(0, str(AQUI))
    from pat_sim.datos import catalogos as CAT
    os.environ[CAT.VARIABLE_ORIGEN] = origen
    lecturas = leer_tablas(origen)
    print("Catálogos leídos:", CAT.resumen(lecturas), flush=True)
    llamadas = [0]
    original = CAT.catalogo

    def contar(*args, **kwargs):
        """Llama a catalogo() y cuenta la llamada."""
        llamadas[0] += 1
        return original(*args, **kwargs)

    CAT.catalogo = contar
    try:
        correr_banco(str(AQUI))
    finally:
        vivas = sum(1 for t in TABLAS if CAT._ULTIMA.get(t) is not None and CAT._ULTIMA[t].origen == origen)
        print(f"Tablas aún leídas desde {origen}: {vivas} de {len(TABLAS)}; llamadas a catalogo(): {llamadas[0]}")


if __name__ == "__main__":
    principal(sys.argv[1] if len(sys.argv) > 1 else "")
