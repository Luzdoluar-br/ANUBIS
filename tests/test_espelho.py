"""Espelho do atendimento: leitura da configuração, reconhecimento de tíquetes e cópia sem derrubar nada."""
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
from cogs import espelho as esp  # noqa: E402


def test_config_ignora_lixo():
    assert esp.ler_config("111=fila-vulpus; 222 = Fila-Sonhe ;abc=x;333=") == {111: "fila-vulpus", 222: "fila-sonhe"}
    assert esp.ler_config("") == {} and esp.ler_config(None) == {}


def test_topicos_das_duas_origens():
    assert esp.dados_do_topico("Ticket de Fulana (123456789012345678) • Denúncia") == {"autor_id": 123456789012345678, "categoria": "Denúncia"}
    assert esp.dados_do_topico("sonhe-ticket:123456789012345678:problema") == {"autor_id": 123456789012345678, "categoria": "problema"}
    assert esp.dados_do_topico("Canal comum") is None and esp.dados_do_topico(None) is None


def test_anexo_de_transcricao():
    assert esp.anexo_de_transcricao(["foto.png", "ticket-12.txt"]) == "ticket-12.txt"
    assert esp.anexo_de_transcricao(["ticket-ana.TXT"]) == "ticket-ana.TXT"
    assert esp.anexo_de_transcricao(["log.txt"]) is None


def _cog(config, fila):
    bot = MagicMock(); anubis = SimpleNamespace(id=1, channels=[fila] if fila else [])
    bot.guilds = [anubis, SimpleNamespace(id=10, channels=[])]; bot.user = SimpleNamespace(id=99)
    c = esp.Espelho.__new__(esp.Espelho); c.bot = bot; c.config = config
    return c


def _fila(nome="📋・fila-vulpus"):
    f = MagicMock(spec=discord.TextChannel); f.name = nome; f.send = AsyncMock(); return f


def test_abertura_copia_para_a_fila_certa():
    fila = _fila(); cog = _cog({10: "fila-vulpus"}, fila)
    canal = MagicMock(spec=discord.TextChannel); canal.guild = SimpleNamespace(id=10, name="VULPUS"); canal.name = "denuncia-ana"
    canal.topic = "Ticket de Ana (123456789012345678) • Denúncia"; canal.jump_url = "https://discord.com/channels/1/2"
    asyncio.run(cog.on_guild_channel_create(canal))
    fila.send.assert_awaited_once()
    assert "Atendimento aberto" in fila.send.await_args.kwargs["embed"].title


def test_servidor_fora_da_lista_e_canal_comum_nao_copiam():
    fila = _fila(); cog = _cog({10: "fila-vulpus"}, fila)
    outro = MagicMock(spec=discord.TextChannel); outro.guild = SimpleNamespace(id=77, name="X"); outro.topic = "Ticket de A (123456789012345678) • x"
    comum = MagicMock(spec=discord.TextChannel); comum.guild = SimpleNamespace(id=10, name="V"); comum.topic = "conversa"
    asyncio.run(cog.on_guild_channel_create(outro)); asyncio.run(cog.on_guild_channel_create(comum))
    fila.send.assert_not_awaited()


def test_transcricao_de_bot_e_copiada_e_mensagem_de_humano_nao():
    fila = _fila(); cog = _cog({10: "fila-vulpus"}, fila)
    anexo = SimpleNamespace(filename="ticket-5.txt", size=20, read=AsyncMock(return_value=b"oi"))
    bot_msg = SimpleNamespace(guild=SimpleNamespace(id=10, name="VULPUS"), author=SimpleNamespace(bot=True, id=5), attachments=[anexo], embeds=[], content="Registro fechado")
    humano = SimpleNamespace(guild=bot_msg.guild, author=SimpleNamespace(bot=False, id=6), attachments=[anexo], embeds=[], content="")
    asyncio.run(cog.on_message(humano)); fila.send.assert_not_awaited()
    asyncio.run(cog.on_message(bot_msg)); fila.send.assert_awaited_once()


def test_falha_na_fila_nunca_propaga():
    fila = _fila(); fila.send.side_effect = discord.HTTPException(MagicMock(status=500), "x"); cog = _cog({10: "fila-vulpus"}, fila)
    canal = MagicMock(spec=discord.TextChannel); canal.guild = SimpleNamespace(id=10, name="V"); canal.name = "a"; canal.topic = "sonhe-ticket:123456789012345678:x"; canal.jump_url = "u"
    asyncio.run(cog.on_guild_channel_create(canal))  # não levanta
