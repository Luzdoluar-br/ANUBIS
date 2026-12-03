"""Testes do plano de tópicos (sem Discord)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import definir_topicos as dt  # noqa: E402


def test_plano_valido():
    assert dt.validar_plano({"topicos": {"123": "Avisos oficiais."}}) == []


def test_plano_invalido():
    assert dt.validar_plano({"topicos": {"abc": "x"}})
    assert dt.validar_plano({"topicos": {"1": "  "}})
    assert dt.validar_plano({"topicos": {"1": "x" * 1025}})


def test_sem_token_nao_faz_nada(monkeypatch, tmp_path):
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    p = tmp_path / "p.json"
    p.write_text('{"topicos": {}}', encoding="utf-8")
    assert dt.main(["--guild", "1", "--plano", str(p)]) == 2
