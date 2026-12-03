"""Sincroniza a EQUIPE GLOBAL da rede (cargos hierárquicos) entre a Anúbis (referência) e os projetos. Por padrão só SIMULA.

Regras:
- A referência é a Anúbis: o cargo global de cada pessoa lá manda nos outros servidores.
- Quem NÃO está na Anúbis aparece como «fora da central» e nunca é alterado (o dono precisa trazer a pessoa para a central).
- O dono de cada servidor nunca perde cargo. Bots e o cargo 🤖 Sistemas ficam de fora (não são nível de funcionário).
- Cada servidor é lido e alterado pelo seu token (Solaris precisa estar nos três, com Gerenciar Cargos acima dos cargos globais).
- Tudo que for aplicado é gravado num registro JSON (pasta fora do repositório) e leva o motivo «sincronia-equipe» no log de auditoria do Discord.
- Os repositórios são PÚBLICOS: IDs reais ficam só no registro local, nunca em commit.

    DISCORD_TOKEN=... python tools/sincronizar_equipe.py --anubis 111 --projetos 222,333 [--aplicar] [--registro pasta]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

# do mais alto ao mais baixo (🤖 Sistemas fica fora da hierarquia de pessoas)
HIERARQUIA = ("☥ Anúbis", "🧠 Administração", "⚜️ Staff | Header", "⚜️ Staff", "🫂 Helper | Header", "🫂 Helper")
MOTIVO = "sincronia-equipe"


def cargo_global(nomes_de_cargos) -> str | None:
    """O cargo hierárquico mais alto que a pessoa tem (None se nenhum)."""
    tem = set(nomes_de_cargos)
    return next((n for n in HIERARQUIA if n in tem), None)


def planejar(estado: dict[str, dict[int, str | None]], referencia: str, donos: dict[str, int] | None = None) -> dict:
    """estado: {servidor: {user_id: cargo_global|None}} só com pessoas (sem bots). Devolve ações e divergências.

    acoes: {"servidor", "user_id", "de", "para"}; fora_da_central: user_ids com cargo em projeto e ausentes da referência.
    """
    donos = donos or {}
    ref = estado.get(referencia, {})
    acoes, fora = [], []
    for srv, membros in estado.items():
        if srv == referencia:
            continue
        for uid, atual in membros.items():
            if uid not in ref:
                if atual is not None:
                    fora.append({"servidor": srv, "user_id": uid, "cargo": atual})
                continue
            alvo = ref[uid]
            if atual == alvo:
                continue
            if donos.get(srv) == uid and alvo is None:
                continue  # dono do servidor nunca perde cargo
            acoes.append({"servidor": srv, "user_id": uid, "de": atual, "para": alvo})
    return {"acoes": acoes, "fora_da_central": fora}


async def _ler(client, guild_id: int) -> tuple[dict[int, str | None], int, dict[str, object]]:
    import discord
    g = client.get_guild(guild_id)
    if g is None:
        raise RuntimeError(f"a Solaris não está no servidor {guild_id}")
    nomes = {r.id: r.name for r in g.roles}
    membros: dict[int, str | None] = {}
    after = 0
    while True:
        lote = await client.http.get_members(guild_id, 1000, after)
        if not lote:
            break
        for m in lote:
            if m["user"].get("bot"):
                continue
            membros[int(m["user"]["id"])] = cargo_global(nomes.get(int(r)) for r in m["roles"])
        after = int(lote[-1]["user"]["id"])
        if len(lote) < 1000:
            break
    return membros, g.owner_id, {r.name: r for r in g.roles}


async def principal(args) -> int:
    import discord
    client = discord.Client(intents=discord.Intents(guilds=True))
    pronto = asyncio.Event()

    @client.event
    async def on_ready():
        pronto.set()

    await client.login(os.environ["DISCORD_TOKEN"].strip())
    tarefa = asyncio.create_task(client.connect(reconnect=False))
    await asyncio.wait_for(pronto.wait(), 60)
    ids = {"anubis": args.anubis, **{f"projeto{i}": g for i, g in enumerate(args.projetos, 1)}}
    estado, donos, cargos = {}, {}, {}
    for nome, gid in ids.items():
        estado[nome], donos[nome], cargos[nome] = await _ler(client, gid)
    plano = planejar(estado, "anubis", donos)
    for a in plano["acoes"]:
        print(f"{'APLICA' if args.aplicar else 'PLANO '} {a['servidor']}: usuário ...{str(a['user_id'])[-4:]} {a['de']} -> {a['para']}")
    for f in plano["fora_da_central"]:
        print(f"FORA DA CENTRAL {f['servidor']}: usuário ...{str(f['user_id'])[-4:]} tem {f['cargo']} mas não está na Anúbis (não alterado)")
    if not plano["acoes"] and not plano["fora_da_central"]:
        print("Equipe já sincronizada.")
    feitos = []
    if args.aplicar:
        for a in plano["acoes"]:
            g = client.get_guild(ids[a["servidor"]])
            m = await g.fetch_member(a["user_id"])
            tira = [cargos[a["servidor"]][n] for n in HIERARQUIA if n in cargos[a["servidor"]] and cargos[a["servidor"]][n] in m.roles and n != a["para"]]
            if tira:
                await m.remove_roles(*tira, reason=MOTIVO)
            if a["para"] and cargos[a["servidor"]].get(a["para"]) not in m.roles:
                await m.add_roles(cargos[a["servidor"]][a["para"]], reason=MOTIVO)
            feitos.append(a)
        pasta = Path(args.registro or RAIZ_PADRAO)
        pasta.mkdir(parents=True, exist_ok=True)
        arq = pasta / f"sincronia-equipe-{datetime.now():%Y%m%d-%H%M%S}.json"
        arq.write_text(json.dumps({"acoes": feitos, "fora_da_central": plano["fora_da_central"]}, ensure_ascii=False, indent=1), encoding="utf-8")
        print("registro:", arq.name)
    await client.close()
    tarefa.cancel()
    return 0


RAIZ_PADRAO = Path(__file__).resolve().parent.parent.parent / "_backups-organizacao"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--anubis", type=int, required=True)
    ap.add_argument("--projetos", type=lambda s: [int(x) for x in s.split(",")], required=True)
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--registro")
    return asyncio.run(principal(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
