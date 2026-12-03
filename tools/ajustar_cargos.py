"""Ajusta as PERMISSÕES de cargos existentes (menor privilégio). Não apaga, não renomeia, não move cargos.
Por padrão só SIMULA. Ao aplicar, grava um backup do valor anterior de cada cargo (pasta fora do repositório) que `--restaurar` usa para desfazer.
Para cargos de bot, compara o acesso EFETIVO (ver canal, enviar, conectar) por canal antes e depois e lista as perdas.
O token vem de DISCORD_TOKEN (nunca de argumento) e nunca é impresso.
ATENÇÃO: os repositórios são PÚBLICOS. Guarde os planos com IDs reais fora deles (ex.: Projetos/_reorganizacao-privado/).

Plano (JSON): {"cargos": [{"id": 1, "definir": ["view_channel", "send_messages"]},        # conjunto exato
                          {"id": 2, "adicionar": ["manage_messages"], "remover": ["mention_everyone"], "mencionavel": false}]}   # ajuste parcial
Use id igual ao do servidor para ajustar @everyone.

    DISCORD_TOKEN=... python tools/ajustar_cargos.py --guild 123 --plano plano.json [--aplicar] [--backup pasta]
    DISCORD_TOKEN=... python tools/ajustar_cargos.py --guild 123 --restaurar backup.json [--aplicar]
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
PROIBIDAS_NO_PLANO = {"administrator"}   # nunca CONCEDER Administrador por plano: exige decisão explícita do dono


def validar_plano(plano: dict, nomes_validos: set[str] | None = None) -> list[str]:
    erros = []
    for i, c in enumerate(plano.get("cargos", [])):
        if not isinstance(c.get("id"), int):
            erros.append(f"cargos[{i}]: falta o id numérico")
        if "definir" not in c and not c.get("adicionar") and not c.get("remover") and "mencionavel" not in c:
            erros.append(f"cargos[{i}]: não muda nada")
        if "definir" in c and (c.get("adicionar") or c.get("remover")):
            erros.append(f"cargos[{i}]: use «definir» OU «adicionar/remover», não os dois")
        for chave in ("definir", "adicionar", "remover"):
            for p in c.get(chave, []) or []:
                if nomes_validos is not None and p not in nomes_validos:
                    erros.append(f"cargos[{i}]: permissão desconhecida «{p}»")
                if chave in ("definir", "adicionar") and p in PROIBIDAS_NO_PLANO:
                    erros.append(f"cargos[{i}]: o plano não pode conceder «{p}» (exige decisão explícita do dono)")
    return erros


def calcular(atual: int, c: dict, Permissions) -> int:
    """Valor novo das permissões do cargo segundo o plano."""
    if "definir" in c:
        novo = Permissions.none()
        for p in c["definir"]:
            setattr(novo, p, True)
        return novo.value
    perms = Permissions(atual)
    for p in c.get("adicionar", []) or []:
        setattr(perms, p, True)
    for p in c.get("remover", []) or []:
        setattr(perms, p, False)
    return perms.value


async def _acesso(g, membro, discord) -> dict[int, tuple[bool, bool, bool]]:
    saida = {}
    for ch in g.channels:
        if isinstance(ch, discord.CategoryChannel):
            continue
        p = ch.permissions_for(membro)
        saida[ch.id] = (p.view_channel, p.send_messages, p.connect if isinstance(ch, (discord.VoiceChannel, discord.StageChannel)) else False)
    return saida


async def _acesso_simulado(g, membro, novos: dict[int, int], discord) -> dict[int, tuple[bool, bool, bool]]:
    """Acesso efetivo SE as permissões dos cargos fossem as de `novos` (id -> valor). Troca o valor em memória e devolve; não escreve no Discord."""
    guardados = {}
    for rid, valor in novos.items():
        r = g.default_role if rid == g.id else g.get_role(rid)
        if r is not None:
            guardados[r] = r._permissions
            r._permissions = valor
    try:
        return await _acesso(g, membro, discord)
    finally:
        for r, v in guardados.items():
            r._permissions = v


def _imprimir_perdas(g, nome: str, antes: dict, depois: dict, sufixo: str) -> None:
    perdas = [(cid, antes[cid], depois[cid]) for cid in antes if cid in depois and any(a and not d for a, d in zip(antes[cid], depois[cid]))]
    print(f"\nAcesso efetivo de {nome} {sufixo}: {len(perdas)} canal(is) com perda (ver/enviar/conectar):")
    for cid, a, d in perdas:
        print(f"  - #{g.get_channel(cid).name} ({cid}): antes={tuple(map(int, a))} depois={tuple(map(int, d))}")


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
        if not (eu.administrator or eu.manage_roles):
            print("O bot não tem «Gerenciar cargos» aqui. Nada foi feito.")
            return 5
        if plano is not None:
            nomes = {n for n, _ in discord.Permissions()}
            erros = validar_plano(plano, nomes)
            if erros:
                print("Plano inválido:\n- " + "\n- ".join(erros))
                return 3
            salvo = {"guild": guild_id, "quando": datetime.now().isoformat(timespec="seconds"), "cargos": []}
            antes_bots = {}
            for c in plano["cargos"]:
                r = g.default_role if c["id"] == guild_id else g.get_role(c["id"])
                if r is None:
                    print(f"cargo {c['id']} não existe; abortando sem alterar nada.")
                    return 6
                if r >= g.me.top_role and not eu.administrator and r != g.default_role:
                    print(f"o cargo «{r.name}» está acima do bot; não dá para editar. Abortando.")
                    return 7
                if r.managed and r.tags and r.tags.bot_id:
                    membro = await g.fetch_member(r.tags.bot_id)
                    antes_bots[r.id] = (membro, await _acesso(g, membro, discord))
                novo = calcular(r.permissions.value, c, discord.Permissions)
                salvo["cargos"].append({"id": r.id, "nome": r.name, "antes": r.permissions.value, "depois": novo, "mencionavel_antes": r.mentionable, "mencionavel_depois": c.get("mencionavel", r.mentionable)})
                tira = [n for n, v in discord.Permissions(r.permissions.value) if v and not discord.Permissions(novo).__getattribute__(n)]
                poe = [n for n, v in discord.Permissions(novo) if v and not discord.Permissions(r.permissions.value).__getattribute__(n)]
                print(("[aplicar] " if aplicar else "[simulação] ") + f"{r.name} ({r.id}): tira {tira or '-'} | põe {poe or '-'}" + (f" | mencionável {r.mentionable}->{c['mencionavel']}" if "mencionavel" in c and c["mencionavel"] != r.mentionable else ""))
            if not aplicar:
                novos = {i["id"]: i["depois"] for i in salvo["cargos"]}
                for rid, (membro, antes) in antes_bots.items():
                    depois = await _acesso_simulado(g, membro, novos, discord)
                    _imprimir_perdas(g, membro.name, antes, depois, "(simulado)")
                print("Simulação concluída. Nada foi alterado.")
                return 0
            pasta.mkdir(parents=True, exist_ok=True)
            arq = pasta / f"backup-cargos-{guild_id}-{datetime.now():%Y%m%d-%H%M%S}.json"
            arq.write_text(json.dumps(salvo, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"Backup: {arq}")
            for item in salvo["cargos"]:
                r = g.default_role if item["id"] == guild_id else g.get_role(item["id"])
                if item["antes"] != item["depois"] or item["mencionavel_antes"] != item["mencionavel_depois"]:
                    await r.edit(permissions=discord.Permissions(item["depois"]), mentionable=item["mencionavel_depois"], reason="Reorganização: menor privilégio")
                    await asyncio.sleep(0.8)
            await asyncio.sleep(2)
            for rid, (membro, antes) in antes_bots.items():
                membro = await g.fetch_member(membro.id)
                depois = await _acesso(g, membro, discord)
                _imprimir_perdas(g, membro.name, antes, depois, "")
            print("\nAplicado.")
            return 0
        for item in backup["cargos"]:
            r = g.default_role if item["id"] == guild_id else g.get_role(item["id"])
            if r is None:
                print(f"cargo {item['id']} não existe mais; pulei.")
                continue
            print(("[restaurar] " if aplicar else "[simulação] ") + f"{r.name}: {r.permissions.value} -> {item['antes']}")
            if aplicar:
                await r.edit(permissions=discord.Permissions(item["antes"]), mentionable=item.get("mencionavel_antes", r.mentionable), reason="Reorganização: restaurando backup")
                await asyncio.sleep(0.8)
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
