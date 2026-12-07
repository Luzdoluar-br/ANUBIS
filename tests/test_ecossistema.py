"""Farol da Solaris: estados dos projetos, alertas só em mudança e mensagem de status que se edita sozinha."""
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from nucleo.banco import Banco
from tests.fabrica import com_banco

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
from cogs import ecossistema as eco  # noqa: E402


def test_calcular_estados_marca_quem_nunca_deu_sinal_e_quem_sumiu():
    agora = 10_000
    vistos = {"vulpus": {"ultimo_visto": agora - 30, "versao": "1.43.0"}, "istar": {"ultimo_visto": agora - 300, "versao": "0.1.0"}, "pctc": {"ultimo_visto": agora - 900, "versao": "0.1.0"}}
    e = eco.calcular_estados(["vulpus", "istar", "pctc", "sonhe"], vistos, agora)
    assert [e[p]["estado"] for p in ("vulpus", "istar", "pctc", "sonhe")] == ["online", "atrasado", "offline", "sem_sinal"]
    assert e["vulpus"]["versao"] == "1.43.0" and e["sonhe"]["versao"] == ""


def test_mudancas_ignora_primeira_leitura_e_so_acusa_quem_mudou():
    depois = {"vulpus": {"estado": "offline"}, "istar": {"estado": "online"}, "sonhe": {"estado": "online"}}
    assert eco.mudancas({"vulpus": "online", "istar": "online"}, depois) == [("vulpus", "online", "offline")]
    assert eco.mudancas({}, depois) == []


def test_embed_de_status_mostra_estado_sem_dado_de_comunidade():
    agora = time.time()
    estados = eco.calcular_estados(["vulpus", "sonhe"], {"vulpus": {"ultimo_visto": int(agora) - 5, "versao": "1.43.0"}}, agora)
    e = eco.montar_embed(estados, agora, 0xF5B942)
    assert "🟢" in e.description and "VULPUS · Kiza" in e.description and "⚪" in e.description and "v1.43.0" in e.description
    assert "Só estado de operação" in e.footer.text


def _cog(b: Banco, canal=None, estado_vistos=None):
    logs = SimpleNamespace(send=AsyncMock())
    canais = {10: logs}
    if canal is not None:
        canais[20] = canal
    bot = SimpleNamespace(
        banco=b, cfg=SimpleNamespace(segredos_projetos={"vulpus": "s", "istar": "s", "sonhe": "s"}),
        personalidade=SimpleNamespace(atual=SimpleNamespace(cor=0x123456)),
        get_channel=lambda i: canais.get(i),
    )
    cog = eco.Ecossistema.__new__(eco.Ecossistema)
    cog.bot, cog._ultimo_edit = bot, 0.0
    return cog, logs


async def _heartbeat(b: Banco, projeto: str, quando: float, versao="1.0"):
    await b.executar("INSERT OR REPLACE INTO ponte_projetos (projeto, versao, ping_ms, uptime_s, ultimo_visto) VALUES (?, ?, 0, 0, ?)", (projeto, versao, int(quando)))


def test_ciclo_primeira_vez_nao_alerta_e_depois_avisa_so_a_mudanca():
    async def corpo(b: Banco):
        await b.set_config("canal_logs", 10)
        cog, logs = _cog(b)
        agora = time.time()
        await _heartbeat(b, "vulpus", agora - 10)
        await cog._ciclo()
        assert not logs.send.await_count, "primeira leitura só registra"
        assert json.loads(await b.get_config("ecossistema_estados"))["vulpus"] == "online"
        await cog._ciclo()
        assert not logs.send.await_count, "sem mudança, sem alerta"
        await _heartbeat(b, "vulpus", agora - 1000)  # sumiu
        await cog._ciclo()
        assert logs.send.await_count == 1 and "fora do ar" in logs.send.await_args.kwargs["embed"].title
        await cog._ciclo()
        assert logs.send.await_count == 1, "o mesmo estado não repete o alerta"

    com_banco(corpo)


def test_evento_grave_novo_vai_para_a_equipe_e_o_antigo_nao():
    async def corpo(b: Banco):
        await b.set_config("canal_logs", 10)
        await b.executar("INSERT INTO ponte_eventos (ts, projeto, tipo, codigo, detalhe) VALUES (1, 'istar', 'erro_grave', 'velho', '')")
        cog, logs = _cog(b)
        await cog._eventos_novos()  # marca o ponto: histórico antigo não gera alerta
        assert not logs.send.await_count
        await b.executar("INSERT INTO ponte_eventos (ts, projeto, tipo, codigo, detalhe) VALUES (2, 'istar', 'bot_online', 'pronto', '')")
        await b.executar("INSERT INTO ponte_eventos (ts, projeto, tipo, codigo, detalhe) VALUES (3, 'istar', 'erro_grave', 'inicio', '2 problemas')")
        await cog._eventos_novos()
        assert logs.send.await_count == 1
        embed = logs.send.await_args.kwargs["embed"]
        assert "ISTAR · Lua" in embed.title and "erro_grave" in embed.title and "inicio" in embed.description
        await cog._eventos_novos()
        assert logs.send.await_count == 1

    com_banco(corpo)


def _canal_status():
    c = MagicMock(spec=discord.TextChannel)
    c.id = 20
    c.send = AsyncMock(return_value=SimpleNamespace(id=555))
    c.get_partial_message = MagicMock(return_value=SimpleNamespace(edit=AsyncMock()))
    return c


def test_status_posta_uma_vez_e_depois_edita_a_mesma_mensagem():
    async def corpo(b: Banco):
        await b.set_config("canal_status", 20)
        canal = _canal_status()
        cog, _ = _cog(b, canal)
        estados = eco.calcular_estados(["vulpus"], {}, time.time())
        await cog._atualizar_mensagem(estados)
        assert canal.send.await_count == 1 and await b.get_config_int("ecossistema_msg_status") == 555
        await cog._atualizar_mensagem(estados)
        assert canal.send.await_count == 1 and canal.get_partial_message.return_value.edit.await_count == 1

    com_banco(corpo)


def test_status_reposta_se_a_equipe_apagou_a_mensagem():
    async def corpo(b: Banco):
        await b.set_config("canal_status", 20)
        await b.set_config("ecossistema_msg_status", 999)
        canal = _canal_status()
        canal.get_partial_message.return_value.edit = AsyncMock(side_effect=discord.NotFound(SimpleNamespace(status=404, reason="x"), "gone"))
        cog, _ = _cog(b, canal)
        await cog._atualizar_mensagem(eco.calcular_estados(["vulpus"], {}, time.time()))
        assert canal.send.await_count == 1 and await b.get_config_int("ecossistema_msg_status") == 555

    com_banco(corpo)


def test_sem_canal_de_status_nao_quebra():
    async def corpo(b: Banco):
        cog, _ = _cog(b)
        await cog._atualizar_mensagem({})  # nenhum canal configurado
        await cog._ciclo()

    com_banco(corpo)


def test_comando_de_eventos_exige_moderador():
    cog = eco.Ecossistema.__new__(eco.Ecossistema)
    assert cog.eventos.checks


def test_status_com_banco_novo_reaproveita_o_painel_que_ja_esta_no_canal():
    async def corpo(b: Banco):
        await b.set_config("canal_status", 20)
        canal = _canal_status()
        cog, _ = _cog(b, canal)
        eu = 4242
        cog.bot.user = SimpleNamespace(id=eu)
        antiga = SimpleNamespace(id=777, author=SimpleNamespace(id=eu), embeds=[SimpleNamespace(title="🔆 Status dos projetos")], edit=AsyncMock())
        outra = SimpleNamespace(id=888, author=SimpleNamespace(id=eu + 1), embeds=[SimpleNamespace(title="🔆 Status dos projetos")], edit=AsyncMock())

        async def historia(limit=30):
            for m in (outra, antiga):
                yield m

        canal.history = historia
        await cog._atualizar_mensagem(eco.calcular_estados(["vulpus"], {}, time.time()))
        assert canal.send.await_count == 0 and antiga.edit.await_count == 1 and not outra.edit.await_count
        assert await b.get_config_int("ecossistema_msg_status") == 777  # lembra do id: da próxima vez nem procura

    com_banco(corpo)



def _mural(historico=()):
    c = MagicMock(spec=discord.TextChannel)
    c.name = "🖼️・mural"
    c.send = AsyncMock()

    async def _hist(limit=50):
        for m in historico:
            yield m
    c.history = _hist
    return c


def test_novidade_de_projeto_vira_post_no_mural_e_nao_repete():
    async def corpo(b: Banco):
        mural = _mural()
        cog, _ = _cog(b)
        cog.bot.get_all_channels = lambda: [mural]
        await cog._postar_novidade("vulpus", "VULPUS v1.46.0", "Painel do mural no ar")
        assert mural.send.await_count == 1
        e = mural.send.await_args.kwargs["embed"]
        assert e.title == "🆕 VULPUS v1.46.0" and "mural" in e.description
        # o projeto reenvia a cada reinício: se o título já está no histórico, não posta de novo
        ja = SimpleNamespace(embeds=[SimpleNamespace(title="🆕 VULPUS v1.46.0")])
        mural2 = _mural([ja])
        cog.bot.get_all_channels = lambda: [mural2]
        await cog._postar_novidade("vulpus", "VULPUS v1.46.0", "Painel do mural no ar")
        assert mural2.send.await_count == 0

    com_banco(corpo)


def test_novidade_sem_canal_mural_nao_quebra():
    async def corpo(b: Banco):
        cog, _ = _cog(b)
        cog.bot.get_all_channels = lambda: []
        await cog._postar_novidade("vulpus", "x", "y")

    com_banco(corpo)


def test_ponte_aceita_o_tipo_novidade():
    from nucleo.ponte import validar_corpo
    assert validar_corpo("evento", {"tipo": "novidade", "codigo": "VULPUS v1.46.0", "detalhe": "Algo novo"}) is not None
    assert validar_corpo("evento", {"tipo": "novidade", "codigo": "x", "detalhe": "veja https://x.com"}) is None


def test_painel_do_mural_desce_para_o_fim_depois_de_uma_novidade():
    async def corpo(b: Banco):
        meu = 4242
        botao = SimpleNamespace(url="https://site/ecossistema/", label="Ver o sistema orbital", emoji=None)
        painel = MagicMock()
        painel.author = SimpleNamespace(id=meu)
        painel.embeds = [discord.Embed(title="🖼️ Mural da rede", description="texto")]
        painel.components = [SimpleNamespace(children=[botao])]
        painel.delete = AsyncMock()
        outra = SimpleNamespace(author=SimpleNamespace(id=meu), embeds=[SimpleNamespace(title="🆕 VULPUS v1.46.0", to_dict=lambda: {})])
        mural = _mural([outra, painel])  # o painel ficou para trás da novidade
        cog, _ = _cog(b)
        cog.bot.user = SimpleNamespace(id=meu)
        assert await cog._descer_painel(mural, so_se_preciso=True) is True
        enviado = mural.send.await_args.kwargs
        assert enviado["embeds"][0].title == "🖼️ Mural da rede" and len(enviado["view"].children) == 1
        painel.delete.assert_awaited_once()
        # já é a última mensagem: não mexe
        mural2 = _mural([painel])
        painel.delete.reset_mock()
        assert await cog._descer_painel(mural2, so_se_preciso=True) is False
        assert mural2.send.await_count == 0 and painel.delete.await_count == 0

    com_banco(corpo)
