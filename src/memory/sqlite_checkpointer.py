"""Checkpointer SQLite como Context Manager seguro (S05_D3 #54)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.sqlite import SqliteSaver


@contextmanager
def open_checkpointer(db_path: str) -> Iterator[SqliteSaver]:
    """Abre un SqliteSaver y garantiza el cierre de la conexión.

    El tipo efectivo de retorno es AbstractContextManager[SqliteSaver]
    (vía @contextmanager). La conexión se cierra en `finally` aunque el
    bloque lance excepción — sin fugas de handles.

    Nota: NO usamos SqliteSaver.from_conn_string() porque en
    langgraph-checkpoint-sqlite 3.x hace `with sqlite3.connect(...)`,
    que es un CM de transacción y NO cierra la conexión. El contrato
    exige "Salida: cierra conexión", así que gestionamos conn manualmente.
    """
    conn = sqlite3.connect(db_path, check_same_thread=False)
    try:
        yield SqliteSaver(conn)
    finally:
        conn.close()
