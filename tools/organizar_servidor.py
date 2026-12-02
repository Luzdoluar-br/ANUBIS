"""Organiza um servidor que já existe a partir de um plano JSON: reordena categorias e move canais "sobrando" para uma categoria separada.
Nunca apaga nem renomeia nada. Por padrão só SIMULA. Ao aplicar, grava um backup (pai, posição e permissões de cada canal) que `--restaurar` usa para desfazer.
O token vem da variável de ambiente DISCORD_TOKEN (nunca de argumento) e nunca é impresso.

    DISCORD_TOKEN=... python tools/organizar_servidor.py --plano plano.json --guild 123 [--aplicar] [--backup pasta]
    DISCORD_TOKEN=... python tools/organizar_servidor.py --restaurar pasta/backup-organizacao-123-....json --guild 123 [--aplicar]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import discord  # noqa: E402

from nucleo import config as cfgmod  # noqa: E402
from nucleo import organizacao  # noqa: E402


async def executar(token: str, guild_id: int, *, plano: dict | None, retrato: dict | None, aplicar: bool, pasta_backup: Path | None) -> tuple[int, str]:
    saida: list[str] = []
    cliente = discord.Client(intents=discord.Intents(guilds=True))  # só o necessário para enxergar o servidor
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
        perms = guild.me.guild_permissions
        if not (perms.administrator or perms.manage_channels):
            return 5, "O bot precisa de «Gerenciar canais» neste servidor. Nada foi feito."
        saida.append(f"Servidor: {guild.name} · bot: {cliente.user}")
        if retrato is not None:
            saida += await organizacao.restaurar(guild, retrato, aplicar=aplicar)
        else:
            _, linhas = await organizacao.executar_plano(guild, plano or {}, aplicar=aplicar, pasta_backup=pasta_backup)
            saida += linhas
        return 0, "\n".join(saida)
    except ValueError as e:
        return 8, "\n".join(saida + [f"Plano recusado: {e}. Nada foi alterado."])
    except asyncio.TimeoutError:
        return 6, "O bot não conectou ao gateway em 60 s."
    except (discord.Forbidden, discord.HTTPException) as e:
        return 7, "\n".join(saida + [f"O Discord recusou uma ação ({type(e).__name__}, HTTP {getattr(e, 'status', '?')}: {str(getattr(e, 'text', ''))[:300]}). Há backup: use --restaurar para desfazer."])
    finally:
        await cliente.close()
        conexao.cancel()
        try:
            await conexao
        except (asyncio.CancelledError, Exception):
            pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--guild", type=int, required=True)
    grupo = ap.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--plano", help="arquivo JSON com o plano")
    grupo.add_argument("--restaurar", help="backup gerado por uma aplicação anterior")
    ap.add_argument("--aplicar", action="store_true", help="altera de verdade (sem isso só simula)")
    ap.add_argument("--backup", default="backups", help="pasta onde o backup é gravado")
    a = ap.parse_args(argv)
    token = (os.environ.get("DISCORD_TOKEN") or "").strip()
    if not token:
        print("Defina DISCORD_TOKEN no ambiente.", file=sys.stderr)
        return 2
    plano = retrato = None
    if a.plano:
        plano = json.loads(Path(a.plano).read_text(encoding="utf-8"))
        problemas = organizacao.validar_plano(plano)
        if problemas:
            print("Plano inválido: " + "; ".join(problemas), file=sys.stderr)
            return 8
    else:
        retrato = json.loads(Path(a.restaurar).read_text(encoding="utf-8"))
    codigo, texto = asyncio.run(executar(token, a.guild, plano=plano, retrato=retrato, aplicar=a.aplicar, pasta_backup=Path(a.backup)))
    print(cfgmod.mascarar(texto, [token]))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
