"""Testes do plano de ajuste de cargos (sem Discord)."""
from __future__ import annotations

import sys
from pathlib import Path

import discord

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import ajustar_cargos as ac  # noqa: E402

P = discord.Permissions


def test_definir_substitui_tudo():
    novo = P(ac.calcular(P(administrator=True, kick_members=True).value, {"id": 1, "definir": ["view_channel", "send_messages"]}, P))
    assert novo.view_channel and novo.send_messages and not novo.administrator and not novo.kick_members


def test_adicionar_e_remover_preserva_o_resto():
    antes = P(manage_roles=True, mention_everyone=True).value
    novo = P(ac.calcular(antes, {"id": 1, "adicionar": ["manage_messages"], "remover": ["mention_everyone"]}, P))
    assert novo.manage_roles and novo.manage_messages and not novo.mention_everyone


def test_plano_nao_pode_conceder_administrador():
    assert ac.validar_plano({"cargos": [{"id": 1, "adicionar": ["administrator"]}]})
    assert ac.validar_plano({"cargos": [{"id": 1, "definir": ["administrator"]}]})
    assert ac.validar_plano({"cargos": [{"id": 1, "remover": ["administrator"]}]}) == []   # tirar é permitido


def test_plano_invalido():
    assert ac.validar_plano({"cargos": [{"id": 1}]})                                       # não muda nada
    assert ac.validar_plano({"cargos": [{"id": 1, "definir": ["view_channel"], "adicionar": ["manage_messages"]}]})
    nomes = {n for n, _ in P()}
    assert ac.validar_plano({"cargos": [{"id": 1, "adicionar": ["nao_existe"]}]}, nomes)
    assert ac.validar_plano({"cargos": [{"id": 1, "adicionar": ["manage_messages"]}]}, nomes) == []


def test_sem_token_nao_faz_nada(monkeypatch, tmp_path):
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    p = tmp_path / "p.json"
    p.write_text('{"cargos": []}', encoding="utf-8")
    assert ac.main(["--guild", "1", "--plano", str(p)]) == 2
