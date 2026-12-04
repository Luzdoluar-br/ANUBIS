"""Campanhas de parceria: a Solaris executa o que a equipe da ANÚBIS autorizou no site (ela é o coração da rede; a Kiza fica só com a VULPUS).

O site (SITEANUBIS) guarda o cadastro, a análise e as campanhas; a equipe prévia e AUTORIZA lá. A Solaris só executa:
- a cada 5 min pergunta ao site as campanhas autorizadas (chamada assinada com HMAC, nonce novo, janela de 2 min);
- publica no canal de parceria do servidor parceiro (o site entrega `canal_id`; sem ele, procura um canal com «parceri» no nome), só se a Solaris
  estiver no servidor e puder ver, enviar e incorporar links; nunca menciona ninguém;
- nunca repete: o estado da campanha é gravado ANTES do envio; uma campanha que ficou «enviando» por queda é reportada como falha, não reenviada;
- no máximo 1 campanha por servidor a cada 20 h (freio local, além do limite de 7 dias por parceiro e projeto que o site já aplica);
- informa o resultado ao site (assinado). Se a Solaris não está no servidor, o motivo volta ao painel: o parceiro precisa convidá-la.
Desligado enquanto ANUBIS_SITE_URL e ANUBIS_SITE_SEGREDO não existirem. Falha de rede nunca derruba o bot."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from typing import Any, Optional

import aiohttp
import discord
from discord.ext import commands, tasks

log = logging.getLogger("anubis.campanhas")

FREIO_POR_SERVIDOR_S = 20 * 3600
PROJETOS = ("anubis", "vulpus", "sonhe")
COR_PADRAO = 0xF5B942


# ---------------------------------------------------------------- protocolo (igual ao do site)
def assinar(segredo: str, metodo: str, caminho: str, ts: int, nonce: str, corpo: bytes) -> str:
    base = f"{metodo.upper()}\n{caminho}\n{ts}\n{nonce}\n".encode() + corpo
    return hmac.new(segredo.encode(), base, hashlib.sha256).hexdigest()


def cabecalhos(segredo: str, metodo: str, caminho: str, corpo: bytes, agora: float) -> dict[str, str]:
    ts, nonce = int(agora), secrets.token_hex(12)
    return {"Content-Type": "application/json", "X-Anubis-Ts": str(ts), "X-Anubis-Nonce": nonce,
            "X-Anubis-Assinatura": assinar(segredo, metodo, caminho, ts, nonce, corpo)}


def montar_embed(msg: dict) -> discord.Embed:
    """Embed a partir da mensagem que o site entrega (título, descrição, campos, rodapé, cor). Tudo cortado nos limites do Discord."""
    try:
        cor = int(str(msg.get("cor", "")).lstrip("#"), 16)
    except ValueError:
        cor = COR_PADRAO
    e = discord.Embed(title=str(msg.get("titulo", ""))[:250], description=str(msg.get("descricao", ""))[:1900], color=cor)
    for par in list(msg.get("campos") or [])[:6]:
        if isinstance(par, (list, tuple)) and len(par) == 2:
            e.add_field(name=str(par[0])[:250], value=str(par[1])[:900], inline=False)
    if msg.get("rodape"):
        e.set_footer(text=str(msg["rodape"])[:200])
    return e


def faltas_no_canal(guild: discord.Guild, canal: Any) -> list[str]:
    if guild.me is None or not hasattr(canal, "permissions_for"):
        return ["Ver Canal"]
    perms = canal.permissions_for(guild.me)
    return [nome for attr, nome in (("view_channel", "Ver Canal"), ("send_messages", "Enviar Mensagens"), ("embed_links", "Incorporar Links"))
            if not getattr(perms, attr, False)]


class Campanhas(commands.Cog):
    def __init__(self, bot) -> None:
        self.bot = bot
        self.url = (os.environ.get("ANUBIS_SITE_URL") or "").strip().rstrip("/")
        self._segredo = (os.environ.get("ANUBIS_SITE_SEGREDO") or "").strip()
        self._sessao: Optional[aiohttp.ClientSession] = None
        self._lock = asyncio.Lock()
        self._falhas = 0

    @property
    def ligado(self) -> bool:
        return bool(self.url and self._segredo)

    async def cog_load(self) -> None:
        if not self.ligado:
            log.info("Campanhas desligadas (faltam ANUBIS_SITE_URL e ANUBIS_SITE_SEGREDO)")
            return
        self.ciclo.start()

    async def cog_unload(self) -> None:
        self.ciclo.cancel()
        if self._sessao is not None:
            await self._sessao.close()

    # ---------------------------------------------------------------- rede
    async def _chamar(self, metodo: str, caminho: str, dados: Optional[dict] = None) -> Optional[dict]:
        corpo = json.dumps(dados, separators=(",", ":"), ensure_ascii=False).encode() if dados is not None else b""
        if self._sessao is None:
            self._sessao = aiohttp.ClientSession()
        cab = cabecalhos(self._segredo, metodo, caminho, corpo, time.time())
        try:
            async with self._sessao.request(metodo, self.url + caminho, data=corpo or None, headers=cab, timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status == 200:
                    return await r.json(content_type=None)
                log.warning("Site da Anúbis recusou %s %s (HTTP %s)", metodo, caminho, r.status)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
            log.info("Site da Anúbis indisponível (%s)", type(e).__name__)
        return None

    # ---------------------------------------------------------------- execução
    def _canal_do_parceiro(self, guild: discord.Guild, canal_id: int) -> Optional[Any]:
        canal = guild.get_channel(canal_id) if canal_id else None
        if canal is not None:
            return canal
        for c in guild.text_channels:  # o site ainda não conhece o canal: procura o de parceria pelo nome
            if "parceri" in c.name.lower():
                return c
        return None

    async def processar(self, c: dict) -> tuple[bool, str]:
        """Executa UMA campanha autorizada. Devolve (deu_certo, detalhe). Nunca levanta; nunca envia duas vezes."""
        banco = self.bot.banco
        try:
            cid = int(c["id"])
            chave = f"camp_{cid}"
            antes = await banco.get_config(chave, "")
            if antes == "ok":
                return True, "já enviada antes (confirmação reenviada)"
            if antes:
                return False, "envio interrompido antes de terminar: confira o canal e recrie a campanha se faltou"
            if c.get("projeto") not in PROJETOS:
                return False, "projeto desconhecido"
            gid = int(c.get("guild_id") or 0)
            guild = self.bot.get_guild(gid) if gid else None
            if guild is None:
                return False, "a Solaris não está nesse servidor: a equipe do parceiro precisa convidá-la"
            ultimo = await banco.get_config(f"camp_guild_{gid}", "")
            if ultimo and time.time() - float(ultimo) < FREIO_POR_SERVIDOR_S:
                return False, "freio: esse servidor já recebeu uma campanha nas últimas 20 h"
            canal = self._canal_do_parceiro(guild, int(c.get("canal_id") or 0))
            if canal is None:
                return False, "canal de parceria não encontrado nesse servidor"
            faltas = faltas_no_canal(guild, canal)
            if faltas:
                return False, "falta permissão: " + ", ".join(faltas)
            e = montar_embed(c.get("mensagem") or {})
            await banco.set_config(chave, "enviando")  # gravado ANTES: queda no meio nunca vira reenvio
            try:
                await canal.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException as exc:
                await banco.set_config(chave, f"erro:{str(getattr(exc, 'text', '') or exc)[:80]}")
                await banco.auditar("campanha:enviar", "site", gid, "falha", f"#{cid}")
                return False, f"o Discord recusou o envio ({getattr(exc, 'status', '?')})"
            await banco.set_config(chave, "ok")
            await banco.set_config(f"camp_guild_{gid}", time.time())
            await banco.auditar("campanha:enviar", "site", gid, "ok", f"#{cid} em #{canal.id}")
            return True, f"enviada em #{getattr(canal, 'name', canal.id)}"
        except Exception:
            log.exception("Erro ao executar a campanha %s", c.get("id"))
            return False, "erro interno da Solaris (veja o log)"

    async def rodada(self) -> int:
        """Uma rodada: pede as autorizadas, executa e informa. Devolve quantas foram enviadas."""
        enviadas = 0
        async with self._lock:
            r = await self._chamar("GET", "/api/bot/campanhas/pendentes")
            if r is None:
                self._falhas += 1
                return 0
            self._falhas = 0
            for c in (r.get("campanhas") or [])[:5]:
                ok, detalhe = await self.processar(c)
                enviadas += 1 if ok else 0
                if await self._chamar("POST", f"/api/bot/campanhas/{int(c['id'])}/resultado", {"ok": ok, "detalhe": detalhe}) is None:
                    log.warning("Resultado da campanha %s não chegou ao site; a confirmação é refeita na próxima rodada", c.get("id"))
        return enviadas

    @tasks.loop(minutes=5)
    async def ciclo(self) -> None:
        if self._falhas >= 5:  # disjuntor: depois de 5 falhas seguidas, espera 5 ciclos
            self._falhas -= 1
            return
        try:
            await self.rodada()
        except Exception:
            log.exception("Erro na rodada de campanhas")

    @ciclo.before_loop
    async def _antes(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot) -> None:
    await bot.add_cog(Campanhas(bot))
