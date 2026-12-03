"""Preenche o TÓPICO de canais de texto que estão sem descrição. Nunca troca um tópico que já existe (a menos que --sobrescrever).
Por padrão só SIMULA. Ao aplicar, grava backup dos tópicos anteriores (pasta fora do repositório); `--restaurar` desfaz.
O token vem de DISCORD_TOKEN. Planos com IDs reais ficam fora dos repositórios (são públicos).

Plano (JSON): {"topicos": {"<id do canal>": "texto de até 1024 caracteres"}}
    DISCORD_TOKEN=... python tools/definir_topicos.py --guild 123 --plano plano.json [--aplicar] [--sobrescrever]
    DISCORD_TOKEN=... python tools/definir_topicos.py --guild 123 --restaurar backup.json [--aplicar]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def validar_plano(plano: dict) -> list[str]:
    erros = []
    for k, v in plano.get("topicos", {}).items():
        if not str(k).isdigit():
            erros.append(f"id inválido: {k}")
        if not isinstance(v, str) or not v.strip():
            erros.append(f"{k}: texto vazio")
        elif len(v) > 1024:
            erros.append(f"{k}: tópico passa de 1024 caracteres")
    return erros


async def executar(token: str, guild_id: int, *, plano: dict | None, backup: dict | None, aplicar: bool, sobrescrever: bool, pasta: Path) -> int:
    import discord
    cliente = discord.Client(intents=discord.Intents(guilds=True))
    pronto = asyncio.Event()

    @cliente.event
    async def on_ready() -> None:
        pronto.set()

    await cliente.login(token)
    tarefa = asyncio.create_task(cliente.connect(reconnect=False))
    try:
        await asyncio.wait_for(pronto.wait(), 60)
        g = cliente.get_guild(guild_id)
        if g is None:
            print("O bot não está nesse servidor.")
            return 4
        if backup is not None:
            for cid, antigo in backup["topicos"].items():
                ch = g.get_channel(int(cid))
                if ch is None:
                    continue
                print(("[restaurar] " if aplicar else "[simulação] ") + f"#{ch.name}")
                if aplicar:
                    await ch.edit(topic=antigo or None, reason="Reorganização: restaurando tópico")
                    await asyncio.sleep(0.8)
            return 0
        salvo = {"guild": guild_id, "quando": datetime.now().isoformat(timespec="seconds"), "topicos": {}}
        fazer = []
        for cid, texto in plano["topicos"].items():
            ch = g.get_channel(int(cid))
            if not isinstance(ch, discord.TextChannel):
                print(f"{cid}: não é canal de texto; pulei.")
                continue
            if ch.topic and not sobrescrever:
                print(f"#{ch.name}: já tem tópico; mantive.")
                continue
            salvo["topicos"][cid] = ch.topic or ""
            fazer.append((ch, texto))
            print(("[aplicar] " if aplicar else "[simulação] ") + f"#{ch.name}: {texto}")
        if not aplicar:
            print(f"Simulação: {len(fazer)} tópico(s). Nada foi alterado.")
            return 0
        pasta.mkdir(parents=True, exist_ok=True)
        arq = pasta / f"backup-topicos-{guild_id}-{datetime.now():%Y%m%d-%H%M%S}.json"
        arq.write_text(json.dumps(salvo, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Backup: {arq}")
        for ch, texto in fazer:
            await ch.edit(topic=texto, reason="Reorganização: canal sem descrição")
            await asyncio.sleep(1.0)
        print(f"Aplicado em {len(fazer)} canal(is).")
        return 0
    finally:
        await cliente.close()
        tarefa.cancel()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--guild", type=int, required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--plano")
    g.add_argument("--restaurar")
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--sobrescrever", action="store_true")
    ap.add_argument("--backup", default=str(RAIZ.parent / "_backups-organizacao"))
    a = ap.parse_args(argv)
    token = (os.environ.get("DISCORD_TOKEN") or "").strip()
    if not token:
        print("Falta a variável DISCORD_TOKEN. Nada foi feito.", file=sys.stderr)
        return 2
    plano = backup = None
    if a.plano:
        plano = json.loads(Path(a.plano).read_text(encoding="utf-8"))
        erros = validar_plano(plano)
        if erros:
            print("Plano inválido:\n- " + "\n- ".join(erros), file=sys.stderr)
            return 3
    else:
        backup = json.loads(Path(a.restaurar).read_text(encoding="utf-8"))
    return asyncio.run(executar(token, a.guild, plano=plano, backup=backup, aplicar=a.aplicar, sobrescrever=a.sobrescrever, pasta=Path(a.backup)))


if __name__ == "__main__":
    sys.exit(main())
