"""Auditoria SOMENTE LEITURA de um servidor Discord (nunca altera nada).

Gera um retrato (cargos, canais, permissões, tópicos, mensagens fixadas, webhooks) e uma lista de achados.
O token vem da variável de ambiente DISCORD_TOKEN (nunca de argumento) e nunca é impresso nem gravado.
A saída vai para uma pasta FORA dos repositórios (padrão: ../_auditorias), porque o retrato pode conter nomes e trechos privados.

    DISCORD_TOKEN=... python tools/auditar_servidores.py --guild 123 [--saida pasta]
    python tools/auditar_servidores.py --retrato arquivo.json          # só analisa um retrato/backup já salvo (sem rede)

Limitações que ficam registradas no próprio retrato (campo "limites"): sem intent de membros não há lista de bots;
sem "Gerenciar webhooks" não há webhooks; sem "Ler histórico" não há mensagens fixadas.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

VER, ENVIAR = 1 << 10, 1 << 11
ADMIN, GER_CANAIS, GER_SERVIDOR, EXPULSAR, BANIR = 1 << 3, 1 << 4, 1 << 5, 1 << 1, 1 << 2
GER_MENSAGENS, MENCIONAR_TODOS, GER_CARGOS, GER_WEBHOOKS, MODERAR, GER_THREADS = 1 << 13, 1 << 17, 1 << 28, 1 << 29, 1 << 40, 1 << 34
PERIGOSAS = {"administrador": ADMIN, "gerenciar canais": GER_CANAIS, "gerenciar servidor": GER_SERVIDOR, "expulsar": EXPULSAR, "banir": BANIR,
             "gerenciar mensagens": GER_MENSAGENS, "mencionar @everyone": MENCIONAR_TODOS, "gerenciar cargos": GER_CARGOS,
             "gerenciar webhooks": GER_WEBHOOKS, "moderar membros": MODERAR, "gerenciar threads": GER_THREADS}

# Nomes que indicam área interna (equipe, logs, administração). Só um sinal: o achado é "verifique", não "está errado".
PADRAO_INTERNO = re.compile(r"((?<!change)log|modera|teste|audit|equipe|staff|admin|dono|denúncia|denuncia|decis|escalon|investig|helper|lideran|operaç|operac|arquivo-de-casos|aprova|arquivo-morto|quadro-geral)", re.I)
# Cargos que, pelo nome, parecem estético/de progressão/notificação e não deveriam ter poder.
PADRAO_COSMETICO = re.compile(r"(kitsune|demôni|demoni|anjo|apoiador|nitro|booster|aviso|ping|notifica|nível|nivel|membro|verificad|vip|cor )", re.I)


def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def visibilidade(canal: dict, guild_id: int) -> str:
    """Visibilidade para @everyone olhando só as sobrescritas DO PRÓPRIO canal (a categoria não se propaga em tempo de execução)."""
    ev = [o for o in canal.get("overwrites", []) if _int(o["id"]) == guild_id and _int(o["type"]) == 0]
    if ev and _int(ev[0]["deny"]) & VER:
        return "privado"
    if ev and _int(ev[0]["allow"]) & VER:
        return "público"
    return "padrão"      # sem regra explícita: vale a permissão base de @everyone (normalmente enxerga)


def analisar(retrato: dict) -> list[dict]:
    """Devolve achados: {"gravidade": P0..P3, "tipo", "onde", "texto"}. Funciona com retrato completo ou só com um backup de canais."""
    g = _int(retrato["guild"])
    canais = retrato.get("canais", [])
    cargos = retrato.get("cargos", [])
    achados: list[dict] = []

    def add(grav, tipo, onde, texto):
        achados.append({"gravidade": grav, "tipo": tipo, "onde": onde, "texto": texto})

    cats = {c["id"]: c for c in canais if c.get("categoria")}
    for c in canais:
        if c.get("categoria"):
            continue
        pai = cats.get(c.get("pai"))
        v = visibilidade(c, g)
        if pai is not None and visibilidade(pai, g) == "privado" and v == "padrão":   # «público» explícito = intenção declarada (ex.: painel de tíquetes)
            interno = bool(PADRAO_INTERNO.search(c["nome"]))
            add("P0" if interno else "P2", "canal-fora-da-categoria-privada", f"{c['nome']} ({c['id']})",
                f"A categoria «{pai['nome']}» esconde de @everyone, mas o canal tem sobrescritas próprias e NÃO esconde: pode estar legível por todos"
                + (" (nome de área interna). Verificar ao vivo." if interno else ". Se for painel público de propósito, ok; senão corrigir."))
        elif v != "privado" and PADRAO_INTERNO.search(c["nome"]) and not (pai is None):
            add("P1", "nome-interno-visivel", f"{c['nome']} ({c['id']})", "Nome de área interna e sem bloqueio de visão para @everyone. Confirmar se é intencional.")
    nomes: dict[str, list] = {}
    for c in canais:
        nomes.setdefault((c["nome"], bool(c.get("categoria"))), []).append(c)
    for (nome, eh_cat), lista in nomes.items():
        if len(lista) > 1:
            add("P2", "nome-repetido", f"{nome} ({', '.join(str(x['id']) for x in lista)})",
                "Mesmo nome em mais de um " + ("categoria." if eh_cat else "canal; conferir se a finalidade é diferente (ex.: um por área)."))
    for cat in cats.values():
        if not any(c.get("pai") == cat["id"] for c in canais if not c.get("categoria")):
            add("P3", "categoria-vazia", f"{cat['nome']} ({cat['id']})", "Categoria sem canais.")
    for c in canais:
        if not c.get("categoria") and c.get("tipo") in (0, 5, 15) and "topico" in c and not (c.get("topico") or "").strip():
            add("P3", "sem-topico", f"{c['nome']} ({c['id']})", "Canal de texto sem tópico (finalidade não explicada).")
    for r in cargos:
        p = _int(r.get("perms"))
        quais = [n for n, b in PERIGOSAS.items() if p & b]
        if r.get("id") is not None and _int(r["id"]) == g and quais:
            so_mencao = quais == ["mencionar @everyone"]   # padrão do Discord; risco de spam, não de controle do servidor
            add("P1" if so_mencao else "P0", "everyone-perigoso", "@everyone", "Permissões perigosas para todos: " + ", ".join(quais))
        elif r.get("gerenciado") and p & ADMIN:
            add("P1", "bot-administrador", f"{r['nome']} ({r['id']})", "Cargo de bot/integração com Administrador. Justificar ou reduzir (exige autorização do dono).")
        elif not r.get("gerenciado") and quais and PADRAO_COSMETICO.search(r["nome"]):
            add("P1", "cargo-estetico-com-poder", f"{r['nome']} ({r['id']})", "Nome de cargo estético/notificação com: " + ", ".join(quais))
        elif not r.get("gerenciado") and p & ADMIN:
            add("P2", "administrador", f"{r['nome']} ({r['id']})", "Cargo com Administrador: confirmar que é só da direção.")
    return achados


def para_markdown(retrato: dict, achados: list[dict]) -> str:
    g = _int(retrato["guild"])
    L = [f"# Auditoria: {retrato.get('nome', g)} ({g})", f"Retrato: {retrato.get('quando', '?')}", ""]
    if retrato.get("limites"):
        L += ["## Limites desta coleta"] + [f"- {x}" for x in retrato["limites"]] + [""]
    L += ["## Achados"]
    if not achados:
        L.append("Nenhum achado automático.")
    for a in sorted(achados, key=lambda a: (a["gravidade"], a["tipo"])):
        L.append(f"- **{a['gravidade']}** `{a['tipo']}` {a['onde']}: {a['texto']}")
    cats = {c["id"]: c for c in retrato.get("canais", []) if c.get("categoria")}
    L += ["", "## Estrutura (visibilidade para @everyone, só pelas regras do próprio item)"]
    for cat in sorted(cats.values(), key=lambda c: c.get("posicao", 0)):
        L.append(f"- [{visibilidade(cat, g)}] **{cat['nome']}** ({cat['id']})")
        for ch in sorted((c for c in retrato["canais"] if c.get("pai") == cat["id"] and not c.get("categoria")), key=lambda c: c.get("posicao", 0)):
            L.append(f"  - [{visibilidade(ch, g)}] {ch['nome']} ({ch['id']})" + (f" — {ch['topico']}" if ch.get("topico") else ""))
    soltos = [c for c in retrato.get("canais", []) if not c.get("categoria") and c.get("pai") not in cats]
    for ch in soltos:
        L.append(f"- (sem categoria) [{visibilidade(ch, g)}] {ch['nome']} ({ch['id']})")
    if retrato.get("cargos"):
        L += ["", "## Cargos (do mais alto ao mais baixo)"]
        for r in sorted(retrato["cargos"], key=lambda r: -_int(r.get("posicao"))):
            p = _int(r.get("perms"))
            L.append(f"- {r['nome']} ({r['id']}){' [bot/integração]' if r.get('gerenciado') else ''}: " + (", ".join(n for n, b in PERIGOSAS.items() if p & b) or "sem permissões perigosas"))
    return "\n".join(L) + "\n"


async def coletar(token: str, guild_id: int) -> dict:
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
        guild = cliente.get_guild(guild_id)
        if guild is None:
            raise SystemExit("O bot não está nesse servidor (ou o ID está errado).")
        limites: list[str] = []
        eu = guild.me.guild_permissions
        retrato = {"guild": guild.id, "nome": guild.name, "quando": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "limites": limites,
                   "cargos": [{"id": r.id, "nome": r.name, "posicao": r.position, "gerenciado": r.managed, "perms": r.permissions.value} for r in guild.roles],
                   "canais": [], "fixadas": {}, "webhooks": []}
        for ch in guild.channels:
            retrato["canais"].append({
                "id": ch.id, "nome": ch.name, "tipo": ch.type.value, "categoria": ch.type == discord.ChannelType.category,
                "pai": ch.category_id if ch.type != discord.ChannelType.category else None, "posicao": ch.position,
                "topico": getattr(ch, "topic", None) or "",
                "overwrites": [{"id": str(k.id), "type": 0 if isinstance(k, discord.Role) else 1, "allow": str(v.pair()[0].value), "deny": str(v.pair()[1].value)}
                               for k, v in ch.overwrites.items()]})
        if eu.manage_webhooks or eu.administrator:
            for w in await guild.webhooks():
                retrato["webhooks"].append({"id": w.id, "nome": w.name, "canal": w.channel_id, "tipo": w.type.name})
        else:
            limites.append("Sem «Gerenciar webhooks»: webhooks não listados.")
        if eu.read_message_history or eu.administrator:
            for ch in guild.text_channels:
                try:
                    pins = await ch.pins()
                except discord.Forbidden:
                    continue
                if pins:
                    retrato["fixadas"][str(ch.id)] = [{"id": m.id, "autor_bot": m.author.bot, "texto": (m.content or "")[:60], "embeds": len(m.embeds), "botoes": sum(len(r.children) for r in m.components if hasattr(r, "children"))} for m in pins]
                await asyncio.sleep(0.3)
        else:
            limites.append("Sem «Ler histórico»: mensagens fixadas não lidas.")
        limites.append("Lista de bots e membros por cargo não coletada (exige o intent privilegiado de membros).")
        return retrato
    finally:
        await cliente.close()
        tarefa.cancel()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    grupo = ap.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--guild", type=int)
    grupo.add_argument("--retrato", help="analisa um retrato/backup já salvo, sem rede")
    ap.add_argument("--saida", default=str(RAIZ.parent / "_auditorias"))
    a = ap.parse_args(argv)
    if a.retrato:
        retrato = json.loads(Path(a.retrato).read_text(encoding="utf-8"))
    else:
        token = (os.environ.get("DISCORD_TOKEN") or "").strip()
        if not token:
            print("Falta a variável DISCORD_TOKEN (token de um bot AUTORIZADO neste servidor). Nada foi feito.", file=sys.stderr)
            return 2
        retrato = asyncio.run(coletar(token, a.guild))
    achados = analisar(retrato)
    pasta = Path(a.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    base = f"auditoria-{retrato['guild']}-{datetime.now():%Y%m%d-%H%M%S}"
    if not a.retrato:
        (pasta / f"{base}.json").write_text(json.dumps(retrato, ensure_ascii=False, indent=1), encoding="utf-8")
    (pasta / f"{base}.md").write_text(para_markdown(retrato, achados), encoding="utf-8")
    print(f"{len(achados)} achado(s). Relatório em {pasta / (base + '.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
