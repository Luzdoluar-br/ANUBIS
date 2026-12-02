"""Monta (ou só confere) a estrutura de um servidor real com o token do bot dele, SEM subir o bot inteiro.
Mesmo motor do /criarcanais: reaproveita o que existe, cria o que falta e nunca apaga nem muda canal existente.
Por padrão só SIMULA. O token vem da variável de ambiente DISCORD_TOKEN (nunca de argumento) e nunca é impresso.

    DISCORD_TOKEN=... python tools/aplicar_servidor.py --blueprint bot/blueprint.json --guild 123 [--aplicar]
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import discord  # noqa: E402

from nucleo import config as cfgmod  # noqa: E402
from nucleo import estrutura  # noqa: E402
from nucleo.banco import Banco  # noqa: E402
from nucleo.rede import texto_rede  # noqa: E402

PERMISSOES_NECESSARIAS = ("manage_channels", "manage_roles", "view_channel", "send_messages", "embed_links", "read_message_history")


def permissoes_que_faltam(perms: discord.Permissions) -> list[str]:
    if perms.administrator:
        return []
    return [p for p in PERMISSOES_NECESSARIAS if not getattr(perms, p)]


async def executar(token: str, guild_id: int, blueprint: dict, *, aplicar: bool, pausa: float) -> tuple[int, str]:
    """Devolve (código, texto). Código 0 = ok."""
    saida: list[str] = []
    cliente = discord.Client(intents=discord.Intents(guilds=True))  # só o necessário para enxergar o servidor; nada privilegiado
    pronto = asyncio.Event()

    @cliente.event
    async def on_ready() -> None:
        pronto.set()

    try:
        await cliente.login(token)
    except discord.LoginFailure:
        return 3, "Token recusado pelo Discord."
    conexao = asyncio.create_task(cliente.connect(reconnect=False))
    try:
        await asyncio.wait_for(pronto.wait(), timeout=60)
        guild = cliente.get_guild(guild_id)
        if guild is None:
            return 4, "O bot não está nesse servidor."
        faltam = permissoes_que_faltam(guild.me.guild_permissions)
        saida.append(f"Servidor: {guild.name} · bot: {cliente.user} · dono do servidor: {guild.owner_id}")
        if faltam:
            return 5, "\n".join(saida + [f"Faltam permissões ao bot neste servidor: {', '.join(faltam)}. Nada foi feito."])
        with tempfile.TemporaryDirectory() as pasta:
            banco = Banco(str(Path(pasta) / "aplicar.db"))
            await banco.conectar()
            try:
                # o banco é temporário: sem isto uma segunda rodada repostaria as mensagens iniciais. `vincular` só LÊ e reconhece o que já foi postado
                await estrutura.vincular(guild, blueprint, banco)
                rel = await estrutura.aplicar(guild, blueprint, banco, simular=not aplicar, pausa=pausa, variaveis={"rede": texto_rede()})
            finally:
                await banco.fechar()
        saida.append(rel.texto())
        return 0, "\n".join(saida)
    except asyncio.TimeoutError:
        return 6, "O bot não conectou ao gateway em 60 s."
    except (discord.Forbidden, discord.HTTPException) as e:
        return 7, "\n".join(saida + [f"O Discord recusou uma ação ({type(e).__name__}, HTTP {getattr(e, 'status', '?')}). O que já foi criado fica; rode de novo para continuar."])
    finally:
        await cliente.close()
        conexao.cancel()
        try:
            await conexao
        except (asyncio.CancelledError, Exception):
            pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--blueprint", required=True)
    ap.add_argument("--guild", type=int, required=True)
    ap.add_argument("--aplicar", action="store_true", help="cria de verdade (sem isso só simula)")
    ap.add_argument("--pausa", type=float, default=0.6, help="segundos entre criações (evita rate limit)")
    a = ap.parse_args(argv)
    token = (os.environ.get("DISCORD_TOKEN") or "").strip()
    if not token:
        print("Defina DISCORD_TOKEN no ambiente.", file=sys.stderr)
        return 2
    bp = estrutura.carregar_blueprint(a.blueprint)
    codigo, texto = asyncio.run(executar(token, a.guild, bp, aplicar=a.aplicar, pausa=a.pausa))
    print(cfgmod.mascarar(texto, [token]))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
