"""Campanhas na Solaris: assinatura igual à do site, só publica onde está, nunca repete, respeita freio e permissões. Sem rede e sem Discord."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

from tests.fabrica import com_banco

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
from cogs import campanhas as ac  # noqa: E402

# calculado com servidor/seguranca.py:assinar do repositório SITEANUBIS (mesmo protocolo)
VETOR = "2b47439ff01fc75a0e420c6592175fadced0f72ec1972bda4926d75d702483ff"
GID, CID = 111111111111111111, 222222222222222222
MENSAGEM = {"titulo": "🦊 VULPUS · parceria", "descricao": "Uma comunidade para encontrar gente.", "campos": [["Sobre", "Comunidade"], ["Entrar", "https://discord.gg/x"]], "rodape": "pela ANÚBIS", "cor": "#E0902B"}


def campanha(cid=1, gid=GID, canal=CID, projeto="vulpus"):
    return {"id": cid, "guild_id": str(gid), "canal_id": str(canal) if canal else "", "parceiro": "Toca do Lobo", "projeto": projeto, "modalidade": "normal", "mensagem": MENSAGEM}


def canal_falso(nome="parcerias", faltas=()):
    c = MagicMock()
    c.id, c.name, c.send = CID, nome, AsyncMock()
    c.permissions_for = lambda eu: SimpleNamespace(view_channel="Ver Canal" not in faltas, send_messages="Enviar Mensagens" not in faltas, embed_links="Incorporar Links" not in faltas)
    return c


def cog(b, canal=None, guild_existe=True):
    canal = canal or canal_falso()
    guild = SimpleNamespace(id=GID, me=object(), get_channel=lambda i: canal if i == CID else None, text_channels=[canal])
    bot = SimpleNamespace(banco=b, get_guild=lambda i: guild if (guild_existe and i == GID) else None)
    c = ac.Campanhas(bot)
    c.url, c._segredo = "https://site.exemplo", "s"
    return c, canal


def test_assinatura_igual_a_do_site():
    assert ac.assinar("segredo-de-teste", "get", "/api/bot/campanhas/pendentes", 1700000000, "abcdef0123456789abcdef01", b"") == VETOR


def test_desligada_sem_variaveis(monkeypatch):
    monkeypatch.delenv("ANUBIS_SITE_URL", raising=False); monkeypatch.delenv("ANUBIS_SITE_SEGREDO", raising=False)
    assert ac.Campanhas(bot=object()).ligado is False


def test_embed_respeita_limites_e_cor_invalida():
    e = ac.montar_embed({"titulo": "t" * 999, "descricao": "d" * 9999, "campos": [["a", "b"]] * 20, "cor": "zzz"})
    assert len(e.title) == 250 and len(e.description) == 1900 and len(e.fields) == 6 and e.colour.value == ac.COR_PADRAO


def test_envia_uma_vez_sem_mencionar_e_nao_repete():
    async def corpo(b):
        c, canal = cog(b)
        ok, d = await c.processar(campanha())
        assert ok and "enviada" in d and canal.send.await_count == 1
        kw = canal.send.await_args.kwargs
        assert isinstance(kw["embed"], discord.Embed) and kw["allowed_mentions"].everyone is False and kw["allowed_mentions"].users is False
        ok2, d2 = await c.processar(campanha())  # confirmação perdida: não reenvia
        assert ok2 and "já enviada" in d2 and canal.send.await_count == 1

    com_banco(corpo)


def test_sem_a_solaris_no_servidor_o_motivo_volta_ao_painel():
    async def corpo(b):
        c, _ = cog(b, guild_existe=False)
        ok, d = await c.processar(campanha())
        assert not ok and "convidá-la" in d

    com_banco(corpo)


def test_sem_canal_do_site_procura_pelo_nome_e_sem_permissao_falha():
    async def corpo(b):
        c, canal = cog(b)
        ok, _ = await c.processar(campanha(1, canal=0))  # site sem canal: acha «parcerias» pelo nome
        assert ok and canal.send.await_count == 1

    com_banco(corpo)


def test_canal_sem_permissao_vira_falha_com_motivo():
    async def corpo(b):
        c, canal = cog(b, canal_falso(faltas=("Incorporar Links",)))
        ok, d = await c.processar(campanha())
        assert not ok and "Incorporar Links" in d and canal.send.await_count == 0

    com_banco(corpo)


def test_freio_de_20h_e_queda_no_meio_nao_reenvia():
    async def corpo(b):
        c, canal = cog(b)
        assert (await c.processar(campanha(1)))[0]
        ok, d = await c.processar(campanha(2))
        assert not ok and "freio" in d and canal.send.await_count == 1
        await b.set_config("camp_3", "enviando")  # processo caiu depois de gravar e antes de terminar
        ok3, d3 = await c.processar(campanha(3))
        assert not ok3 and "interrompido" in d3 and canal.send.await_count == 1

    com_banco(corpo)


def test_rodada_pede_executa_e_informa_o_resultado():
    async def corpo(b):
        c, _ = cog(b)
        chamadas = []

        async def falso(metodo, caminho, dados=None):
            chamadas.append((metodo, caminho, dados))
            return {"campanhas": [campanha(7), campanha(8, gid=999999999999999999)]} if metodo == "GET" else {"atualizada": True}

        c._chamar = falso
        assert await c.rodada() == 1
        res = {cam: d for m, cam, d in chamadas[1:] if m == "POST"}
        assert res["/api/bot/campanhas/7/resultado"]["ok"] is True and res["/api/bot/campanhas/8/resultado"]["ok"] is False

    com_banco(corpo)
