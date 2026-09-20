"""Webhooks de servicios externos. No dependen de g.tenant: cada evento trae su propio tenant_id."""

import logging

from flask import Blueprint, request

from . import billing

logger = logging.getLogger(__name__)

bp = Blueprint("webhooks", __name__, url_prefix="/webhooks")


@bp.post("/stripe")
def stripe_webhook():
    payload = request.get_data()
    firma = request.headers.get("Stripe-Signature", "")
    try:
        resultado = billing.handle_webhook_event(payload, firma)
    except Exception as error:
        logger.exception("Error al procesar el webhook de Stripe")
        return {"error": str(error)}, 400
    return resultado
