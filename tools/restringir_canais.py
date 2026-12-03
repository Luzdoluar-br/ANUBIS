"""Ajusta QUEM VÊ e QUEM ESCREVE em canais já existentes. Não apaga, não renomeia, não move.
Por padrão só SIMULA. Ao aplicar, grava um backup das sobrescritas anteriores (pasta fora do repositório) que `--restaurar` usa para desfazer.
O token vem de DISCORD_TOKEN (nunca de argumento) e nunca é impresso.

ATENÇÃO: os repositórios são PÚBLICOS. Guarde os planos com IDs reais fora deles (ex.: Projetos/_reorganizacao-privado/).
Plano (JSON): {"canais": [{"id": 1, "esconder_de_everyone": true,
                           "cargos": {"<id do cargo>": {"ver": true, "enviar": true, "historico": true, "conectar": true, "falar": true}}}]}

    DISCORD_TOKEN=... python tools/restringir_canais.py --guild 123 --plano plano.json [--aplicar] [--backup pasta]
    DISCORD_TOKEN=... python tools/restringir_canais.py --guild 123 --restaurar backup.json [--aplicar]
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
    for i, c in enumerate(plano.get("canais", [])):
        if not isinstance(c.get("id"), int):
            erros.append(f"canais[{i}]: falta o id numérico")
        if not c.get("esconder_de_everyone") and not c.get("cargos"):
            erros.append(f"canais[{i}]: não muda nada")
        if c.get("esconder_de_everyone") and not c.get("cargos"):
            erros.append(f"canais[{i}]: esconde de @everyone sem liberar nenhum cargo (a equipe perderia acesso); libere ao menos um cargo")
    return erros


def descrever(c: dict) -> str:
    quem = ", ".join(f"{rid}({'ver' if p.get('ver', True) else '-'}{'+enviar' if p.get('enviar') else ''})" for rid, p in c.get("cargos", {}).items())
    return f"canal {c['id']}: " + ("esconde de @everyone; " if c.get("esconder_de_everyone") else "") + f"cargos: {quem or 'nenhum'}"


async def executar(token: str, guild_id: int, *, plano: dict | None, backup: dict | None, aplicar: bool, pasta: Path) -> int:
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
        eu = g.me.guild_permissions
        if not (eu.administrator or eu.manage_channels):
            print("O bot não tem «Gerenciar canais» aqui. Nada foi feito.")
            return 5
        if plano is not None:
            salvo = {"guild": guild_id, "quando": datetime.now().isoformat(timespec="seconds"), "canais": []}
            for c in plano["canais"]:
                ch = g.get_channel(c["id"])
                if ch is None:
                    print(f"canal {c['id']} não existe; abortando sem alterar nada.")
                    return 6
                salvo["canais"].append({"id": ch.id, "nome": ch.name, "overwrites": [
                    {"id": str(k.id), "type": 0 if isinstance(k, discord.Role) else 1, "allow": str(v.pair()[0].value), "deny": str(v.pair()[1].value)} for k, v in ch.overwrites.items()]})
                print(("[aplicar] " if aplicar else "[simulação] ") + f"#{ch.name}: " + descrever(c))
            if not aplicar:
                print("Simulação concluída. Nada foi alterado.")
                return 0
            pasta.mkdir(parents=True, exist_ok=True)
            arq = pasta / f"backup-restricao-{guild_id}-{datetime.now():%Y%m%d-%H%M%S}.json"
            arq.write_text(json.dumps(salvo, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"Backup: {arq}")
            for c in plano["canais"]:
                ch = g.get_channel(c["id"])
                if c.get("esconder_de_everyone"):
                    ow = ch.overwrites_for(g.default_role)
                    ow.view_channel = False
                    await ch.set_permissions(g.default_role, overwrite=ow, reason="Reorganização: área da equipe não deve ser pública")
                for rid, p in c.get("cargos", {}).items():
                    papel = g.get_role(int(rid))
                    if papel is None:
                        print(f"  cargo {rid} não existe; pulei.")
                        continue
                    ow = ch.overwrites_for(papel)
                    ow.view_channel = bool(p.get("ver", True))
                    ow.read_message_history = bool(p.get("historico", True))
                    ow.send_messages = bool(p.get("enviar", False))
                    if "conectar" in p:
                        ow.connect = bool(p["conectar"])
                    if "falar" in p:
                        ow.speak = bool(p["falar"])
                    await ch.set_permissions(papel, overwrite=ow, reason="Reorganização: acesso explícito da equipe")
                await asyncio.sleep(0.6)
            print("Aplicado.")
            return 0
        # restaurar
        for item in backup["canais"]:
            ch = g.get_channel(item["id"])
            if ch is None:
                print(f"canal {item['id']} não existe mais; pulei.")
                continue
            print(("[restaurar] " if aplicar else "[simulação] ") + f"#{ch.name}: {len(item['overwrites'])} sobrescritas")
            if not aplicar:
                continue
            novo = {}
            for o in item["overwrites"]:
                alvo = g.get_role(int(o["id"])) if o["type"] == 0 else g.get_member(int(o["id"])) or discord.Object(int(o["id"]))
                if alvo is None:
                    continue
                novo[alvo] = discord.PermissionOverwrite.from_pair(discord.Permissions(int(o["allow"])), discord.Permissions(int(o["deny"])))
            await ch.edit(overwrites=novo, reason="Reorganização: restaurando backup")
            await asyncio.sleep(0.6)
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
    return asyncio.run(executar(token, a.guild, plano=plano, backup=backup, aplicar=a.aplicar, pasta=Path(a.backup)))


if __name__ == "__main__":
    sys.exit(main())
