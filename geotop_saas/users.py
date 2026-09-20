"""
Usuarios con nombre.

La versión anterior tenía una sola contraseña por empresa: cualquiera que la
supiera podía subir o anular certificados, y no quedaba forma de saber quién
hizo qué. Este módulo guarda una lista de personas por empresa (nombre,
correo, rol) en el mismo bucket que ya usa la empresa, como un JSON más
-igual que el registro de certificados-, sin necesitar una base de datos.

Cada empresa tiene su propio índice de usuarios (aislado del resto), y el
panel de plataforma (control.py) reutiliza las mismas funciones para la
lista de administradores de la plataforma, guardando su índice en el bucket
de control en vez de en el de una empresa.
"""

import re
import uuid
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

INDEX_KEY = "_usuarios/index.json"

ROLES = ("admin", "operador")


def _now():
    return datetime.now(timezone.utc).isoformat()


def _normaliza_correo(correo):
    return (correo or "").strip().lower()


def _valida_correo(correo):
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo or ""))


def list_users(storage, key=INDEX_KEY):
    datos = storage.get_json(key)
    return (datos or {}).get("users", [])


def _guardar(storage, usuarios, key=INDEX_KEY):
    storage.put_json(key, {"users": usuarios})


def has_users(storage, key=INDEX_KEY):
    return len(list_users(storage, key)) > 0


def get_user(storage, user_id, key=INDEX_KEY):
    for usuario in list_users(storage, key):
        if usuario["id"] == user_id:
            return usuario
    return None


def get_user_by_email(storage, correo, key=INDEX_KEY):
    correo = _normaliza_correo(correo)
    for usuario in list_users(storage, key):
        if usuario["email"] == correo:
            return usuario
    return None


class UsuarioInvalido(ValueError):
    """Los datos del usuario no se pueden guardar tal cual."""


def create_user(storage, name, email, password, role="operador", key=INDEX_KEY):
    nombre = (name or "").strip()
    correo = _normaliza_correo(email)
    role = role if role in ROLES else "operador"

    if not nombre:
        raise UsuarioInvalido("El nombre no puede estar vacío")
    if not _valida_correo(correo):
        raise UsuarioInvalido("El correo no es válido")
    if not password or len(password) < 8:
        raise UsuarioInvalido("La contraseña debe tener al menos 8 caracteres")

    usuarios = list_users(storage, key)
    if any(u["email"] == correo for u in usuarios):
        raise UsuarioInvalido("Ya existe un usuario con ese correo")

    usuario = {
        "id": uuid.uuid4().hex[:12],
        "name": nombre,
        "email": correo,
        "password_hash": generate_password_hash(password),
        "role": role,
        "active": True,
        "created_at": _now(),
        "last_login_at": None,
    }
    usuarios.append(usuario)
    _guardar(storage, usuarios, key)
    return usuario


def set_active(storage, user_id, active, key=INDEX_KEY):
    usuarios = list_users(storage, key)
    encontrado = None
    for usuario in usuarios:
        if usuario["id"] == user_id:
            usuario["active"] = bool(active)
            encontrado = usuario
            break
    if encontrado:
        _guardar(storage, usuarios, key)
    return encontrado


def set_role(storage, user_id, role, key=INDEX_KEY):
    if role not in ROLES:
        raise UsuarioInvalido("Rol no válido")
    usuarios = list_users(storage, key)
    encontrado = None
    for usuario in usuarios:
        if usuario["id"] == user_id:
            usuario["role"] = role
            encontrado = usuario
            break
    if encontrado:
        _guardar(storage, usuarios, key)
    return encontrado


def set_password(storage, user_id, password, key=INDEX_KEY):
    if not password or len(password) < 8:
        raise UsuarioInvalido("La contraseña debe tener al menos 8 caracteres")
    usuarios = list_users(storage, key)
    encontrado = None
    for usuario in usuarios:
        if usuario["id"] == user_id:
            usuario["password_hash"] = generate_password_hash(password)
            encontrado = usuario
            break
    if encontrado:
        _guardar(storage, usuarios, key)
    return encontrado


def count_active(storage, key=INDEX_KEY):
    return sum(1 for u in list_users(storage, key) if u.get("active", True))


def verify_login(storage, email, password, key=INDEX_KEY):
    """Devuelve el usuario si la combinación correo/contraseña es válida y está activo."""
    usuario = get_user_by_email(storage, email, key)
    if not usuario or not usuario.get("active", True):
        return None
    if not check_password_hash(usuario["password_hash"], password or ""):
        return None
    return usuario


def mark_login(storage, user_id, key=INDEX_KEY):
    usuarios = list_users(storage, key)
    for usuario in usuarios:
        if usuario["id"] == user_id:
            usuario["last_login_at"] = _now()
            break
    _guardar(storage, usuarios, key)
