"""Chat interno do tíquete: tópico privado que só a equipe vê. Sem Discord de verdade."""
import asyncio
import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

from nucleo.suporte import Suporte
from tests.test_central_atendimento import GuildDeTiquete, _bot, _com, _inter, _membro, _textos
from tests.test_tiquetes_completo import _canal, _msg


def _topico(tid=77, mensagens=()):
    t = MagicMock(spec=discord.Thread)
    t.id, t.mention = tid, f"<#{tid}>"
    t.send, t.edit, t.add_user = AsyncMock(), AsyncMock(), AsyncMock()

    async def historico(limit=1000, oldest_first=True):
        for m in mensagens:
            yield m
    t.history = historico
    return t


class GuildComTopico(GuildDeTiquete):
    def __init__(self, topico):
        super().__init__()
        self.topico = topico

    async def create_text_channel(self, nome, **kw):
        c = await super().create_text_channel(nome, **kw)
        c.create_thread = AsyncMock(return_value=self.topico)
        return c


def test_abrir_tiquete_cria_topico_privado_e_a_pessoa_nao_ganha_poder_de_topicos():
    async def corpo(b):
        topico = _topico()
        g = GuildComTopico(topico)
        eq, dono = g._role("VULPUS eq"), g._role("Anúbis")
        g.roles += [eq, dono]
        await b.set_config("cargo_eq_vulpus", eq.id); await b.set_config("cargo_dono", dono.id)
        cog = Suporte(_bot(b)); membro = _membro()
        inter = _inter(g, membro)
        await cog.criar_tiquete(inter, "Quero ser parceiro", "meu servidor", "vulpus")
        canal = g.criados[0]
        kw = canal.create_thread.await_args.kwargs
        assert kw["type"] == discord.ChannelType.private_thread and kw["invitable"] is False and kw["name"].startswith("interno-")
        assert "não vê" in topico.send.await_args.kwargs["embed"].description
        # a equipe enxerga tópicos privados (gerenciar tópicos); quem abriu não cria nem escreve em tópicos
        assert canal.overwrites[eq].manage_threads is True and canal.overwrites[dono].manage_threads is True
        o = canal.overwrites[membro]
        assert o.create_private_threads is False and o.create_public_threads is False and o.send_messages_in_threads is False and o.manage_threads is None
        linha = await b.um("SELECT * FROM tiquetes WHERE canal_id = ?", (str(canal.id),))
        assert linha["interno_id"] == "77"
        assert "Tíquete criado" in _textos(inter)

    asyncio.run(_com(corpo))


def test_chat_interno_desligado_ou_com_falha_nao_derruba_o_tiquete():
    async def corpo(b):
        g = GuildComTopico(_topico())
        cog = Suporte(_bot(b))
        await b.set_config("tiquete_interno", "0")
        await cog.criar_tiquete(_inter(g, _membro()), "Dúvida", "", "vulpus")
        assert g.criados[0].create_thread.await_count == 0
        assert (await b.um("SELECT interno_id FROM tiquetes"))["interno_id"] == ""
        await b.set_config("tiquete_interno", "1")
        g2 = GuildComTopico(_topico())
        orig = g2.create_text_channel

        async def com_falha(nome, **kw):
            c = await orig(nome, **kw)
            c.create_thread = AsyncMock(side_effect=discord.Forbidden(SimpleNamespace(status=403, reason="x"), "sem permissão"))
            return c
        g2.create_text_channel = com_falha
        inter = _inter(g2, _membro(uid=8, nome="bia"))
        await cog.criar_tiquete(inter, "Outra", "", "vulpus")
        assert "Tíquete criado" in _textos(inter)  # o tíquete existe mesmo sem o chat

    asyncio.run(_com(corpo))


def test_assumir_poe_a_pessoa_no_chat_interno_e_fechar_arquiva_e_guarda_na_transcricao():
    async def corpo(b):
        g = GuildDeTiquete()
        g.get_member = lambda uid: None
        eq = g._role("VULPUS eq"); await b.set_config("cargo_eq_vulpus", eq.id)
        logs = MagicMock(spec=discord.TextChannel); logs.send = AsyncMock()
        await b.set_config("canal_logs", 4242)
        bot = _bot(b); bot.get_channel = lambda cid: logs if cid == 4242 else (topico if cid == 77 else None)
        topico = _topico(mensagens=[SimpleNamespace(content="vamos recusar, o servidor tem 3 membros", embeds=[], attachments=[], author=SimpleNamespace(id=9, __str__=lambda s: "staff"),
                                                    created_at=datetime.datetime(2026, 12, 8, 14, 0))])
        cog = Suporte(bot)
        tid = await b.executar("INSERT INTO tiquetes (canal_id, usuario_id, assunto, criado_em, comunidade, interno_id) VALUES (?, ?, ?, ?, ?, ?)", ("500", "7", "Parceria", 1, "vulpus", "77"))
        canal = _canal(mensagens=[_msg("oi")])
        staff = _membro(9, "staff", [eq])
        i = _inter(g, staff, canal)
        await cog.assumir_tiquete(i, tid)
        topico.add_user.assert_awaited_once_with(staff)
        assert "<#77>" in _textos(i)
        # fechar: transcrição leva a conversa interna e o chat é arquivado e trancado
        i2 = _inter(g, staff, canal)
        await cog.fechar_tiquete(i2, tid)
        arquivo = logs.send.await_args.kwargs["file"]
        texto = arquivo.fp.read().decode("utf-8")
        assert "CONVERSA INTERNA DA EQUIPE" in texto and "vamos recusar" in texto
        topico.edit.assert_awaited_once()
        assert topico.edit.await_args.kwargs["archived"] is True and topico.edit.await_args.kwargs["locked"] is True

    asyncio.run(_com(corpo))
