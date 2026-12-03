"""Testes da validação do plano de restrição (sem Discord)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import restringir_canais as rc  # noqa: E402


def test_plano_valido():
    assert rc.validar_plano({"canais": [{"id": 1, "esconder_de_everyone": True, "cargos": {"2": {"ver": True, "enviar": True}}}]}) == []


def test_esconder_sem_liberar_ninguem_e_recusado():
    assert rc.validar_plano({"canais": [{"id": 1, "esconder_de_everyone": True}]})


def test_plano_que_nao_muda_nada_e_recusado():
    assert rc.validar_plano({"canais": [{"id": 1}]})


def test_sem_token_nao_faz_nada(monkeypatch, tmp_path):
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    p = tmp_path / "p.json"
    p.write_text('{"canais": []}', encoding="utf-8")
    assert rc.main(["--guild", "1", "--plano", str(p)]) == 2


def test_plano_com_varios_canais_e_cargos_e_valido():
    plano = {"canais": [
        {"id": 10, "esconder_de_everyone": True, "cargos": {"1": {"ver": True, "enviar": True}, "2": {"ver": True, "enviar": False}}},
        {"id": 11, "cargos": {"3": {"ver": True, "enviar": True}}},      # só dar acesso a um cargo, sem esconder
    ]}
    assert rc.validar_plano(plano) == []
