"""Thread config para el checkpointer de LangGraph (S05_D3 #54).

Valida el thread_id con whitelist estricta (fullmatch) para prevenir
inyección SQL cuando el thread_id se use en consultas (T4).
"""

from __future__ import annotations

import re

from langchain_core.runnables import RunnableConfig

# Whitelist: alfanuméricos + `_ . : -`, longitud 1..64.
# Rechaza comillas, `;`, espacios, `--`, strings largos.
_ALLOWED_THREAD_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")


def config_for_phone(phone: str) -> RunnableConfig:
    """Devuelve el config de LangGraph para el teléfono dado.

    Raises:
        ValueError: si `phone` no cumple la whitelist de thread_id.
    """
    if not isinstance(phone, str) or not _ALLOWED_THREAD_ID.fullmatch(phone):
        raise ValueError(
            f"thread_id inválido: {phone!r}. Debe cumplir {_ALLOWED_THREAD_ID.pattern}"
        )
    return {"configurable": {"thread_id": phone}}
