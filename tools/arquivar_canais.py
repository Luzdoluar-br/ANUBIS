"""Arquiva (SOMENTE LEITURA no Discord) o conteúdo de categorias/canais antes de qualquer exclusão.

Para cada canal de texto, fórum e thread: grava as mensagens (autor, data, texto, embeds, anexos, reações) em .jsonl + .md legível
e baixa os anexos. Nada é alterado no servidor. O token vem de DISCORD_TOKEN (nunca de argumento) e nunca é impresso nem gravado.
A saída vai para uma pasta FORA dos repositórios, porque o conteúdo é privado (provas, denúncias, registros).

    DISCORD_TOKEN=... python tools/arquivar_canais.py --guild 123 --categorias "CORTES" "ADMINISTRAÇÃO" --canais 456 --saida pasta
    (--categorias aceita o nome normalizado, sem emoji/acento; --canais aceita ids de canais soltos)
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
sys.path.insert(0, str(RAIZ))

import aiohttp  # noqa: E402
import discord  # noqa: E402

from nucleo.estrutura import normalizar_nome  # noqa: E402


def slug(nome: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", normalizar_nome(nome) or "canal")[:40]


async def baixar(sessao: aiohttp.ClientSession, url: str, destino: Path) -> bool:
    try:
        async with sessao.get(url) as r:
            if r.status != 200:
                return False
            destino.write_bytes(await r.read())
            return True
    except Exception:
        return False


async def arquivar_historico(canal, pasta: Path, sessao: aiohttp.ClientSession) -> dict:
    pasta.mkdir(parents=True, exist_ok=True)
    linhas, md = [], [f"# {canal.name}  (id {canal.id})\n"]
    anexos_ok = anexos_falha = 0
    async for m in canal.history(limit=None, oldest_first=True):
        anexos = []
        for a in m.attachments:
            nome = f"{m.id}_{re.sub(r'[^A-Za-z0-9._-]+', '_', a.filename)[:80]}"
            (pasta / "anexos").mkdir(exist_ok=True)
            ok = await baixar(sessao, a.url, pasta / "anexos" / nome)
            anexos_ok += ok
            anexos_falha += not ok
            anexos.append({"arquivo": nome if ok else None, "nome": a.filename, "url": a.url, "tipo": a.content_type, "tamanho": a.size})
        reg = {"id": m.id, "autor": str(m.author), "autor_id": m.author.id, "bot": m.author.bot, "quando": m.created_at.isoformat(),
               "editada": m.edited_at.isoformat() if m.edited_at else None, "fixada": m.pinned, "tipo": str(m.type),
               "texto": m.content, "embeds": [e.to_dict() for e in m.embeds], "anexos": anexos,
               "reacoes": [{"emoji": str(r.emoji), "n": r.count} for r in m.reactions], "responde": m.reference.message_id if m.reference else None}
        linhas.append(json.dumps(reg, ensure_ascii=False))
        extra = "".join(f"\n    [embed] {e.title or ''} {e.description or ''}".rstrip() for e in m.embeds)
        extra += "".join(f"\n    [anexo] {x['nome']}" for x in anexos)
        md.append(f"**{m.created_at:%d/%m/%Y %H:%M} · {m.author}**: {m.content}{extra}\n")
    (pasta / "mensagens.jsonl").write_text("\n".join(linhas), encoding="utf-8")
    (pasta / "mensagens.md").write_text("\n".join(md), encoding="utf-8")
    return {"mensagens": len(linhas), "anexos_baixados": anexos_ok, "anexos_falhos": anexos_falha}


async def executar(token: str, guild_id: int, categorias: list[str], canais_ids: list[int], saida: Path) -> int:
    cliente = discord.Client(intents=discord.Intents(guilds=True, messages=True, message_content=True))
    pronto = asyncio.Event()
    resultado = {"erro": None}

    @cliente.event
    async def on_ready():
        pronto.set()

    async def trabalho():
        await cliente.login(token)
        await cliente.connect(reconnect=False)

    tarefa = asyncio.create_task(trabalho())
    try:
        await asyncio.wait_for(pronto.wait(), 60)
    except asyncio.TimeoutError:
        print("Não conectou em 60 s")
        return 1
    guild = cliente.get_guild(guild_id)
    if not guild:
        print("O bot não está nesse servidor")
        await cliente.close()
        return 1
    alvo = {normalizar_nome(c) for c in categorias}
    escolhidos = []
    for c in guild.channels:
        if isinstance(c, (discord.TextChannel, discord.ForumChannel)) and (c.id in canais_ids or (c.category and normalizar_nome(c.category.name) in alvo)):
            escolhidos.append(c)
    saida.mkdir(parents=True, exist_ok=True)
    indice = []
    async with aiohttp.ClientSession() as sessao:
        for c in escolhidos:
            base = saida / (slug(c.category.name) if c.category else "sem_categoria") / f"{slug(c.name)}_{c.id}"
            info = {"canal": c.name, "id": c.id, "categoria": c.category.name if c.category else None, "tipo": str(c.type)}
            try:
                if isinstance(c, discord.TextChannel):
                    info.update(await arquivar_historico(c, base, sessao))
                threads = list(c.threads)
                try:
                    async for t in c.archived_threads(limit=None):
                        threads.append(t)
                except Exception:
                    pass
                info["threads"] = []
                for t in threads:
                    try:
                        r = await arquivar_historico(t, base / f"thread_{t.id}", sessao)
                        info["threads"].append({"nome": t.name, "id": t.id, **r})
                    except Exception as e:  # noqa: BLE001
                        info["threads"].append({"nome": t.name, "id": t.id, "erro": type(e).__name__})
            except Exception as e:  # noqa: BLE001
                info["erro"] = f"{type(e).__name__}: {str(e)[:120]}"
            indice.append(info)
            print(f"{c.name}: {info.get('mensagens', '-')} msgs, {len(info.get('threads', []))} threads {info.get('erro', '')}")
    (saida / "INDICE.json").write_text(json.dumps({"guild": guild_id, "quando": datetime.now().isoformat(), "canais": indice}, ensure_ascii=False, indent=1), encoding="utf-8")
    await cliente.close()
    tarefa.cancel()
    return 0 if not any("erro" in i for i in indice) else 2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--guild", type=int, required=True)
    ap.add_argument("--categorias", nargs="*", default=[])
    ap.add_argument("--canais", nargs="*", type=int, default=[])
    ap.add_argument("--saida", required=True)
    a = ap.parse_args()
    token = os.environ.get("DISCORD_TOKEN", "")
    if not token:
        print("Defina DISCORD_TOKEN no ambiente")
        return 1
    return asyncio.run(executar(token, a.guild, a.categorias, a.canais, Path(a.saida)))


if __name__ == "__main__":
    sys.exit(main())
