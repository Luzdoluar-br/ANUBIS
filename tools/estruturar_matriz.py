"""Completa a estrutura da MATRIZ (servidor da Anúbis) com os cargos REAIS do servidor: parcerias, gestão dos projetos, arquivo institucional,
área do dono e o nome novo das cortes. Idempotente: acha pelo nome, cria só o que falta, nunca apaga nada e só posta a mensagem inicial
em canal que acabou de criar. Por padrão só SIMULA. O token vem de DISCORD_TOKEN (nunca de argumento) e nunca é impresso.

    DISCORD_TOKEN=... python tools/estruturar_matriz.py --guild 123 [--aplicar]
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import discord  # noqa: E402

from nucleo.estrutura import normalizar_nome  # noqa: E402

DONO, ADM, HEADER, STAFF = "☥ Anúbis", "🧠 Administração", "⚜️ Staff | Header", "⚜️ Staff"
EQ_VULPUS, EQ_SONHE = "🦊 VULPUS · Equipe", "🌙 SONHE · Equipe"
COR = 0xF5B942

# permissões: "rw" ver e escrever; "r" só ler (arquivo)
ESTRUTURA = [
    {"nome": "⚖️ CORTES E JUSTIÇA", "renomear_de": "CORTES", "criar": False, "acesso": None, "canais": [
        ("⚖️・decisoes-e-sentencas", "Decisões e sentenças das cortes dos projetos, em um só lugar para consulta da equipe.",
         ("Decisões e sentenças", "Aqui ficam, resumidas, as decisões das cortes de cada projeto (quem, o quê, por quê). A prova e o histórico completo ficam no arquivo institucional. O julgamento de cada caso acontece na corte do projeto; esta sala é para consulta."), None)]},
    {"nome": "🤝 ECOSSISTEMA DE PARCERIAS", "acesso": {DONO: "rw", ADM: "rw", HEADER: "rw", STAFF: "rw"}, "canais": [
        ("📥・solicitacoes-parcerias", "Avisos de pedidos de parceria vindos do site. A análise é feita no painel do site.",
         ("Solicitações de parceria", "Os pedidos chegam pelo formulário do site da ANÚBIS e são analisados no painel: aprovar, rejeitar ou pedir mais informações, sempre com observação. Esta sala é o aviso rápido de que há pedido novo."), None),
        ("📣・campanhas-parcerias", "Campanhas autorizadas e o resultado de cada envio feito pela Kiza.",
         ("Campanhas de parceria", "Toda campanha é criada no painel, vista em prévia e **autorizada** por alguém da equipe antes de qualquer envio. A Kiza publica só em servidor com parceria ativa, sem repetir e sem mencionar ninguém. O resultado de cada envio volta ao painel."), None),
        ("🤝・parceiros-ativos", "Anotações rápidas sobre parceiros ativos (a lista oficial fica no painel do site).",
         ("Parceiros ativos", "A lista oficial fica no painel do site: um parceiro, vários projetos, sem duplicar. Combinados e contatos de cada parceiro podem ser anotados aqui."), None)]},
    {"nome": "🗂️ GESTÃO DOS PROJETOS", "acesso": {DONO: "rw", ADM: "rw", HEADER: "rw"}, "canais": [
        ("🦊・gestao-vulpus", "Pendências, metas e decisões de gestão da VULPUS que precisam da Matriz.", None, {EQ_VULPUS: "rw"}),
        ("🌙・gestao-sonhe", "Pendências, metas e decisões de gestão do SONHE que precisam da Matriz.", None, {EQ_SONHE: "rw"}),
        ("🎯・pendencias-gerais", "O que espera decisão ou ação da administração, de qualquer projeto.", None, None)]},
    {"nome": "🏛️ ARQUIVO INSTITUCIONAL", "acesso": {DONO: "r", ADM: "r", HEADER: "r"}, "canais": [
        ("📦・arquivo-vulpus-equipe", "Histórico preservado da equipe da VULPUS (manuais, chats, mídias, investigações). Somente leitura.",
         ("Arquivo da equipe da VULPUS", "Cópia preservada, só leitura, dos canais de equipe da VULPUS retirados do servidor na reorganização. Cada arquivo anexado traz as mensagens com autor, data, texto, anexos e reações."), None),
        ("📦・arquivo-vulpus-cortes", "Cortes encerradas e denúncias antigas da VULPUS. Somente leitura.",
         ("Arquivo das cortes e denúncias da VULPUS", "Cópia preservada das cortes encerradas (#1 e #2) e do tíquete de denúncia retirados da VULPUS. Serve de prova e histórico; nada aqui é editado."), None),
        ("📦・arquivo-sonhe-equipe", "Histórico preservado da equipe do SONHE (quadro geral e canais retirados). Somente leitura.",
         ("Arquivo da equipe do SONHE", "Cópia preservada, só leitura, dos canais de equipe do SONHE retirados na reorganização."), None)]},
    {"nome": "👑 ÁREA DO DONO", "acesso": {DONO: "rw"}, "canais": [
        ("🔒・canal-do-dono", "Só o dono. Sem restrições do bot.", None, None),
        ("🧰・notas-do-dono", "Anotações e rascunhos do dono (vieram do antigo Quarto do KOPE).", None, None),
        ("📦・arquivo-do-dono", "Cópia do antigo canal tralhas-do-adm. Somente para consulta do dono.", None, None)]},
]
ORDEM = ["RECEPCAO", "CENTRAL ANUBIS", "COMUNIDADE", "VOZ", "TIQUETES", "TIQUETES VULPUS", "TIQUETES SONHE", "CORTES E JUSTICA", "ECOSSISTEMA DE PARCERIAS",
         "GESTAO DOS PROJETOS", "ADMINISTRACAO VULPUS", "ADMINISTRACAO SONHE", "EQUIPE", "ARQUIVO INSTITUCIONAL", "AREA DO DONO"]


def permissoes(modo: str) -> discord.PermissionOverwrite:
    if modo == "r":
        return discord.PermissionOverwrite(view_channel=True, send_messages=False, add_reactions=False, create_public_threads=False, create_private_threads=False, read_message_history=True)
    return discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)


def overwrites(guild: discord.Guild, acesso: dict[str, str], extras: dict[str, str] | None = None) -> dict:
    ow: dict = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    for nome, modo in {**acesso, **(extras or {})}.items():
        papel = next((r for r in guild.roles if r.name == nome), None)
        if papel is None:
            raise SystemExit(f"cargo '{nome}' não existe no servidor")
        ow[papel] = permissoes(modo)
    if guild.me is not None:
        ow[guild.me] = discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True, attach_files=True, read_message_history=True)
    return ow


def achar(itens, nome: str):
    n = normalizar_nome(nome)
    return next((i for i in itens if normalizar_nome(i.name) == n), None)


async def executar(token: str, guild_id: int, aplicar: bool) -> int:
    cliente = discord.Client(intents=discord.Intents(guilds=True))
    pronto = asyncio.Event()

    @cliente.event
    async def on_ready() -> None:
        pronto.set()

    await cliente.login(token.strip())
    tarefa = asyncio.create_task(cliente.connect(reconnect=False))
    await asyncio.wait_for(pronto.wait(), 60)
    g = cliente.get_guild(guild_id)
    if g is None:
        print("servidor não encontrado")
        return 1
    log: list[str] = []
    for spec in ESTRUTURA:
        cat = achar(g.categories, spec["nome"]) or (achar(g.categories, spec["renomear_de"]) if spec.get("renomear_de") else None)
        if cat is None:
            log.append(f"criar categoria {spec['nome']}")
            if aplicar:
                cat = await g.create_category(spec["nome"], overwrites=overwrites(g, spec["acesso"]), reason="Matriz: reestruturação")
        elif cat.name != spec["nome"]:
            log.append(f"renomear categoria {cat.name} -> {spec['nome']}")
            if aplicar:
                await cat.edit(name=spec["nome"], reason="Matriz: reestruturação")
        for nome, topico, msg, extras in spec["canais"]:
            existente = achar(g.text_channels, nome)
            if existente is not None:
                log.append(f"já existe {nome}")
                continue
            log.append(f"criar canal {nome}")
            if not aplicar or cat is None:
                continue
            ow = overwrites(g, spec["acesso"], extras) if spec["acesso"] else None
            canal = await g.create_text_channel(nome, category=cat, topic=topico, **({"overwrites": ow} if ow else {}), reason="Matriz: reestruturação")
            if msg:
                await canal.send(embed=discord.Embed(title=msg[0], description=msg[1], color=COR))
            await asyncio.sleep(0.5)
    if aplicar:
        g = cliente.get_guild(guild_id)
        for i, chave in enumerate(ORDEM):
            cat = next((c for c in g.categories if normalizar_nome(c.name) == chave or normalizar_nome(c.name).replace(" E ", " ") == chave), None)
            if cat is not None and cat.position != i:
                await cat.edit(position=i, reason="Matriz: ordem das categorias")
                await asyncio.sleep(0.4)
    print(("APLICADO" if aplicar else "SIMULAÇÃO (nada foi alterado)") + f": {sum(1 for x in log if x.startswith(('criar', 'renomear')))} mudanças")
    for x in log:
        print(" -", x)
    await cliente.close()
    tarefa.cancel()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--guild", type=int, required=True)
    ap.add_argument("--aplicar", action="store_true")
    a = ap.parse_args()
    token = os.environ.get("DISCORD_TOKEN", "")
    if not token:
        print("defina DISCORD_TOKEN")
        return 2
    return asyncio.run(executar(token, a.guild, a.aplicar))


if __name__ == "__main__":
    sys.exit(main())
