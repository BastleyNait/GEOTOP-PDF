"""
Cobro: suscripción mensual con Stripe y límites por plan.

Cada empresa guarda su estado de facturación como un JSON más en su propio
bucket (_facturacion/estado.json), igual que el resto del sistema. Stripe es
opcional: si no hay STRIPE_SECRET_KEY configurada, el checkout queda
desactivado pero el resto de la aplicación sigue funcionando -pensado para
que el despliegue de una sola empresa (plan "manual") no necesite Stripe.
"""

import logging
import os
from datetime import datetime, timezone

from . import activity, users

logger = logging.getLogger(__name__)

ESTADO_KEY = "_facturacion/estado.json"

# Moneda en la que se cobra de verdad en este despliegue ("pen" o "usd").
# Los precios de PLANS siempre se muestran en soles y dólares a la vez -para
# que la empresa vea el equivalente-, pero el cobro con Stripe ocurre en una
# sola moneda por despliegue (el Price de Stripe ya está creado en esa
# moneda; ver STRIPE_PRICE_<PLAN> más abajo).
BILLING_CURRENCY = os.getenv("BILLING_CURRENCY", "pen")

# Tipo de cambio de referencia (soles por dólar) solo para mostrar el
# equivalente en pantalla cuando hace falta. No se actualiza solo: es una
# foto de setiembre de 2026 (BCRP). Revisar SAAS.md antes de confiar en él
# para algo más que una referencia.
TIPO_CAMBIO_REFERENCIA = 3.36

# None en un límite significa "sin límite".
#
# "firma" indica qué firma digital incluye el plan -es la diferencia real
# entre planes, más que el volumen-. Ver SAAS.md, sección "Planes y precios":
#   "no"         -> sin firma digital. El proceso físico sigue las tres
#                   pasadas de siempre: imprimir, firmar y sellar a mano,
#                   escanear, subir, y volver a imprimir el QR encima. Este
#                   plan no agiliza nada, solo suma el respaldo en la nube y
#                   la verificación pública por QR.
#   "propia"     -> sello de la propia plataforma (certificado emitido por
#                   nosotros, no acreditado por INDECOPI). Reduce el proceso
#                   a una sola pasada y certifica que el PDF no se alteró
#                   después de emitido, pero no tiene el respaldo legal de
#                   una entidad acreditada -un lector de PDF ajeno no lo
#                   valida como "firma electrónica" sin instalar antes
#                   nuestro certificado raíz-.
#   "acreditada" -> firma con el certificado digital acreditado por INDECOPI
#                   que la propia empresa compra a un PSC (Llama.pe, ABCiD,
#                   Camerfirma Perú...), tipo "Agente Automatizado"
#                   (~S/708 al año, aparte de esta suscripción -no lo
#                   revendemos nosotros-). Una sola pasada y validez legal
#                   plena, reconocida por cualquier lector de PDF.
PLANS = {
    "basico": {
        "name": "Básico",
        "price_pen": 99,
        "price_usd": 29,
        "firma": "no",
        "max_certificados_mes": 150,
        "max_usuarios": 3,
    },
    "integridad": {
        "name": "Integridad",
        "price_pen": 199,
        "price_usd": 59,
        "firma": "propia",
        "max_certificados_mes": 400,
        "max_usuarios": 6,
    },
    "profesional": {
        "name": "Profesional",
        "price_pen": 349,
        "price_usd": 99,
        "firma": "acreditada",
        "max_certificados_mes": 1500,
        "max_usuarios": 15,
    },
}

# Texto para mostrar junto a cada nivel de firma (settings.html y la lista
# de planes al dar de alta una empresa lo usan para no repetir el condicional).
FIRMA_ETIQUETAS = {
    "no": "Sin firma digital",
    "propia": "Sello propio (no acreditado)",
    "acreditada": "Firma acreditada (INDECOPI)",
}

DEFAULT_STATE = {"status": "activo", "stripe_customer_id": None, "stripe_subscription_id": None, "current_period_end": None}


class LimiteAlcanzado(Exception):
    """La empresa llegó al límite de su plan."""


def plan_info(tenant):
    if tenant.plan == "manual":
        # Despliegue propio (como el de GEOTOP hoy): no hay límites ni cobro
        # por este sistema, pero igual mostramos si la firma está activa.
        firma = "acreditada" if tenant.signing.enabled else "no"
        return {
            "name": "Despliegue propio", "price_pen": 0, "price_usd": 0,
            "firma": firma, "max_certificados_mes": None, "max_usuarios": None,
        }
    return PLANS.get(tenant.plan, PLANS["basico"])


def get_state(storage):
    estado = storage.get_json(ESTADO_KEY)
    if not estado:
        return dict(DEFAULT_STATE)
    combinado = dict(DEFAULT_STATE)
    combinado.update(estado)
    return combinado


def save_state(storage, estado):
    estado = dict(estado)
    estado["updated_at"] = datetime.now(timezone.utc).isoformat()
    storage.put_json(ESTADO_KEY, estado)
    return estado


def is_active(tenant, storage):
    """Si la empresa puede seguir usando el sistema (aparte de tenant.active, que decide la plataforma)."""
    if tenant.plan == "manual":
        return True
    return get_state(storage).get("status") in ("activo", "prueba")


def _eventos_del_mes(storage, accion):
    ahora = datetime.now(timezone.utc)
    datos = storage.get_json(f"_actividad/{ahora.strftime('%Y-%m')}.json") or {"events": []}
    return sum(1 for evento in datos.get("events", []) if evento.get("action") == accion)


def certificados_emitidos_este_mes(storage):
    return _eventos_del_mes(storage, "certificado.emitido")


def check_certificate_limit(tenant, storage):
    """Levanta LimiteAlcanzado si la empresa ya usó su cupo de certificados del mes."""
    limite = plan_info(tenant).get("max_certificados_mes")
    if limite is None:
        return
    usados = certificados_emitidos_este_mes(storage)
    if usados >= limite:
        raise LimiteAlcanzado(
            f"Se alcanzó el límite de {limite} certificados de este mes para el plan {plan_info(tenant)['name']}. "
            "Amplía tu plan para seguir emitiendo."
        )


def check_user_limit(tenant, storage):
    limite = plan_info(tenant).get("max_usuarios")
    if limite is None:
        return
    activos = users.count_active(storage)
    if activos >= limite:
        raise LimiteAlcanzado(
            f"El plan {plan_info(tenant)['name']} permite hasta {limite} usuarios activos. "
            "Desactiva alguno o amplía tu plan para agregar más."
        )


def usage_summary(tenant, storage):
    info = plan_info(tenant)
    return {
        "plan": info,
        "certificados_usados": certificados_emitidos_este_mes(storage),
        "usuarios_activos": users.count_active(storage),
        "estado": get_state(storage) if tenant.plan != "manual" else None,
    }


# ----- Stripe (opcional) -----


def stripe_enabled():
    return bool(os.getenv("STRIPE_SECRET_KEY"))


def _stripe():
    import stripe
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
    return stripe


def _price_env(plan_id):
    return os.getenv(f"STRIPE_PRICE_{plan_id.upper()}")


def create_checkout_session(tenant, plan_id, success_url, cancel_url, customer_email=None):
    if not stripe_enabled():
        raise RuntimeError("Stripe no está configurado (falta STRIPE_SECRET_KEY)")
    if plan_id not in PLANS:
        raise ValueError("Plan no válido")

    price_id = _price_env(plan_id)
    if not price_id:
        raise RuntimeError(f"Falta configurar STRIPE_PRICE_{plan_id.upper()} con el precio de Stripe")

    stripe = _stripe()
    return stripe.checkout.Session.create(
        mode="subscription",
        line_items=[{"price": price_id, "quantity": 1}],
        success_url=success_url,
        cancel_url=cancel_url,
        customer_email=customer_email,
        client_reference_id=tenant.id,
        metadata={"tenant_id": tenant.id, "plan": plan_id},
        subscription_data={"metadata": {"tenant_id": tenant.id, "plan": plan_id}},
    )


def create_billing_portal_session(tenant, storage, return_url):
    if not stripe_enabled():
        raise RuntimeError("Stripe no está configurado (falta STRIPE_SECRET_KEY)")
    estado = get_state(storage)
    if not estado.get("stripe_customer_id"):
        raise RuntimeError("Esta empresa todavía no tiene una suscripción de Stripe")
    stripe = _stripe()
    return stripe.billing_portal.Session.create(customer=estado["stripe_customer_id"], return_url=return_url)


def _storage_for_tenant_id(tenant_id):
    """Localiza el bucket de una empresa a partir de su id, para el webhook de Stripe."""
    from .config import tenant_from_env
    from .storage import Storage
    from . import control

    registro = control.get_tenant_record(tenant_id)
    if registro:
        from .config import _tenant_from_dict
        tenant = _tenant_from_dict(tenant_id, registro, tenant_from_env())
    else:
        tenant = tenant_from_env()
        if tenant.id != tenant_id:
            return None, None
    return tenant, Storage(tenant.storage)


def handle_webhook_event(payload, signature):
    """Procesa un evento de Stripe y actualiza el estado de facturación de la empresa."""
    if not stripe_enabled():
        raise RuntimeError("Stripe no está configurado")

    stripe = _stripe()
    webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    if webhook_secret:
        evento = stripe.Webhook.construct_event(payload, signature, webhook_secret)
    else:
        import json
        evento = json.loads(payload)

    tipo = evento["type"]
    objeto = evento["data"]["object"]
    metadata = objeto.get("metadata") or {}
    tenant_id = metadata.get("tenant_id")

    if not tenant_id:
        logger.warning("Webhook de Stripe sin tenant_id en metadata (%s)", tipo)
        return {"ignored": True}

    tenant, storage = _storage_for_tenant_id(tenant_id)
    if not storage:
        logger.warning("Webhook de Stripe para una empresa desconocida: %s", tenant_id)
        return {"ignored": True}

    if tipo == "checkout.session.completed":
        estado = get_state(storage)
        estado.update({
            "status": "activo",
            "stripe_customer_id": objeto.get("customer"),
            "stripe_subscription_id": objeto.get("subscription"),
            "plan": metadata.get("plan"),
        })
        save_state(storage, estado)
        activity.log(storage, "facturacion.activada", plan=metadata.get("plan"))

    elif tipo in ("customer.subscription.updated", "customer.subscription.deleted"):
        estado = get_state(storage)
        stripe_status = objeto.get("status")
        mapa = {"active": "activo", "trialing": "prueba", "past_due": "vencido", "canceled": "cancelado", "unpaid": "vencido"}
        estado["status"] = mapa.get(stripe_status, "cancelado" if tipo.endswith("deleted") else estado["status"])
        estado["current_period_end"] = objeto.get("current_period_end")
        save_state(storage, estado)
        activity.log(storage, "facturacion.actualizada", estado=estado["status"])

    return {"ok": True}
