"""Espelho do atendimento: a Solaris COPIA para as filas da Anúbis o que os tíquetes dos projetos produzem. Nada é desligado nem movido.

- Abertura: canal novo cujo tópico é de tíquete (Kiza: «Ticket de ... (id) • categoria»; Madotsuki: «sonhe-ticket:id:categoria»).
- Encerramento: mensagem de BOT no servidor do projeto com anexo `ticket-*.txt` (a transcrição que a Kiza e a Madotsuki já postam nos logs).
- Só funciona onde a Solaris está (Administrator ou ver os canais) e só nos servidores listados em ESPELHO_ATENDIMENTO.

ESPELHO_ATENDIMENTO = "<id_do_servidor>=<trecho do nome da fila>;<id>=<fila>"   (ex.: 111=fila-vulpus;222=fila-sonhe). Vazio = desligado.
IDs ficam só na variável de ambiente (o repositório é público). O que é copiado já é privado do projeto; a fila da Anúbis é só da equipe.
"""
from __future__ import annotations

import io
import logging
import os
import re

import discord
from discord.ext import commands

log = logging.getLogger("anubis.espelho")

RE_KIZA = re.compile(r"^Ticket de (?P<quem>.+) \((?P<id>\d{15,22})\) • (?P<rotulo>.+)$")
PREFIXO_SONHE = "sonhe-ticket:"
LIMITE_ANEXO = 8 * 1024 * 1024


def ler_config(texto: str | None) -> dict[int, str]:
    """'111=fila-vulpus;222=fila-sonhe' -> {111: 'fila-vulpus', 222: 'fila-sonhe'}. Entradas inválidas são ignoradas."""
    saida: dict[int, str] = {}
    for parte in (texto or "").replace(",", ";").split(";"):
        gid, _, fila = parte.partition("=")
        if gid.strip().isdigit() and fila.strip():
            saida[int(gid.strip())] = fila.strip().lower()
    return saida


def dados_do_topico(topico: str | None) -> dict | None:
    """Reconhece o tópico de um tíquete de projeto. None se não for tíquete."""
    topico = (topico or "").strip()
    if topico.startswith(PREFIXO_SONHE):
        _, autor, *resto = topico.split(":")
        return {"autor_id": int(autor) if autor.isdigit() else None, "categoria": (resto[0] if resto else "registro")}
    m = RE_KIZA.match(topico)
    if m:
        return {"autor_id": int(m["id"]), "categoria": m["rotulo"]}
    return None


def anexo_de_transcricao(nomes_de_anexos: list[str]) -> str | None:
    return next((n for n in nomes_de_anexos if n.lower().startswith("ticket-") and n.lower().endswith(".txt")), None)


def achar_fila(canais, trecho: str):
    return next((c for c in canais if isinstance(c, discord.TextChannel) and trecho in c.name.lower()), None)


class Espelho(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.config = ler_config(os.environ.get("ESPELHO_ATENDIMENTO"))
        if self.config:
            log.info("Espelho do atendimento ligado para %d servidor(es)", len(self.config))

    def _fila(self, origem_id: int):
        trecho = self.config.get(origem_id)
        if not trecho:
            return None
        for g in self.bot.guilds:
            if g.id not in self.config:
                fila = achar_fila(g.channels, trecho)
                if fila is not None:
                    return fila
        return None

    @commands.Cog.listener()
    async def on_guild_channel_create(self, canal: discord.abc.GuildChannel) -> None:
        try:
            if canal.guild.id not in self.config or not isinstance(canal, discord.TextChannel):
                return
            d = dados_do_topico(canal.topic)
            fila = self._fila(canal.guild.id) if d else None
            if not d or fila is None:
                return
            e = discord.Embed(title="🆕 Atendimento aberto", color=0xF5B942, description=f"{canal.guild.name}: **#{canal.name}**")
            e.add_field(name="Categoria", value=str(d["categoria"]))
            if d["autor_id"]:
                e.add_field(name="Aberto por", value=f"<@{d['autor_id']}>")
            e.add_field(name="Canal no projeto", value=canal.jump_url, inline=False)
            e.set_footer(text="Cópia automática. O atendimento continua no servidor de origem.")
            await fila.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
        except Exception:  # espelhar nunca pode atrapalhar o tíquete do projeto
            log.warning("Espelho: falha ao copiar abertura", exc_info=True)

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message) -> None:
        try:
            if msg.guild is None or msg.guild.id not in self.config or not msg.author.bot or msg.author.id == getattr(self.bot.user, "id", 0):
                return
            nome = anexo_de_transcricao([a.filename for a in msg.attachments])
            fila = self._fila(msg.guild.id) if nome else None
            if not nome or fila is None:
                return
            anexo = next(a for a in msg.attachments if a.filename == nome)
            e = discord.Embed(title="📁 Atendimento encerrado", color=0x8A8F98, description=f"{msg.guild.name}: transcrição **{nome}**")
            if msg.embeds:
                for campo in msg.embeds[0].fields[:6]:
                    e.add_field(name=campo.name, value=campo.value, inline=True)
            elif msg.content:
                e.add_field(name="Registro", value=msg.content[:900], inline=False)
            e.set_footer(text="Cópia automática da transcrição. O original fica nos logs do projeto.")
            arquivo = None
            if anexo.size <= LIMITE_ANEXO:
                arquivo = discord.File(io.BytesIO(await anexo.read()), filename=nome)
            else:
                e.add_field(name="Transcrição", value="grande demais para copiar: veja o original nos logs do projeto", inline=False)
            await fila.send(embed=e, file=arquivo, allowed_mentions=discord.AllowedMentions.none()) if arquivo else await fila.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
        except Exception:
            log.warning("Espelho: falha ao copiar encerramento", exc_info=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Espelho(bot))
