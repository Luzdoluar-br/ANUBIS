"""Plano de sincronização da equipe global (sem Discord)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import sincronizar_equipe as se  # noqa: E402

ADM, STAFF, HELPER = "🧠 Administração", "⚜️ Staff", "🫂 Helper"


def test_cargo_global_pega_o_mais_alto():
    assert se.cargo_global(["Membro", HELPER, STAFF]) == STAFF
    assert se.cargo_global(["Membro", "🤖 Sistemas"]) is None


def test_projeto_segue_a_anubis():
    plano = se.planejar({"anubis": {1: STAFF, 2: HELPER}, "v": {1: HELPER, 2: HELPER}, "s": {1: STAFF}}, "anubis")
    assert plano["acoes"] == [{"servidor": "v", "user_id": 1, "de": HELPER, "para": STAFF}]
    assert plano["fora_da_central"] == []


def test_remocao_quando_sai_da_equipe_na_central():
    plano = se.planejar({"anubis": {1: None}, "v": {1: STAFF}}, "anubis")
    assert plano["acoes"] == [{"servidor": "v", "user_id": 1, "de": STAFF, "para": None}]


def test_quem_nao_esta_na_central_nao_e_alterado_so_reportado():
    plano = se.planejar({"anubis": {9: ADM}, "v": {1: STAFF, 2: None}}, "anubis")
    assert plano["acoes"] == []
    assert plano["fora_da_central"] == [{"servidor": "v", "user_id": 1, "cargo": STAFF}]


def test_dono_do_servidor_nunca_perde_cargo():
    plano = se.planejar({"anubis": {1: None}, "v": {1: "☥ Anúbis"}}, "anubis", donos={"v": 1})
    assert plano["acoes"] == []


def test_ja_sincronizado_nao_gera_acao():
    assert se.planejar({"anubis": {1: ADM}, "v": {1: ADM}}, "anubis") == {"acoes": [], "fora_da_central": []}
