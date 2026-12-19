"""CLI para probar el grafo SIN WhatsApp (contrato S05 D1 + S05 D3).

Uso: python -m agents.cli [--phone TEL] [--tenant ID] [--db RUTA] TEXTO
"""

import argparse
import sys
from contextlib import ExitStack

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from infrastructure.wiring import build_default_graph
from memory import config_for_phone, open_checkpointer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agents.cli")
    parser.add_argument("--phone", default="51900000000")
    parser.add_argument("--tenant", default="hola_mujer")
    parser.add_argument(
        "--db",
        default=None,
        help="Ruta al archivo SQLite del checkpointer (memoria persistente).",
    )
    parser.add_argument("texto")
    args = parser.parse_args(argv)

    # Contrato §5.1: config_for_phone valida el thread_id (fullmatch) y
    # devuelve {"configurable": {"thread_id": phone}}.
    config: RunnableConfig = config_for_phone(args.phone)

    # Contrato §5.5: entrada = solo messages, phone, tenant.
    # NUNCA intent/status en invocaciones subsiguientes: pisarían el estado
    # guardado en el checkpointer.
    entrada = {
        "messages": [HumanMessage(content=args.texto)],
        "phone": args.phone,
        "tenant": args.tenant,
    }

    with ExitStack() as stack:
        if args.db is not None:
            checkpointer = stack.enter_context(open_checkpointer(args.db))
            grafo = build_default_graph(args.tenant, checkpointer=checkpointer)
            # Con persistencia: solo la primera invocación (sin estado
            # guardado) lleva intent/status. Las subsiguientes los omiten
            # para no pisar el estado guardado (§5.5).
            is_first = not grafo.get_state(config).values
        else:
            grafo = build_default_graph(args.tenant)
            # Sin --db no hay persistencia: cada invocación es independiente,
            # siempre es "primera". Los tests existentes mockean
            # build_default_graph con un grafo sin checkpointer, así que
            # aquí pasamos intent/status para que el grafo funcione.
            is_first = True

        if is_first:
            entrada["intent"] = None
            entrada["status"] = "nuevo"

        salida = grafo.invoke(entrada, config)
        print(salida["messages"][-1].content)
        if salida.get("__interrupt__"):
            # En producción aprueba una persona del equipo; aquí se simula
            # para probar el flujo.
            ok = (
                input("Aprobación del equipo — ¿confirmar la cita? [s/N] ")
                .strip()
                .lower()
                == "s"
            )
            salida = grafo.invoke(Command(resume={"approved": ok}), config)
            print(salida["messages"][-1].content)
    return 0


if __name__ == "__main__":
    sys.exit(main())
