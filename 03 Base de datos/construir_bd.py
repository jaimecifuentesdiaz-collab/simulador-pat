# Título: Arma simulador_pat.db desde cero
"""Arma simulador_pat.db desde cero: esquema, proyecto «Planta basada en Agrozzi», fuentes del Capítulo 1 y catálogos genéricos de la
herramienta docente. Los parámetros por defecto de los equipos ya no se copian a la base (la tabla antigua parametros_catalogo se
retiró, decisión D5): están en el catálogo cat_equipo_parametro, que se lee de Supabase, de la copia local o del programa. La copia
local (tablas cat_ y cat_version_local, esquema.sql) se crea cuando el docente guarda su primer cambio en el Mantenedor.

Uso (desde cualquier carpeta):
    python construir_bd.py                 (usa el CSV de fuentes que trae el paquete)
    python construir_bd.py --indice RUTA

La base se arma en una carpeta temporal y se copia al final, para no dejar archivos de bloqueo en la carpeta sincronizada.
"""
from __future__ import annotations
import argparse, shutil, sys, tempfile
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(RAIZ / "02 Motor de calculo Python"))

from pat_sim.datos import bd as bdmod, fuentes_indice  # noqa: E402
from pat_sim.datos import genericos  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--indice", default="")
    ap.add_argument("--destino", default=str(AQUI / "simulador_pat.db"))
    a = ap.parse_args()
    if a.indice and Path(a.indice).exists():
        n = fuentes_indice.armar_csv(a.indice, bdmod.CSV_FUENTES)
        print(f"Fuentes leídas del índice: {n} (guardadas en {bdmod.CSV_FUENTES.name})")
    else:
        print(f"No encuentro el índice {a.indice}; se usa el CSV que ya está en el paquete")
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t) / "simulador_pat.db"
        base = bdmod.BaseDatos(tmp)
        print("Precarga:", base.precargar())
        print("Contenido:", base.contar())
        print("Parámetros por defecto en el catálogo cat_equipo_parametro:", len(base.parametros_catalogo()))
        g = genericos.BaseGenericos(base, sembrar=False)
        print("Catálogos genéricos:", g.sembrar())
        print("Tablas genéricas:", g.contar())
        destino = Path(a.destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists():
            resp = destino.with_name(destino.stem + "_respaldo_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".db")
            shutil.copyfile(destino, resp); print("Respaldo de la base anterior:", resp)
        shutil.copyfile(tmp, destino)
    print("Base guardada en", destino)


if __name__ == "__main__":
    main()
