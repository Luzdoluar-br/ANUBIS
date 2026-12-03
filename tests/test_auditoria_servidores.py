"""Testes da auditoria somente leitura: lógica pura, sem Discord e sem rede."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import auditar_servidores as aud  # noqa: E402

G = 100


def ow(i, allow=0, deny=0, tipo=0):
    return {"id": str(i), "type": tipo, "allow": str(allow), "deny": str(deny)}


def retrato(**extra):
    base = {"guild": G, "nome": "Teste", "canais": [
        {"id": 1, "nome": "EQUIPE", "categoria": True, "pai": None, "posicao": 0, "overwrites": [ow(G, deny=aud.VER)]},
        {"id": 2, "nome": "logs", "categoria": False, "pai": 1, "posicao": 1, "overwrites": [ow(G, deny=aud.ENVIAR)]},        # categoria esconde, canal não
        {"id": 3, "nome": "moderacao", "categoria": False, "pai": 1, "posicao": 2, "overwrites": [ow(G, deny=aud.VER)]},       # correto
        {"id": 4, "nome": "painel", "categoria": False, "pai": 1, "posicao": 3, "overwrites": [ow(G, allow=aud.VER)]},          # público de propósito
        {"id": 5, "nome": "geral", "categoria": False, "pai": None, "posicao": 4, "overwrites": []},
        {"id": 6, "nome": "VAZIA", "categoria": True, "pai": None, "posicao": 5, "overwrites": []},
    ]}
    base.update(extra)
    return base


def tipos(achados):
    return {(a["gravidade"], a["tipo"], a["onde"].split(" (")[0]) for a in achados}


def test_canal_interno_legivel_dentro_de_categoria_privada_e_p0():
    t = tipos(aud.analisar(retrato()))
    assert ("P0", "canal-fora-da-categoria-privada", "logs") in t
    assert not any(x[2] == "moderacao" for x in t)           # esse está certo


def test_painel_publico_explicito_nao_e_achado():
    assert not any(x[2] == "painel" for x in tipos(aud.analisar(retrato())))


def test_changelog_nao_e_confundido_com_log():
    r = retrato()
    r["canais"].append({"id": 7, "nome": "changelog-dc", "categoria": False, "pai": 6, "posicao": 0, "overwrites": []})
    assert not any(x[2] == "changelog-dc" for x in tipos(aud.analisar(r)))


def test_categoria_vazia_e_nomes_repetidos():
    r = retrato()
    r["canais"].append({"id": 8, "nome": "chat", "categoria": False, "pai": None, "posicao": 9, "overwrites": []})
    r["canais"].append({"id": 9, "nome": "chat", "categoria": False, "pai": None, "posicao": 10, "overwrites": []})
    t = tipos(aud.analisar(r))
    assert any(x[1] == "categoria-vazia" and x[2] == "VAZIA" for x in t)
    assert any(x[1] == "nome-repetido" for x in t)


def test_permissoes_perigosas_de_cargos():
    cargos = [
        {"id": G, "nome": "@everyone", "posicao": 0, "gerenciado": False, "perms": aud.MENCIONAR_TODOS},
        {"id": 11, "nome": "Kitsune", "posicao": 3, "gerenciado": False, "perms": aud.BANIR},
        {"id": 12, "nome": "Bot X", "posicao": 4, "gerenciado": True, "perms": aud.ADMIN},
        {"id": 13, "nome": "Direção", "posicao": 9, "gerenciado": False, "perms": aud.ADMIN},
        {"id": 14, "nome": "Helper", "posicao": 2, "gerenciado": False, "perms": 0},
    ]
    t = tipos(aud.analisar(retrato(cargos=cargos)))
    assert ("P1", "everyone-perigoso", "@everyone") in t      # só menção: padrão do Discord, P1
    t2 = tipos(aud.analisar(retrato(cargos=[{"id": G, "nome": "@everyone", "posicao": 0, "gerenciado": False, "perms": aud.BANIR}])))
    assert ("P0", "everyone-perigoso", "@everyone") in t2
    assert ("P1", "cargo-estetico-com-poder", "Kitsune") in t
    assert ("P1", "bot-administrador", "Bot X") in t
    assert ("P2", "administrador", "Direção") in t
    assert not any(x[2] == "Helper" for x in t)


def test_retrato_so_de_backup_nao_quebra_e_gera_markdown():
    r = retrato()
    md = aud.para_markdown(r, aud.analisar(r))
    assert "## Achados" in md and "logs" in md


def test_sem_token_nao_faz_nada(monkeypatch, capsys):
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    assert aud.main(["--guild", "1"]) == 2
    assert "DISCORD_TOKEN" in capsys.readouterr().err
