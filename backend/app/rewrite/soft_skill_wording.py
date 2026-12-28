"""Conservative wording for a communication note whose audience and purpose are explicit."""

import re
import unicodedata

from app.rewrite.normalize import squash

_COMMUNICATION = re.compile(
    r"(?:alta |buena |clara |fluida )?comunicacion con "
    r"(?P<audience>.+?)"
    r"(?P<purpose> para (?:poder )?implementar (?:los )?(?:requerimientos|requisitos) "
    r"(?:del|de) negocio)?"
)
_AUDIENCES = {
    "stakeholders": "stakeholders",
    "miembros del equipo": "members of my team",
    "miembros de otros equipos": "members of other teams",
    "miembros del equipo y de otros equipos": "members of my team and other teams",
}


def literal_communication_bullet(context: str) -> str | None:
    """Use only audience and purpose phrases present in a fully recognized Spanish note."""
    normalized = squash(context.casefold()).rstrip(".")
    normalized = "".join(
        ch for ch in unicodedata.normalize("NFD", normalized) if not unicodedata.combining(ch)
    )
    match = _COMMUNICATION.fullmatch(normalized)
    if not match:
        return None
    audience = []
    for phrase in match["audience"].split(" y con "):
        wording = _AUDIENCES.get(phrase)
        if wording is None:
            return None
        audience.append(wording)
    purpose = " to implement requirements from the business" if match["purpose"] else ""
    return f"Used communication skills with {' and '.join(audience)}{purpose}."
