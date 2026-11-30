"""Clave docente única: se guarda y se comprueba con PBKDF2-HMAC-SHA256 con sal aleatoria, sin ningún valor por defecto.

El hash esperado viene solo de los secretos de Streamlit o de una variable de entorno (``PROFESOR_CLAVE_HASH``, formato
«pbkdf2_sha256$iteraciones$sal$hash»). Si no está configurado, el acceso docente queda cerrado (origen «sin_clave») y la
aplicación sigue funcionando en solo lectura. Por compatibilidad se acepta, con aviso de migración, el secreto antiguo
``PROFESOR_CLAVE_SHA256`` (64 caracteres hexadecimales). La clave en claro nunca se escribe en el código ni en los registros.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re

from .genericos import ITERACIONES, hash_clave, verificar_clave
NOMBRE_SECRETO = "PROFESOR_CLAVE_HASH"
NOMBRE_SECRETO_ANTIGUO = "PROFESOR_CLAVE_SHA256"
SIN_CLAVE = "sin_clave"
AVISO_SIN_CLAVE = ("El acceso docente está cerrado: no hay una clave docente configurada. Fije el secreto "
                   f"{NOMBRE_SECRETO} (formato «pbkdf2_sha256$iteraciones$sal$hash») en los secretos o en las variables de entorno.")
AVISO_ANTIGUO = (f"Se usa el secreto antiguo {NOMBRE_SECRETO_ANTIGUO} (SHA-256 sin sal). Migre a {NOMBRE_SECRETO} con un hash PBKDF2.")
_RE_HEX64 = re.compile(r"[0-9a-f]{64}")


def hash_clave_docente(clave: str, sal: str | None = None, iteraciones: int = ITERACIONES) -> str:
    """«pbkdf2_sha256$iteraciones$sal$hash» de la clave, con sal aleatoria de 16 bytes si no se da una (hexadecimal)."""
    if iteraciones < 1:
        raise ValueError("Las iteraciones deben ser positivas")
    return hash_clave(clave, sal, iteraciones)


def _valor(fuente, nombre: str) -> str:
    """Texto del secreto «nombre» de una fuente tipo diccionario; vacío si no existe o si leerla falla."""
    if fuente is None:
        return ""
    try:
        v = fuente.get(nombre)
    except Exception:
        return ""
    return "" if v is None else str(v).strip()


def hash_esperado(secretos=None, entorno=None) -> tuple[str, str]:
    """(hash esperado, origen). Origen: «secrets», «entorno», «secrets_antiguo», «entorno_antiguo» o «sin_clave»
    (hash vacío). No hay clave por defecto."""
    entorno = os.environ if entorno is None else entorno
    for nombre, sufijo in ((NOMBRE_SECRETO, ""), (NOMBRE_SECRETO_ANTIGUO, "_antiguo")):
        for origen, fuente in (("secrets", secretos), ("entorno", entorno)):
            v = _valor(fuente, nombre)
            if v:
                return (v if not sufijo else v.lower()), origen + sufijo
    return "", SIN_CLAVE


def verificar_clave_docente(clave: str, esperado: str) -> bool:
    """True si la clave coincide con el hash esperado (PBKDF2 o, solo por compatibilidad, SHA-256 simple).
    Falso si la clave o el hash están vacíos o el hash tiene un formato desconocido. Comparación en tiempo constante."""
    if not clave or not esperado:
        return False
    esperado = esperado.strip()
    partes = esperado.split("$")
    if partes[0] == "pbkdf2_sha256" and len(partes) == 4:
        try:
            return verificar_clave(clave, esperado)
        except (ValueError, TypeError):
            return False
    e = esperado.lower()
    if _RE_HEX64.fullmatch(e):
        return hmac.compare_digest(hashlib.sha256(clave.encode("utf-8")).hexdigest(), e)
    return False


def acceso_abierto(origen: str) -> bool:
    """True si hay una clave docente configurada (el origen no es «sin_clave»)."""
    return origen != SIN_CLAVE


def es_docente(g, usuario: str, clave: str, secretos=None, entorno=None) -> bool:
    """Docente con usuario y clave propios (tabla usuarios), o clave única de los secretos (solo si está configurada),
    o usuario «profesor» de usuarios_rol del Mantenedor. ``g`` es el acceso a datos genéricos (BaseGenericos)."""
    u = g.autenticar(usuario, clave) if usuario else None
    if u is not None and u["rol"] == "docente":
        return True
    esperado, origen = hash_esperado(secretos, entorno)
    if acceso_abierto(origen) and verificar_clave_docente(clave, esperado):
        return True
    if usuario:
        import sqlite3
        from . import mantenedor as M
        try:
            return M.mantenedor(g.bd).rol_de(usuario, clave) == "profesor"
        except sqlite3.Error:
            return False
    return False
