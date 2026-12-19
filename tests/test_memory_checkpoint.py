"""Tests T1-T9 del contrato S05_D3 (#54) — memoria persistente."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Annotated, NotRequired, TypedDict

import pytest
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from memory import config_for_phone, open_checkpointer

REPO_ROOT = Path(__file__).resolve().parents[1]


class _State(TypedDict):
    messages: Annotated[list, add_messages]
    handoff_requested: NotRequired[bool]


def _echo_node(state: _State) -> dict:
    return {"messages": [{"role": "assistant", "content": "ok"}]}


def _build_graph(checkpointer):
    b = StateGraph(_State)
    b.add_node("echo", _echo_node)
    b.add_edge(START, "echo")
    b.add_edge("echo", END)
    return b.compile(checkpointer=checkpointer)


def _invoke(graph, phone: str, text: str = "hola"):
    return graph.invoke(
        {"messages": [{"role": "user", "content": text}]},
        config=config_for_phone(phone),
    )


# T1: historial crece con mismas invocaciones (mismo teléfono)
def test_t1_history_grows_same_phone(tmp_path):
    db = str(tmp_path / "cp.db")
    with open_checkpointer(db) as saver:
        g = _build_graph(saver)
        _invoke(g, "51900000001", "m1")
        _invoke(g, "51900000001", "m2")
        result = _invoke(g, "51900000001", "m3")
    assert len(result["messages"]) == 6  # 3 user + 3 assistant


# T2: sobrevive reinicio de proceso (mismo archivo .db)
def test_t2_survives_restart(tmp_path):
    db = str(tmp_path / "cp.db")
    with open_checkpointer(db) as saver:
        g = _build_graph(saver)
        _invoke(g, "51900000002", "antes")
    with open_checkpointer(db) as saver:  # "reinicio"
        g = _build_graph(saver)
        result = _invoke(g, "51900000002", "después")
    assert len(result["messages"]) == 4  # 2 user + 2 assistant


# T3: aislamiento entre teléfonos distintos
def test_t3_isolation_between_phones(tmp_path):
    db = str(tmp_path / "cp.db")
    with open_checkpointer(db) as saver:
        g = _build_graph(saver)
        _invoke(g, "51900000003", "para A")
        result_b = _invoke(g, "51900000004", "para B")
    assert len(result_b["messages"]) == 2  # B no ve historial de A


# T4: ValueError a teléfono vacío, espacios o SQL injection
@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "51900000000'; DROP TABLE checkpoints;--",
        "51900000000 ",
        "51900000000;",
        "a" * 65,
        "phone/with/slash",
        "phone'quote",
        'phone"quote',
    ],
)
def test_t4_invalid_phone_raises(bad):
    with pytest.raises(ValueError):
        config_for_phone(bad)


# T5: .env.example tiene LANGGRAPH_STRICT_MSGPACK=true
def test_t5_env_example_strict_msgpack():
    content = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "LANGGRAPH_STRICT_MSGPACK=true" in content


# T6: *.db en .gitignore
def test_t6_gitignore_has_db():
    content = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "*.db" in content


# T7: la ruta la decide quien llama (tmp_path)
def test_t7_path_decided_by_caller(tmp_path):
    db = tmp_path / "custom" / "location.db"
    db.parent.mkdir(parents=True)
    with open_checkpointer(str(db)) as saver:
        g = _build_graph(saver)
        _invoke(g, "51900000005", "hello")
    assert db.exists()


# T8: estado handoff_requested sobrevive reinicio
def test_t8_handoff_survives_restart(tmp_path):
    db = str(tmp_path / "cp.db")

    def _set_handoff(state: _State) -> dict:
        return {
            "handoff_requested": True,
            "messages": [{"role": "assistant", "content": "handoff"}],
        }

    def _build_handoff(cp):
        b = StateGraph(_State)
        b.add_node("handoff", _set_handoff)
        b.add_edge(START, "handoff")
        b.add_edge("handoff", END)
        return b.compile(checkpointer=cp)

    with open_checkpointer(db) as saver:
        g = _build_handoff(saver)
        g.invoke(
            {
                "messages": [{"role": "user", "content": "quiero humano"}],
                "handoff_requested": False,
            },
            config=config_for_phone("51900000006"),
        )

    with open_checkpointer(db) as saver:
        g = _build_handoff(saver)
        snap = g.get_state(config_for_phone("51900000006"))
        assert snap.values.get("handoff_requested") is True


# T9: CLI con --db recuerda entre corridas (contrato §5.4)
# Mockea build_default_graph → no requiere Ollama/Chroma en CI.
def test_t9_cli_remembers_between_runs(tmp_path, monkeypatch, capsys):
    class _S(TypedDict, total=False):
        messages: Annotated[list, add_messages]
        phone: str
        tenant: str

    def _echo(s):
        return {
            "messages": [{"role": "assistant", "content": f"n={len(s['messages'])}"}]
        }

    def _fake_build(tenant="hola_mujer", *, checkpointer=None):
        b = StateGraph(_S)
        b.add_node("echo", _echo)
        b.add_edge(START, "echo")
        b.add_edge("echo", END)
        return b.compile(checkpointer=checkpointer)

    monkeypatch.setattr("agents.cli.build_default_graph", _fake_build)

    from agents.cli import main

    db = str(tmp_path / "cli.db")

    assert main(["--db", db, "--phone", "51900000007", "primera"]) == 0
    out1 = capsys.readouterr().out
    assert "n=1" in out1  # solo user1 en el estado al entrar al nodo

    assert main(["--db", db, "--phone", "51900000007", "segunda"]) == 0
    out2 = capsys.readouterr().out
    assert "n=3" in out2  # user1 + ai1 + user2 (persistido)

    # Verificación adicional: la tabla checkpoints tiene filas para el thread_id
    conn = sqlite3.connect(db)
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM checkpoints WHERE thread_id = ?",
            ("51900000007",),
        ).fetchone()[0]
    finally:
        conn.close()
    assert count >= 2
