"""Suporte da comunidade: tíquetes (canal privado), sugestões e denúncias. Botões persistentes (sobrevivem a reinício)."""
from __future__ import annotations

import io
import logging
import time
from collections import defaultdict, deque

import discord
from discord import app_commands
from discord.ext import commands, tasks

from . import util
from .banco import agora
from .util import NIVEL_MODERADOR, SEM_MENCOES, enviar_log, exigir_nivel, responder

log = logging.getLogger("anubis.suporte")

DENUNCIAS_POR_HORA = 3
SUGESTOES_POR_HORA = 5
TIQUETES_ABERTOS_MAX = 1
SLA_PADRAO_MIN = 60  # tíquete sem ninguém da equipe há tanto tempo recebe um lembrete (config `tiquete_sla_min` muda)


def estourou_limite(tempos: deque, agora_s: float, maximo: int, janela_s: float = 3600) -> bool:
    """True se a pessoa já usou `maximo` vezes na janela. Registra o uso quando ainda cabe."""
    while tempos and agora_s - tempos[0] > janela_s:
        tempos.popleft()
    if len(tempos) >= maximo:
        return True
    tempos.append(agora_s)
    return False


def _cog(inter: discord.Interaction) -> "Suporte":
    return inter.client.get_cog("Suporte")  # type: ignore[return-value]


# ---------------------------------------------------------------------------------------------------- botões persistentes
class BotaoAbrirTiquete(discord.ui.DynamicItem[discord.ui.Button], template=r"anubis:tiquete:abrir"):
    def __init__(self) -> None:
        super().__init__(discord.ui.Button(label="Abrir tíquete", style=discord.ButtonStyle.primary, custom_id="anubis:tiquete:abrir", emoji="🎫"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):  # noqa: ANN001
        return cls()

    async def callback(self, interaction: discord.Interaction) -> None:
        """Sem comunidades configuradas (projeto comum): abre direto o formulário. Com várias (Central da Anúbis): primeiro escolhe o servidor."""
        comunidades = _cog(interaction).comunidades()
        if not comunidades:
            return await interaction.response.send_modal(ModalTiquete())
        if len(comunidades) == 1:
            return await interaction.response.send_modal(ModalTiquete(comunidades[0]["chave"], comunidades[0]["nome"]))
        await interaction.response.send_message("Para qual comunidade é o atendimento?", view=SeletorComunidade(comunidades), ephemeral=True)


class SeletorComunidade(discord.ui.View):
    """Menu efêmero (some sozinho): a pessoa escolhe a comunidade e o formulário abre já com ela."""

    def __init__(self, comunidades: list[dict]) -> None:
        super().__init__(timeout=120)
        self._por_chave = {c["chave"]: c for c in comunidades}
        opcoes = [discord.SelectOption(label=c["nome"], value=c["chave"], emoji=c.get("emoji") or None, description=(c.get("descricao") or "")[:100] or None) for c in comunidades[:25]]
        menu = discord.ui.Select(placeholder="Escolha a comunidade…", options=opcoes, min_values=1, max_values=1)
        menu.callback = self._escolheu  # type: ignore[method-assign]
        self.add_item(menu)

    async def _escolheu(self, interaction: discord.Interaction) -> None:
        chave = interaction.data["values"][0]  # type: ignore[index]
        c = self._por_chave.get(chave)
        if c is None:
            return await responder(interaction, "Essa opção não existe mais. Abra o painel de novo.")
        await interaction.response.send_modal(ModalTiquete(c["chave"], c["nome"]))


class BotaoFecharTiquete(discord.ui.DynamicItem[discord.ui.Button], template=r"anubis:tiquete:fechar:(?P<id>[0-9]+)"):
    def __init__(self, tid: int) -> None:
        super().__init__(discord.ui.Button(label="Fechar tíquete", style=discord.ButtonStyle.danger, custom_id=f"anubis:tiquete:fechar:{tid}", emoji="🔒"))
        self.tid = tid

    @classmethod
    async def from_custom_id(cls, interaction, item, match):  # noqa: ANN001
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await _cog(interaction).pedir_fechamento(interaction, self.tid)


class BotaoAssumirTiquete(discord.ui.DynamicItem[discord.ui.Button], template=r"anubis:tiquete:assumir:(?P<id>[0-9]+)"):
    def __init__(self, tid: int) -> None:
        super().__init__(discord.ui.Button(label="Assumir", style=discord.ButtonStyle.success, custom_id=f"anubis:tiquete:assumir:{tid}", emoji="🙋"))
        self.tid = tid

    @classmethod
    async def from_custom_id(cls, interaction, item, match):  # noqa: ANN001
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await _cog(interaction).assumir_tiquete(interaction, self.tid)


class ConfirmarFechamento(discord.ui.View):
    """Pergunta antes de fechar (só quem clicou responde); fechar tranca o canal e guarda a transcrição."""

    def __init__(self, cog: "Suporte", tid: int, quem_id: int) -> None:
        super().__init__(timeout=60)
        self.cog, self.tid, self.quem_id = cog, tid, quem_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.quem_id:
            await interaction.response.send_message("Só quem pediu pode confirmar.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Sim, fechar", style=discord.ButtonStyle.danger, emoji="🔒")
    async def sim(self, interaction: discord.Interaction, botao: discord.ui.Button) -> None:
        await interaction.response.edit_message(content="🔒 Fechando…", view=None)
        await self.cog.fechar_tiquete(interaction, self.tid)

    @discord.ui.button(label="Não", style=discord.ButtonStyle.secondary)
    async def nao(self, interaction: discord.Interaction, botao: discord.ui.Button) -> None:
        await interaction.response.edit_message(content="Certo, o tíquete continua aberto.", view=None)


class BotaoDenuncia(discord.ui.DynamicItem[discord.ui.Button], template=r"anubis:den:(?P<acao>assumir|arquivar):(?P<id>[0-9]+)"):
    def __init__(self, acao: str, did: int) -> None:
        rotulo, estilo = ("Assumir", discord.ButtonStyle.primary) if acao == "assumir" else ("Arquivar", discord.ButtonStyle.secondary)
        super().__init__(discord.ui.Button(label=rotulo, style=estilo, custom_id=f"anubis:den:{acao}:{did}"))
        self.acao, self.did = acao, did

    @classmethod
    async def from_custom_id(cls, interaction, item, match):  # noqa: ANN001
        return cls(match["acao"], int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await _cog(interaction).atualizar_denuncia(interaction, self.did, self.acao)


class ModalTiquete(discord.ui.Modal, title="Abrir tíquete"):
    assunto = discord.ui.TextInput(label="Sobre o que é?", placeholder="Resuma em uma frase", min_length=3, max_length=100)
    detalhes = discord.ui.TextInput(label="Conte mais", style=discord.TextStyle.paragraph, required=False, max_length=800)

    def __init__(self, comunidade: str | None = None, nome_comunidade: str | None = None) -> None:
        super().__init__()
        self.comunidade = comunidade
        if nome_comunidade:
            self.title = f"Tíquete · {nome_comunidade}"[:45]

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await _cog(interaction).criar_tiquete(interaction, str(self.assunto), str(self.detalhes), self.comunidade)


# ---------------------------------------------------------------------------------------------------- cog
class Suporte(commands.Cog):
    def __init__(self, bot) -> None:
        self.bot = bot
        self._den: dict[int, deque] = defaultdict(deque)
        self._sug: dict[int, deque] = defaultdict(deque)

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(BotaoAbrirTiquete, BotaoFecharTiquete, BotaoAssumirTiquete, BotaoDenuncia)
        self.checar_sla.start()

    async def cog_unload(self) -> None:
        self.checar_sla.cancel()

    def comunidades(self) -> list[dict]:
        """Comunidades que recebem tíquetes neste bot (`tiquetes_comunidades` no projeto.json). Vazio = atendimento comum, sem seletor."""
        brutas = getattr(self.bot, "meta", {}).get("tiquetes_comunidades", [])
        return [c for c in brutas if isinstance(c, dict) and c.get("chave") and c.get("nome")]

    async def _cargos_da_equipe(self, guild: discord.Guild, comunidade: str | None = None) -> list[discord.Role]:
        saida = []
        chaves = ["dono", "guardiao", "moderador"] + ([f"eq_{comunidade}"] if comunidade else [])  # eq_<comunidade>: equipe daquela comunidade
        for chave in chaves:
            rid = await self.bot.banco.get_config_int(f"cargo_{chave}")
            if rid and (r := guild.get_role(rid)):
                saida.append(r)
        return saida

    # ------------------------------------------------------------------ tíquetes
    tiquete = app_commands.Group(name="tiquete", description="Atendimento privado com a equipe", guild_only=True)

    @tiquete.command(name="painel", description="Publica neste canal o botão para abrir tíquetes")
    @exigir_nivel(NIVEL_MODERADOR)
    async def painel(self, inter: discord.Interaction) -> None:
        pers = self.bot.personalidade.atual
        if self.comunidades():
            texto = "Precisa falar com a equipe de uma comunidade da rede? Toque no botão, escolha o servidor e conte o que houve. Só você e a equipe daquela comunidade veem o canal que será criado."
        else:
            texto = "Precisa falar com a equipe em particular? Toque no botão. Só você e a equipe veem o canal que será criado."
        embed = discord.Embed(title="🎫 Atendimento", description=texto, colour=pers.cor)
        view = discord.ui.View(timeout=None)
        view.add_item(BotaoAbrirTiquete())
        await inter.channel.send(embed=embed, view=view, allowed_mentions=SEM_MENCOES)  # type: ignore[union-attr]
        await self.bot.banco.auditar("tiquete:painel", inter.user.id, getattr(inter.channel, "id", ""), "ok")
        await responder(inter, "Painel publicado.")

    async def criar_tiquete(self, inter: discord.Interaction, assunto: str, detalhes: str, comunidade: str | None = None) -> None:
        guild, membro = inter.guild, inter.user
        if guild is None or not isinstance(membro, discord.Member):
            return await responder(inter, "Isso só funciona dentro do servidor.")
        abertos = await self.bot.banco.todos("SELECT canal_id FROM tiquetes WHERE usuario_id = ? AND estado = 'aberto'", (str(membro.id),))
        vivos = [r for r in abertos if guild.get_channel(int(r["canal_id"]))]
        if len(vivos) >= TIQUETES_ABERTOS_MAX:
            return await responder(inter, f"Você já tem um tíquete aberto: <#{vivos[0]['canal_id']}>.")
        if comunidade and comunidade not in {c["chave"] for c in self.comunidades()}:
            return await responder(inter, "Essa comunidade não recebe tíquetes por aqui. Abra o painel de novo.")
        categoria_id = (await self.bot.banco.get_config_int(f"categoria_tiquetes_{comunidade}") if comunidade else None) or await self.bot.banco.get_config_int("categoria_tiquetes")
        categoria = guild.get_channel(categoria_id) if categoria_id else None
        equipe = await self._cargos_da_equipe(guild, comunidade)
        # quem abriu não cria nem escreve em tópicos; a equipe tem "gerenciar tópicos", que é o que deixa ver o chat interno (tópico privado) sem entrar nele
        ow: dict = {guild.default_role: discord.PermissionOverwrite(view_channel=False), membro: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, attach_files=True, read_message_history=True, create_public_threads=False, create_private_threads=False, send_messages_in_threads=False)}
        for r in equipe:
            ow[r] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_messages=True, manage_threads=True, send_messages_in_threads=True)
        if guild.me is not None:
            ow[guild.me] = discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True, read_message_history=True, manage_channels=True,
                                                       manage_threads=True, create_private_threads=True, send_messages_in_threads=True)
        try:
            canal = await guild.create_text_channel(f"tiquete-{membro.name}"[:90], category=categoria if isinstance(categoria, discord.CategoryChannel) else None, overwrites=ow,
                                                    topic=f"Tíquete de {membro.id}" + (f" · {comunidade}" if comunidade else ""), reason=f"Tíquete aberto por {membro}")
        except (discord.Forbidden, discord.HTTPException) as e:
            await self.bot.banco.auditar("tiquete:abrir", membro.id, "", "falha", type(e).__name__)
            return await responder(inter, util.explicar_erro_discord(e))
        tid = await self.bot.banco.executar("INSERT INTO tiquetes (canal_id, usuario_id, assunto, criado_em, comunidade) VALUES (?, ?, ?, ?, ?)",
                                            (str(canal.id), str(membro.id), assunto[:100], agora(), comunidade or ""))
        view = discord.ui.View(timeout=None)
        view.add_item(BotaoAssumirTiquete(tid))
        view.add_item(BotaoFecharTiquete(tid))
        nome_com = next((c["nome"] for c in self.comunidades() if c["chave"] == comunidade), None)
        embed = discord.Embed(title=f"Tíquete #{tid} · {assunto[:200]}", description=(detalhes or "Sem detalhes.")[:1500], colour=self.bot.personalidade.atual.cor)
        if nome_com:
            embed.set_footer(text=f"Comunidade: {nome_com}")
        await canal.send(f"{membro.mention}, a equipe já vai te responder.", embed=embed, view=view, allowed_mentions=discord.AllowedMentions(users=[membro]))
        interno = await self._criar_interno(canal, tid, membro, assunto, nome_com)
        await self.bot.banco.auditar("tiquete:abrir", membro.id, canal.id, "ok", f"#{tid}" + (f" · {comunidade}" if comunidade else ""))
        await enviar_log(self.bot, f"Tíquete #{tid} aberto" + (f" · {nome_com}" if nome_com else ""),
                         f"{membro.mention} · {assunto[:100]} · {canal.mention}" + (f" · 💬 chat interno: {interno.mention}" if interno is not None else ""), 0x3498DB)
        await responder(inter, f"Tíquete criado: {canal.mention}")

    async def _criar_interno(self, canal: discord.TextChannel, tid: int, membro: discord.Member, assunto: str, nome_com: str | None) -> discord.Thread | None:
        """Chat interno do tíquete: tópico PRIVADO dentro do canal, que só a equipe vê (quem abriu não vê nem é avisado). Desligue com `tiquete_interno` = 0.
        Nunca derruba a abertura do tíquete: se falhar, o tíquete segue sem o chat."""
        if await self.bot.banco.get_config("tiquete_interno", "1") == "0":
            return None
        try:
            topico = await canal.create_thread(name=f"interno-{tid}"[:90], type=discord.ChannelType.private_thread, invitable=False, auto_archive_duration=10080,
                                               reason=f"Chat interno do tíquete #{tid}")
            e = discord.Embed(title=f"💬 Chat interno · tíquete #{tid}", colour=0x95A5A6, description=(
                "Só a **equipe** vê esta conversa. **Quem abriu o tíquete não vê** e não é avisado. Use aqui para combinar e decidir; "
                f"o que for para a pessoa vai no canal do tíquete ({canal.mention}).\n\nAo fechar o tíquete este chat é arquivado e entra na transcrição."))
            e.add_field(name="Aberto por", value=membro.mention)
            e.add_field(name="Assunto", value=assunto[:200] or "—")
            if nome_com:
                e.add_field(name="Comunidade", value=nome_com)
            await topico.send(embed=e, allowed_mentions=SEM_MENCOES)
            await self.bot.banco.executar("UPDATE tiquetes SET interno_id = ? WHERE id = ?", (str(topico.id), tid))
            return topico
        except Exception:
            log.warning("não consegui criar o chat interno do tíquete %s", tid, exc_info=True)
            return None

    async def _topico_interno(self, linha: object) -> discord.Thread | None:
        """O tópico interno de um tíquete (None se não existe, foi apagado ou não dá para achar)."""
        bruto = str(linha["interno_id"] or "") if "interno_id" in linha.keys() else ""  # type: ignore[attr-defined]
        if not bruto.isdigit():
            return None
        achado = self.bot.get_channel(int(bruto))
        if achado is None:
            try:
                achado = await self.bot.fetch_channel(int(bruto))
            except discord.HTTPException:
                return None
        return achado if isinstance(achado, discord.Thread) else None

    async def _equipe_da_comunidade(self, membro: discord.abc.User, canal: object) -> bool:
        """A equipe de uma comunidade (cargo eq_<comunidade>) fecha os tíquetes DAQUELA comunidade (a comunidade vem do tópico do canal)."""
        topico = getattr(canal, "topic", None) or ""
        if " · " not in topico or not isinstance(membro, discord.Member):
            return False
        chave = topico.split(" · ", 1)[1].strip()
        rid = await self.bot.banco.get_config_int(f"cargo_eq_{chave}")
        return bool(rid) and any(r.id == rid for r in membro.roles)

    async def fechar_tiquete(self, inter: discord.Interaction, tid: int) -> None:
        linha = await self.bot.banco.um("SELECT * FROM tiquetes WHERE id = ?", (tid,))
        if linha is None or linha["estado"] != "aberto":
            return await responder(inter, "Esse tíquete já foi fechado.")
        membro = inter.user
        nivel = await util.nivel_do_membro(self.bot, membro) if isinstance(membro, discord.Member) else 0
        if nivel < NIVEL_MODERADOR and str(membro.id) != linha["usuario_id"] and not await self._equipe_da_comunidade(membro, inter.channel):
            await self.bot.banco.auditar("tiquete:fechar", membro.id, tid, "negado", "sem permissão")
            return await responder(inter, "Só quem abriu ou a equipe fecha o tíquete.")
        canal = inter.channel
        if not await self._guardar_transcricao(canal, linha, membro):
            return await responder(inter, "⚠️ Não consegui guardar a transcrição no canal de logs, então **mantive o tíquete aberto**. Confira minhas permissões lá e tente fechar de novo.")
        await self.bot.banco.executar("UPDATE tiquetes SET estado = 'fechado', fechado_em = ? WHERE id = ?", (agora(), tid))
        await self.bot.banco.auditar("tiquete:fechar", membro.id, tid, "ok")
        await responder(inter, "Tíquete fechado. O canal fica guardado para a equipe (nada é apagado).", ephemeral=False)
        if isinstance(canal, discord.TextChannel):
            try:  # tira a pessoa do canal e renomeia; a equipe apaga quando quiser
                dono = inter.guild.get_member(int(linha["usuario_id"])) if inter.guild else None
                if dono is not None:
                    await canal.set_permissions(dono, overwrite=None, reason="tíquete fechado")
                await canal.edit(name=f"fechado-{tid}", reason="tíquete fechado")
            except discord.HTTPException:
                log.warning("não consegui trancar o canal do tíquete %s", tid)
        topico = await self._topico_interno(linha)
        if topico is not None:
            try:
                await topico.edit(archived=True, locked=True, reason="tíquete fechado")
            except discord.HTTPException:
                log.warning("não consegui arquivar o chat interno do tíquete %s", tid)

    async def _pode_atender(self, membro: discord.abc.User, canal: object) -> bool:
        nivel = await util.nivel_do_membro(self.bot, membro) if isinstance(membro, discord.Member) else 0
        return nivel >= NIVEL_MODERADOR or await self._equipe_da_comunidade(membro, canal)

    async def assumir_tiquete(self, inter: discord.Interaction, tid: int) -> None:
        linha = await self.bot.banco.um("SELECT * FROM tiquetes WHERE id = ?", (tid,))
        if linha is None or linha["estado"] != "aberto":
            return await responder(inter, "Esse tíquete já foi fechado.")
        if not await self._pode_atender(inter.user, inter.channel):
            await self.bot.banco.auditar("tiquete:assumir", inter.user.id, tid, "negado", "sem permissão")
            return await responder(inter, "Só a equipe assume um tíquete.")
        await self.bot.banco.executar("UPDATE tiquetes SET assumido_por = ? WHERE id = ? AND estado = 'aberto' AND assumido_por = ''", (str(inter.user.id), tid))
        quem = (await self.bot.banco.um("SELECT assumido_por FROM tiquetes WHERE id = ?", (tid,)))["assumido_por"]
        if quem != str(inter.user.id):  # alguém assumiu um instante antes
            return await responder(inter, f"Esse tíquete já foi assumido por <@{quem}>.")
        await self.bot.banco.auditar("tiquete:assumir", inter.user.id, tid, "ok")
        await responder(inter, f"🙋 {inter.user.mention} assumiu este tíquete.", ephemeral=False)
        topico = await self._topico_interno(linha)
        if topico is not None:  # quem assume entra no chat interno (passa a ser avisado) e recebe o atalho, só para si
            try:
                await topico.add_user(inter.user)
                await responder(inter, f"💬 Chat interno do tíquete: {topico.mention}")
            except discord.HTTPException:
                log.warning("não consegui pôr %s no chat interno do tíquete %s", inter.user.id, tid)

    async def pedir_fechamento(self, inter: discord.Interaction, tid: int) -> None:
        linha = await self.bot.banco.um("SELECT * FROM tiquetes WHERE id = ?", (tid,))
        if linha is None or linha["estado"] != "aberto":
            return await responder(inter, "Esse tíquete já foi fechado.")
        if str(inter.user.id) != linha["usuario_id"] and not await self._pode_atender(inter.user, inter.channel):
            await self.bot.banco.auditar("tiquete:fechar", inter.user.id, tid, "negado", "sem permissão")
            return await responder(inter, "Só quem abriu ou a equipe fecha o tíquete.")
        await inter.response.send_message("Fechar este tíquete? A conversa fica guardada para a equipe.", view=ConfirmarFechamento(self, tid, inter.user.id), ephemeral=True)

    async def _guardar_transcricao(self, canal: object, linha: object, quem: discord.abc.User) -> bool:
        """Manda a conversa (texto) ao canal de logs. Sem canal de logs configurado não há onde guardar e o fechamento segue; se havia e falhou, não fecha."""
        canal_id = await self.bot.banco.get_config_int("canal_logs")
        destino = self.bot.get_channel(canal_id) if canal_id else None
        if destino is None or not isinstance(canal, discord.TextChannel):
            return True
        try:
            linhas = [f"Tíquete #{linha['id']} · canal #{canal.name} · aberto por {linha['usuario_id']} · assunto: {linha['assunto']}", "-" * 60]
            async for m in canal.history(limit=1000, oldest_first=True):
                texto = m.content or ("[embed]" if m.embeds else "")
                anexos = " ".join(a.url for a in m.attachments)
                linhas.append(f"[{m.created_at:%d/%m/%Y %H:%M}] {m.author} ({m.author.id}): {texto} {anexos}".rstrip())
            topico = await self._topico_interno(linha)
            if topico is not None:
                linhas += ["", "=" * 60, "CONVERSA INTERNA DA EQUIPE (a pessoa que abriu o tíquete não via)", "=" * 60]
                async for m in topico.history(limit=1000, oldest_first=True):
                    texto = m.content or ("[embed]" if m.embeds else "")
                    linhas.append(f"[{m.created_at:%d/%m/%Y %H:%M}] {m.author} ({m.author.id}): {texto}".rstrip())
            arquivo = discord.File(io.BytesIO("\n".join(linhas).encode("utf-8")), filename=f"tiquete-{linha['id']}.txt")
            e = discord.Embed(title=f"Transcrição do tíquete #{linha['id']}", colour=0x3498DB)
            e.add_field(name="Aberto por", value=f"<@{linha['usuario_id']}>")
            if linha["assumido_por"]:
                e.add_field(name="Atendido por", value=f"<@{linha['assumido_por']}>")
            if linha["comunidade"]:
                e.add_field(name="Comunidade", value=str(linha["comunidade"]))
            e.add_field(name="Fechado por", value=quem.mention)
            await destino.send(embed=e, file=arquivo, allowed_mentions=SEM_MENCOES)
            return True
        except Exception:
            log.exception("falha ao guardar a transcrição do tíquete %s", linha["id"])
            return False

    @tasks.loop(minutes=10)
    async def checar_sla(self) -> None:
        """Tíquete aberto e sem ninguém da equipe que assumiu: lembra a equipe daquela comunidade, uma vez só."""
        try:
            minutos = await self.bot.banco.get_config_int("tiquete_sla_min") or SLA_PADRAO_MIN
            pendentes = await self.bot.banco.todos("SELECT * FROM tiquetes WHERE estado = 'aberto' AND assumido_por = '' AND lembrado = 0 AND criado_em <= ?", (agora() - minutos * 60,))
            for t in pendentes:
                canal = self.bot.get_channel(int(t["canal_id"]))
                if canal is None:
                    await self.bot.banco.executar("UPDATE tiquetes SET estado = 'fechado', fechado_em = ? WHERE id = ?", (agora(), t["id"]))
                    continue
                equipe = await self._cargos_da_equipe(canal.guild, t["comunidade"] or None)
                try:
                    await canal.send(f"⏰ Este tíquete espera há mais de {minutos} min. {' '.join(r.mention for r in equipe) or 'Equipe'}, alguém pode assumir?",
                                     allowed_mentions=discord.AllowedMentions(roles=equipe))
                except discord.HTTPException:
                    log.warning("não consegui lembrar do tíquete %s", t["id"])
                await self.bot.banco.executar("UPDATE tiquetes SET lembrado = 1 WHERE id = ?", (t["id"],))
        except Exception:
            log.exception("erro no lembrete de espera dos tíquetes")

    @checar_sla.before_loop
    async def _antes_do_sla(self) -> None:
        await self.bot.wait_until_ready()

    # ------------------------------------------------------------------ sugestões
    @app_commands.command(name="sugerir", description="Envia uma sugestão para a comunidade votar")
    @app_commands.describe(texto="Sua ideia")
    @app_commands.guild_only()
    async def sugerir(self, inter: discord.Interaction, texto: app_commands.Range[str, 10, 900]) -> None:
        if estourou_limite(self._sug[inter.user.id], time.monotonic(), SUGESTOES_POR_HORA):
            return await responder(inter, f"Calma: no máximo {SUGESTOES_POR_HORA} sugestões por hora.")
        canal_id = await self.bot.banco.get_config_int("canal_sugestoes")
        canal = inter.guild.get_channel(canal_id) if inter.guild and canal_id else None
        if not isinstance(canal, discord.TextChannel):
            return await responder(inter, "O canal de sugestões ainda não foi configurado.")
        sid = await self.bot.banco.executar("INSERT INTO sugestoes (usuario_id, texto, criado_em) VALUES (?, ?, ?)", (str(inter.user.id), texto, agora()))
        embed = discord.Embed(title=f"💡 Sugestão #{sid}", description=texto, colour=self.bot.personalidade.atual.cor)
        embed.set_footer(text=f"de {inter.user.display_name} · aberta")
        try:
            msg = await canal.send(embed=embed, allowed_mentions=SEM_MENCOES)
            for emoji in ("👍", "👎"):
                await msg.add_reaction(emoji)
        except discord.HTTPException as e:
            await self.bot.banco.auditar("sugerir", inter.user.id, sid, "falha", type(e).__name__)
            return await responder(inter, util.explicar_erro_discord(e))
        await self.bot.banco.executar("UPDATE sugestoes SET mensagem_id = ? WHERE id = ?", (str(msg.id), sid))
        await self.bot.banco.auditar("sugerir", inter.user.id, sid, "ok")
        await responder(inter, f"Sugestão #{sid} publicada em {canal.mention}.")

    @app_commands.command(name="sugestao-decidir", description="Marca uma sugestão como aprovada, recusada ou feita")
    @app_commands.choices(estado=[app_commands.Choice(name="aprovada", value="aprovada"), app_commands.Choice(name="recusada", value="recusada"), app_commands.Choice(name="feita", value="feita")])
    @app_commands.guild_only()
    @exigir_nivel(NIVEL_MODERADOR)
    async def sugestao_decidir(self, inter: discord.Interaction, numero: int, estado: app_commands.Choice[str], resposta: str = "") -> None:
        linha = await self.bot.banco.um("SELECT * FROM sugestoes WHERE id = ?", (numero,))
        if linha is None:
            return await responder(inter, "Não achei essa sugestão.")
        await self.bot.banco.executar("UPDATE sugestoes SET estado = ? WHERE id = ?", (estado.value, numero))
        await self.bot.banco.auditar("sugestao:decidir", inter.user.id, numero, "ok", estado.value)
        canal_id = await self.bot.banco.get_config_int("canal_sugestoes")
        canal = inter.guild.get_channel(canal_id) if inter.guild else None
        try:
            if isinstance(canal, discord.TextChannel) and linha["mensagem_id"]:
                msg = await canal.fetch_message(int(linha["mensagem_id"]))
                emb = msg.embeds[0] if msg.embeds else discord.Embed(description=linha["texto"])
                emb.colour = {"aprovada": 0x2ECC71, "recusada": 0xE74C3C, "feita": 0x9B59B6}[estado.value]
                emb.set_footer(text=f"{estado.value} por {inter.user.display_name}" + (f" · {resposta[:150]}" if resposta else ""))
                await msg.edit(embed=emb)
        except discord.HTTPException:
            log.warning("não consegui editar a mensagem da sugestão %s", numero)
        await responder(inter, f"Sugestão #{numero} marcada como {estado.value}.")

    # ------------------------------------------------------------------ denúncias
    @app_commands.command(name="denunciar", description="Denuncia um membro de forma privada para a equipe")
    @app_commands.describe(membro="Quem você está denunciando", motivo="O que aconteceu (links ou prints ajudam)")
    @app_commands.guild_only()
    async def denunciar(self, inter: discord.Interaction, membro: discord.Member, motivo: app_commands.Range[str, 10, 900]) -> None:
        if membro.id == inter.user.id:
            return await responder(inter, "Você não pode denunciar a si mesmo.")
        if estourou_limite(self._den[inter.user.id], time.monotonic(), DENUNCIAS_POR_HORA):
            return await responder(inter, f"Você já fez {DENUNCIAS_POR_HORA} denúncias na última hora. Se for urgente, abra um tíquete.")
        canal_id = await self.bot.banco.get_config_int("canal_denuncias")
        canal = inter.guild.get_channel(canal_id) if inter.guild and canal_id else None
        if not isinstance(canal, discord.TextChannel):
            return await responder(inter, "O canal de denúncias ainda não foi configurado. Fale com a equipe.")
        did = await self.bot.banco.executar("INSERT INTO denuncias (autor_id, alvo_id, motivo, criado_em) VALUES (?, ?, ?, ?)", (str(inter.user.id), str(membro.id), motivo, agora()))
        embed = discord.Embed(title=f"🚩 Denúncia #{did}", description=motivo, colour=0xE74C3C)
        embed.add_field(name="Denunciado", value=f"{membro.mention} (`{membro.id}`)")
        embed.add_field(name="Denunciante", value=f"{inter.user.mention}")
        view = discord.ui.View(timeout=None)
        view.add_item(BotaoDenuncia("assumir", did))
        view.add_item(BotaoDenuncia("arquivar", did))
        try:
            msg = await canal.send(embed=embed, view=view, allowed_mentions=SEM_MENCOES)
        except discord.HTTPException as e:
            await self.bot.banco.auditar("denunciar", inter.user.id, membro.id, "falha", type(e).__name__)
            return await responder(inter, util.explicar_erro_discord(e))
        await self.bot.banco.executar("UPDATE denuncias SET mensagem_id = ? WHERE id = ?", (str(msg.id), did))
        await self.bot.banco.auditar("denunciar", inter.user.id, membro.id, "ok", f"#{did}")
        await responder(inter, f"Denúncia #{did} enviada em sigilo para a equipe. Obrigada por avisar.")

    async def atualizar_denuncia(self, inter: discord.Interaction, did: int, acao: str) -> None:
        nivel = await util.nivel_do_membro(self.bot, inter.user) if isinstance(inter.user, discord.Member) else 0
        if nivel < NIVEL_MODERADOR:
            await self.bot.banco.auditar(f"denuncia:{acao}", inter.user.id, did, "negado", "sem permissão")
            return await responder(inter, "Só a equipe mexe nas denúncias.")
        estado = "assumida" if acao == "assumir" else "arquivada"
        await self.bot.banco.executar("UPDATE denuncias SET estado = ?, responsavel_id = ? WHERE id = ?", (estado, str(inter.user.id), did))
        await self.bot.banco.auditar(f"denuncia:{acao}", inter.user.id, did, "ok")
        try:
            msg = inter.message
            if msg and msg.embeds:
                emb = msg.embeds[0]
                emb.colour = 0xF1C40F if acao == "assumir" else 0x95A5A6
                emb.set_footer(text=f"{estado} por {inter.user.display_name}")
                nova = None
                if acao == "assumir":  # depois de assumida só resta arquivar
                    nova = discord.ui.View(timeout=None)
                    nova.add_item(BotaoDenuncia("arquivar", did))
                await inter.response.edit_message(embed=emb, view=nova)
                return
        except discord.HTTPException:
            pass
        await responder(inter, f"Denúncia #{did} {estado}.")


async def setup(bot) -> None:
    await bot.add_cog(Suporte(bot))
