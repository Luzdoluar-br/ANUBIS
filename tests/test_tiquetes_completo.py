"""Tíquete completo na Solaris: assumir, fechar com confirmação, transcrição guardada e lembrete de espera. Sem Discord."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

from nucleo.banco import agora
from nucleo.suporte import ConfirmarFechamento, Suporte
from tests.fabrica import GuildFalso
from tests.test_central_atendimento import _bot, _com, _inter, _membro, _textos


def _canal(nome="tiquete-ana", topico="Tíquete de 7 · vulpus", mensagens=()):
    c = MagicMock(spec=discord.TextChannel)
    c.id, c.name, c.topic = 500, nome, topico
    c.send, c.edit, c.set_permissions = AsyncMock(), AsyncMock(), AsyncMock()

    async def historico(limit=1000, oldest_first=True):
        for m in mensagens:
            yield m
    c.history = historico
    return c


def _msg(texto):
    return SimpleNamespace(content=texto, embeds=[], attachments=[], author=SimpleNamespace(id=7, __str__=lambda s: "ana"), created_at=__import__("datetime").datetime(2026, 12, 4, 10, 0))


async def _tiquete(b, **kw):
    return await b.executar("INSERT INTO tiquetes (canal_id, usuario_id, assunto, criado_em, comunidade) VALUES (?, ?, ?, ?, ?)",
                            ("500", "7", "Ajuda", kw.get("criado", agora()), kw.get("comunidade", "vulpus")))


def test_so_a_equipe_assume_e_so_uma_pessoa_assume():
    async def corpo(b):
        g = GuildFalso()
        eq = g._role("VULPUS eq"); await b.set_config("cargo_eq_vulpus", eq.id)
        cog = Suporte(_bot(b)); tid = await _tiquete(b)
        canal = _canal()
        quem = _membro(9, "staff", [eq]); outro = _membro(10, "outro", [eq]); intruso = _membro(11, "x")
        i0 = _inter(g, intruso, canal); await cog.assumir_tiquete(i0, tid)
        assert "equipe assume" in _textos(i0)
        i1 = _inter(g, quem, canal); await cog.assumir_tiquete(i1, tid)
        assert (await b.um("SELECT assumido_por FROM tiquetes WHERE id=?", (tid,)))["assumido_por"] == "9" and "assumiu" in _textos(i1)
        i2 = _inter(g, outro, canal); await cog.assumir_tiquete(i2, tid)
        assert "já foi assumido" in _textos(i2) and (await b.um("SELECT assumido_por FROM tiquetes WHERE id=?", (tid,)))["assumido_por"] == "9"

    asyncio.run(_com(corpo))


def test_fechar_pede_confirmacao_e_estranho_nao_fecha():
    async def corpo(b):
        g = GuildFalso(); cog = Suporte(_bot(b)); tid = await _tiquete(b)
        dono = _membro(7, "ana"); estranho = _membro(12, "y")
        i = _inter(g, estranho, _canal()); await cog.pedir_fechamento(i, tid)
        assert "Só quem abriu" in _textos(i)
        i2 = _inter(g, dono, _canal()); await cog.pedir_fechamento(i2, tid)
        kw = i2.response.send_message.await_args.kwargs
        assert isinstance(kw["view"], ConfirmarFechamento) and kw["ephemeral"] is True
        assert (await b.um("SELECT estado FROM tiquetes WHERE id=?", (tid,)))["estado"] == "aberto"  # ainda não fechou

    asyncio.run(_com(corpo))


def test_fechar_guarda_a_transcricao_no_canal_de_logs_e_tranca_o_canal():
    async def corpo(b):
        g = GuildFalso(); tid = await _tiquete(b)
        logs = MagicMock(); logs.send = AsyncMock()
        bot = _bot(b); bot.get_channel = lambda i: logs if i == 10 else None
        await b.set_config("canal_logs", 10)
        cog = Suporte(bot); canal = _canal(mensagens=[_msg("oi, preciso de ajuda")])
        g.get_member = lambda i: None
        i = _inter(g, _membro(7, "ana"), canal); await cog.fechar_tiquete(i, tid)
        assert logs.send.await_count == 1
        kw = logs.send.await_args.kwargs
        assert kw["embed"].title.endswith(f"#{tid}") and kw["file"].filename == f"tiquete-{tid}.txt"
        assert kw["file"].fp.read().decode("utf-8").count("oi, preciso de ajuda") == 1
        assert (await b.um("SELECT estado FROM tiquetes WHERE id=?", (tid,)))["estado"] == "fechado"

    asyncio.run(_com(corpo))


def test_se_a_transcricao_falha_o_tiquete_continua_aberto():
    async def corpo(b):
        g = GuildFalso(); tid = await _tiquete(b)
        logs = MagicMock(); logs.send = AsyncMock(side_effect=discord.HTTPException(SimpleNamespace(status=500, reason="x"), "erro"))
        bot = _bot(b); bot.get_channel = lambda i: logs if i == 10 else None
        await b.set_config("canal_logs", 10)
        cog = Suporte(bot)
        i = _inter(g, _membro(7, "ana"), _canal(mensagens=[_msg("oi")])); await cog.fechar_tiquete(i, tid)
        assert "mantive o tíquete aberto" in _textos(i)
        assert (await b.um("SELECT estado FROM tiquetes WHERE id=?", (tid,)))["estado"] == "aberto"

    asyncio.run(_com(corpo))


def test_lembrete_de_espera_so_para_tiquete_sem_dono_e_so_uma_vez():
    async def corpo(b):
        g = GuildFalso(); eq = g._role("VULPUS eq"); await b.set_config("cargo_eq_vulpus", eq.id)
        velho = await _tiquete(b, criado=agora() - 4000)
        await b.executar("INSERT INTO tiquetes (canal_id, usuario_id, assunto, criado_em, assumido_por) VALUES ('501', '8', 'x', ?, '9')", (agora() - 4000,))
        novo_id = await b.executar("INSERT INTO tiquetes (canal_id, usuario_id, assunto, criado_em) VALUES ('502', '6', 'y', ?)", (agora(),))
        canal = _canal(); canal.guild = g
        bot = _bot(b); bot.get_channel = lambda i: canal if i == 500 else None
        cog = Suporte(bot)
        await cog.checar_sla.coro(cog)
        assert canal.send.await_count == 1 and "espera há mais de 60 min" in canal.send.await_args.args[0]
        await cog.checar_sla.coro(cog)
        assert canal.send.await_count == 1, "não repete"
        assert (await b.um("SELECT lembrado FROM tiquetes WHERE id=?", (velho,)))["lembrado"] == 1 and (await b.um("SELECT lembrado FROM tiquetes WHERE id=?", (novo_id,)))["lembrado"] == 0

    asyncio.run(_com(corpo))
