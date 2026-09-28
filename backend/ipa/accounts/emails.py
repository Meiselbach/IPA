"""Transactional emails (activation, password reset) in Catalan, Spanish and English.

Emails are delivered after the database transaction commits and, outside tests, in a
background thread so response times do not reveal whether an account exists.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

logger = logging.getLogger(__name__)

_TEMPLATES: dict[str, dict[str, tuple[str, str]]] = {
    "activation": {
        "ca": (
            "Activa el teu compte IPA — {school}",
            "Hola {name},\n\nS'ha creat un compte per a tu a la plataforma IPA de {school}.\n"
            "Obre aquest enllaç per triar la teva contrasenya (caduca en {hours} hores):\n\n"
            "{link}\n\nSi no esperaves aquest missatge, pots ignorar-lo.\n",
        ),
        "es": (
            "Activa tu cuenta IPA — {school}",
            "Hola {name},\n\nSe ha creado una cuenta para ti en la plataforma IPA de {school}.\n"
            "Abre este enlace para elegir tu contraseña (caduca en {hours} horas):\n\n"
            "{link}\n\nSi no esperabas este mensaje, puedes ignorarlo.\n",
        ),
        "en": (
            "Activate your IPA account — {school}",
            "Hello {name},\n\n"
            "An account has been created for you on the IPA platform of {school}.\n"
            "Open this link to choose your password (expires in {hours} hours):\n\n"
            "{link}\n\nIf you did not expect this message, you can ignore it.\n",
        ),
    },
    "password_reset": {
        "ca": (
            "Restabliment de contrasenya IPA — {school}",
            "Hola {name},\n\nHem rebut una sol·licitud per restablir la teva contrasenya.\n"
            "Obre aquest enllaç per triar-ne una de nova (caduca en {minutes} minuts):\n\n"
            "{link}\n\nSi no l'has demanat tu, ignora aquest missatge: la teva contrasenya "
            "no canviarà.\n",
        ),
        "es": (
            "Restablecimiento de contraseña IPA — {school}",
            "Hola {name},\n\nHemos recibido una solicitud para restablecer tu contraseña.\n"
            "Abre este enlace para elegir una nueva (caduca en {minutes} minutos):\n\n"
            "{link}\n\nSi no lo has pedido tú, ignora este mensaje: tu contraseña no cambiará.\n",
        ),
        "en": (
            "IPA password reset — {school}",
            "Hello {name},\n\nWe received a request to reset your password.\n"
            "Open this link to choose a new one (expires in {minutes} minutes):\n\n"
            "{link}\n\nIf you did not request this, ignore this message; your password "
            "will not change.\n",
        ),
    },
}


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    body: str


def render(kind: str, language: str, **params: object) -> tuple[str, str]:
    templates = _TEMPLATES[kind]
    subject, body = templates.get(language) or templates["ca"]
    return subject.format(**params), body.format(**params)


def _deliver(message: OutgoingEmail) -> None:
    try:
        send_mail(message.subject, message.body, settings.DEFAULT_FROM_EMAIL, [message.to])
    except Exception:
        # The address is not logged (personal data); the request id correlates the failure.
        logger.exception("Email delivery failed")


def send_after_commit(message: OutgoingEmail) -> None:
    def dispatch() -> None:
        if settings.IPA_EMAIL_ASYNC:
            threading.Thread(target=_deliver, args=(message,), daemon=True).start()
        else:
            _deliver(message)

    transaction.on_commit(dispatch)
