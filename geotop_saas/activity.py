"""
Registro de actividad: quién subió un certificado, quién lo anuló y cuándo.

Se guarda como un JSON por mes dentro del mismo bucket de la empresa
(_actividad/2026-09.json), igual que el registro de certificados. Un bucket
S3 no admite "agregar una línea" de verdad, así que cada evento nuevo lee el
archivo del mes, le agrega el evento y lo vuelve a guardar. Con el volumen de
una pyme (decenas de eventos al día, no miles por segundo) es más que
suficiente y evita montar una base de datos solo para esto.
"""

import uuid
from datetime import datetime, timezone

MAX_EVENTOS_POR_MES = 5000


def _clave_mes(momento=None):
    momento = momento or datetime.now(timezone.utc)
    return f"_actividad/{momento.strftime('%Y-%m')}.json"


def log(storage, action, actor=None, **detalle):
    """
    Agrega un evento al registro del mes actual.

    actor: dict con al menos {"id", "name"}, o None si nadie inició sesión
    (empresa sin contraseña configurada).
    """
    momento = datetime.now(timezone.utc)
    clave = _clave_mes(momento)

    evento = {
        "id": uuid.uuid4().hex[:10],
        "at": momento.isoformat(),
        "action": action,
        "user_id": (actor or {}).get("id"),
        "user_name": (actor or {}).get("name", "Sistema"),
    }
    evento.update(detalle)

    datos = storage.get_json(clave) or {"events": []}
    eventos = datos.get("events", [])
    eventos.append(evento)
    # Si un mes se llena demasiado, se recorta lo más viejo antes de guardar
    if len(eventos) > MAX_EVENTOS_POR_MES:
        eventos = eventos[-MAX_EVENTOS_POR_MES:]
    storage.put_json(clave, {"events": eventos})
    return evento


def _meses_recientes(cantidad):
    """Últimos N meses (incluido el actual), del más reciente al más viejo."""
    momento = datetime.now(timezone.utc).replace(day=1)
    meses = []
    for _ in range(cantidad):
        meses.append(momento)
        anterior_mes = momento.month - 1 or 12
        anterior_anio = momento.year - 1 if momento.month == 1 else momento.year
        momento = momento.replace(year=anterior_anio, month=anterior_mes)
    return meses


def list_recent(storage, limit=100, meses_a_revisar=4):
    """
    Últimos eventos, del más nuevo al más viejo, revisando los meses más
    recientes hasta juntar 'limit' eventos o agotar 'meses_a_revisar'.
    """
    eventos = []
    for momento in _meses_recientes(meses_a_revisar):
        datos = storage.get_json(_clave_mes(momento))
        if not datos:
            continue
        eventos.extend(datos.get("events", []))
        if len(eventos) >= limit:
            break

    eventos.sort(key=lambda e: e.get("at", ""), reverse=True)
    return eventos[:limit]
