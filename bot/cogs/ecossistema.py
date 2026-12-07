"""Solaris: farol do ecossistema. Mostra se cada projeto está vivo (heartbeat assinado) e avisa a equipe quando o estado muda ou chega um evento grave.
Nada de conteúdo de comunidade passa por aqui: só estado, versão e eventos de operação."""
from __future__ import annotations

import json
import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from nucleo.ponte import estado_de
from nucleo.util import NIVEL_MODERADOR, exigir_nivel, enviar_log, responder

log = logging.getLogger("anubis.ecossistema")

ROTULOS = {"anubis": "ANÚBIS · Solaris", "vulpus": "VULPUS · Kiza", "istar": "ISTAR · Lua", "sonhe": "SONHE · Madotsuki", "pctc": "PCTC · Sin"}
ICONES = {"online": "🟢", "atrasado": "🟡", "offline": "🔴", "sem_sinal": "⚪"}
TEXTO_ESTADO = {"online": "no ar", "atrasado": "atrasado", "offline": "fora do ar", "sem_sinal": "sem sinal ainda"}
EVENTOS_GRAVES = {"erro_grave", "alerta_raid", "sincronizacao_falhou"}
PAINEL_MURAL = "Mural da rede"  # título do painel fixo do mural: ele sempre volta para o fim do canal depois de uma novidade


def calcular_estados(esperados: list[str], vistos: dict[str, dict], agora: float) -> dict[str, dict]:
    """Estado de cada projeto esperado (e de qualquer outro que tenha dado sinal)."""
    saida: dict[str, dict] = {}
    for p in sorted(set(esperados) | set(vistos)):
        r = vistos.get(p) or {}
        saida[p] = {"estado": estado_de(int(r.get("ultimo_visto") or 0), agora), "versao": str(r.get("versao") or ""), "ultimo_visto": int(r.get("ultimo_visto") or 0)}
    return saida


def mudancas(antes: dict[str, str], depois: dict[str, dict]) -> list[tuple[str, str, str]]:
    """(projeto, estado_antigo, estado_novo) só para quem já era conhecido e mudou. Primeira leitura não gera alerta."""
    return [(p, antes[p], d["estado"]) for p, d in depois.items() if p in antes and antes[p] != d["estado"]]


def _ha(segundos: int) -> str:
    if segundos < 10:
        return "agora mesmo"
    if segundos < 90:
        return f"há {segundos} s"
    if segundos < 5400:
        return f"há {round(segundos / 60)} min"
    return f"há {round(segundos / 3600)} h"


def montar_embed(estados: dict[str, dict], agora: float, cor: int) -> discord.Embed:
    ordem = {"online": 0, "atrasado": 1, "offline": 2, "sem_sinal": 3}
    linhas = []
    for p, d in sorted(estados.items(), key=lambda kv: (ordem[kv[1]["estado"]], kv[0])):
        quando = f" · {_ha(max(0, int(agora - d['ultimo_visto'])))}" if d["ultimo_visto"] else ""
        versao = f" · v{d['versao']}" if d["versao"] else ""
        texto = "aguardando o primeiro sinal" if d["estado"] == "sem_sinal" else TEXTO_ESTADO[d["estado"]]
        linhas.append(f"{ICONES[d['estado']]} **{ROTULOS.get(p, p)}** — {texto}{versao}{quando}")
    no_ar = sum(1 for d in estados.values() if d["estado"] == "online")
    com_sinal = [d["estado"] for d in estados.values() if d["estado"] != "sem_sinal"]
    if any(x == "offline" for x in com_sinal):
        cor = 0xE74C3C       # alguém caiu
    elif any(x == "atrasado" for x in com_sinal):
        cor = 0xF1C40F       # alguém atrasou
    elif com_sinal:
        cor = 0x2ECC71       # tudo que já deu sinal está de pé
    resumo = f"**{no_ar} de {len(estados)} no ar**" if estados else ""
    e = discord.Embed(title="🔆 Status dos projetos", description=(resumo + "\n\n" if resumo else "") + ("\n".join(linhas) or "Nenhum projeto registrado ainda."), colour=cor)
    e.set_footer(text="Atualizado automaticamente a cada minuto. Só estado de operação, nada de dentro das comunidades.")
    return e


class Ecossistema(commands.Cog):
    _mural_conferido = False  # vira True depois da primeira conferência do painel do mural em cada início
    def __init__(self, bot) -> None:
        self.bot = bot
        self._ultimo_edit = 0.0

    async def cog_load(self) -> None:
        self.vigia.start()

    async def cog_unload(self) -> None:
        self.vigia.cancel()

    async def _estados(self) -> dict[str, dict]:
        linhas = await self.bot.banco.todos("SELECT projeto, versao, ultimo_visto FROM ponte_projetos")
        vistos = {r["projeto"]: dict(r) for r in linhas}
        esperados = [p for p in self.bot.cfg.segredos_projetos if p != "anubis"]
        return calcular_estados(esperados, vistos, time.time())

    ecossistema = app_commands.Group(name="ecossistema", description="Estado dos projetos da rede Anúbis", guild_only=True)

    @ecossistema.command(name="status", description="Mostra se cada projeto da rede está no ar")
    async def status(self, inter: discord.Interaction) -> None:
        estados = await self._estados()
        embed = montar_embed(estados, time.time(), self.bot.personalidade.atual.cor)
        await inter.response.send_message(embed=embed, ephemeral=True)

    @ecossistema.command(name="eventos", description="Últimos eventos de operação enviados pelos projetos")
    @exigir_nivel(NIVEL_MODERADOR)
    async def eventos(self, inter: discord.Interaction) -> None:
        linhas = await self.bot.banco.todos("SELECT ts, projeto, tipo, codigo, detalhe FROM ponte_eventos ORDER BY id DESC LIMIT 10")
        if not linhas:
            return await responder(inter, "Nenhum evento registrado ainda.")
        texto = "\n".join(f"<t:{r['ts']}:R> **{ROTULOS.get(r['projeto'], r['projeto'])}** · {r['tipo']}" + (f" · {r['codigo']}" if r["codigo"] else "") + (f" · {r['detalhe']}" if r["detalhe"] else "") for r in linhas)
        await responder(inter, texto[:1900])

    # ------------------------------------------------------------------ vigia
    @tasks.loop(seconds=60)
    async def vigia(self) -> None:
        try:
            await self._ciclo()
        except Exception:
            log.exception("falha no ciclo do ecossistema")

    @vigia.before_loop
    async def _antes(self) -> None:
        await self.bot.wait_until_ready()

    async def _ciclo(self) -> None:
        banco = self.bot.banco
        estados = await self._estados()
        antes = json.loads(await banco.get_config("ecossistema_estados", "{}") or "{}")
        for projeto, velho, novo in mudancas(antes, estados):
            piora = novo in ("offline", "atrasado")
            await enviar_log(self.bot, f"{ICONES[novo]} {ROTULOS.get(projeto, projeto)}: {TEXTO_ESTADO[velho]} → {TEXTO_ESTADO[novo]}", "Mudança de estado detectada pelo farol.", 0xE74C3C if piora else 0x2ECC71)
        await banco.set_config("ecossistema_estados", json.dumps({p: d["estado"] for p, d in estados.items()}))
        await self._eventos_novos()
        if not self._mural_conferido:  # uma vez por início: se alguma novidade já desceu por cima do painel, ele volta para o fim
            canal = self._canal_mural()
            if canal is not None:
                try:
                    await self._descer_painel(canal, so_se_preciso=True)
                except discord.HTTPException:
                    log.warning("não consegui conferir o painel do mural")
            self._mural_conferido = True
        await self._atualizar_mensagem(estados)

    async def _eventos_novos(self) -> None:
        banco = self.bot.banco
        ultimo = await banco.get_config_int("ecossistema_ultimo_evento")
        if not ultimo:  # primeira vez: não avisa histórico antigo, só marca o ponto
            linha = await banco.um("SELECT MAX(id) AS m FROM ponte_eventos")
            await banco.set_config("ecossistema_ultimo_evento", int((linha or {})["m"] or 0) + 1)
            return
        novos = await banco.todos("SELECT id, projeto, tipo, codigo, detalhe FROM ponte_eventos WHERE id >= ? ORDER BY id LIMIT 20", (ultimo,))
        for r in novos:
            if r["tipo"] in EVENTOS_GRAVES:
                await enviar_log(self.bot, f"⚠️ {ROTULOS.get(r['projeto'], r['projeto'])}: {r['tipo']}", f"{r['codigo']} {r['detalhe']}".strip() or "Sem detalhe.", 0xE74C3C)
            elif r["tipo"] == "novidade":
                await self._postar_novidade(r["projeto"], r["codigo"], r["detalhe"])
        if novos:
            await banco.set_config("ecossistema_ultimo_evento", novos[-1]["id"] + 1)

    def _canal_mural(self) -> discord.TextChannel | None:
        for canal in getattr(self.bot, "get_all_channels", list)():
            if isinstance(canal, discord.TextChannel) and canal.name.lower().endswith("mural"):
                return canal
        return None

    async def _postar_novidade(self, projeto: str, codigo: str, detalhe: str) -> None:
        """Novidade enviada por um projeto (ex.: nova versão) vira um post no mural. Não repete: confere o histórico recente do canal,
        porque o projeto reenvia a mesma novidade a cada reinício."""
        canal = self._canal_mural()
        titulo = f"🆕 {codigo or ROTULOS.get(projeto, projeto)}"
        if canal is None:
            return
        try:
            async for m in canal.history(limit=50):
                if any((e.title or "") == titulo for e in m.embeds):
                    return
            e = discord.Embed(title=titulo, description=detalhe or "Nova versão no ar.", colour=self.bot.personalidade.atual.cor)
            e.set_footer(text=f"Novidade da rede · {ROTULOS.get(projeto, projeto)}")
            await canal.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
            await self._descer_painel(canal)
        except discord.HTTPException:
            log.warning("não consegui postar a novidade no mural")

    async def _descer_painel(self, canal: discord.TextChannel, so_se_preciso: bool = False) -> bool:
        """Reposta o painel "Mural da rede" (mesmo embed e mesmos botões) no fim do canal e apaga o antigo, para ele não ficar lá em cima.
        `so_se_preciso`: não faz nada se o painel já for a última mensagem. Devolve se reposicionou."""
        meu_id = getattr(getattr(self.bot, "user", None), "id", None)
        painel, ultima = None, True
        primeira = True
        async for m in canal.history(limit=100):
            e_painel = getattr(getattr(m, "author", None), "id", None) == meu_id and any(PAINEL_MURAL in (e.title or "") for e in getattr(m, "embeds", []))
            if e_painel:
                painel = m
                ultima = primeira
                break
            primeira = False
        if painel is None or (so_se_preciso and ultima):
            return False
        view = discord.ui.View(timeout=None)
        for linha in getattr(painel, "components", None) or []:
            for c in getattr(linha, "children", None) or []:
                if getattr(c, "url", None):
                    view.add_item(discord.ui.Button(label=c.label, url=c.url, emoji=c.emoji))
        embeds = [discord.Embed.from_dict(e.to_dict()) for e in painel.embeds]
        await canal.send(embeds=embeds, view=view, allowed_mentions=discord.AllowedMentions.none())
        try:
            await painel.delete()
        except discord.HTTPException:
            log.warning("não consegui apagar o painel antigo do mural")
        return True

    async def _atualizar_mensagem(self, estados: dict[str, dict]) -> None:
        canal_id = await self.bot.banco.get_config_int("canal_status")
        canal = self.bot.get_channel(canal_id) if canal_id else None
        if not isinstance(canal, discord.TextChannel):
            return
        embed = montar_embed(estados, time.time(), self.bot.personalidade.atual.cor)
        msg_id = await self.bot.banco.get_config_int("ecossistema_msg_status")
        try:
            if msg_id:
                await canal.get_partial_message(msg_id).edit(embed=embed)
                return
        except discord.NotFound:
            pass  # a equipe apagou a mensagem: procura a que já existe antes de postar outra
        except discord.HTTPException:
            return
        antiga = await self._achar_painel(canal)  # banco novo (deploy sem volume) esqueceu o id: reaproveita o painel que já está no canal
        if antiga is not None:
            try:
                await antiga.edit(embed=embed)
                await self.bot.banco.set_config("ecossistema_msg_status", antiga.id)
                return
            except discord.HTTPException:
                return
        try:
            msg = await canal.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            await self.bot.banco.set_config("ecossistema_msg_status", msg.id)
        except discord.HTTPException:
            log.warning("não consegui postar o status no canal")

    async def _achar_painel(self, canal: discord.TextChannel) -> discord.Message | None:
        """Última mensagem do próprio bot com o painel de status (evita um painel novo a cada reinício sem banco)."""
        try:
            async for m in canal.history(limit=30):
                if getattr(self.bot, "user", None) is not None and m.author.id == self.bot.user.id and any((e.title or "") == "🔆 Status dos projetos" for e in m.embeds):
                    return m
        except (TypeError, AttributeError, discord.HTTPException):
            return None
        return None


async def setup(bot) -> None:
    await bot.add_cog(Ecossistema(bot))

