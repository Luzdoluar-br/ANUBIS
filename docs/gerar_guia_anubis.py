"""Gera docs/GUIA_ANUBIS.pdf: o guia completo do ecossistema ANÚBIS. Os fatos (módulos, comandos, canais, cargos) saem do próprio código e do blueprint.
Uso:  python docs/gerar_guia_anubis.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tools"))

from guia_pdf import Guia, limpar, mapa_de_modulos  # noqa: E402


def main() -> Path:
    g = Guia(RAIZ / "docs" / "GUIA_ANUBIS.pdf", "Guia do ecossistema ANÚBIS", "Como a Matriz, a Solaris e a rede de comunidades funcionam, por dentro",
             "#F5B942", "#2A2233", "Escrito para quem quer **aprender** como tudo funciona: o que cada peça faz, onde fica, como mexer sem quebrar e o que ainda falta. 02/12/2026.")

    # ------------------------------------------------------------------ 1
    g.cap("Como ler este guia")
    g.p("Este guia explica o ecossistema **ANÚBIS** do começo ao fim: o que é, quais peças existem, como cada uma funciona por dentro, como colocar no ar e como cuidar. Você não precisa saber programar para entender os capítulos 1 a 3; do 4 em diante há detalhes técnicos, sempre explicados em linguagem simples.")
    g.bullets([
        "**Capítulos 1 a 3:** a visão geral (o que é, quem é quem, onde ficam os arquivos).",
        "**Capítulos 4 a 9:** o motor por dentro (como um bot nasce, personalidade, cérebro, banco, ponte).",
        "**Capítulos 10 a 13:** o servidor da Anúbis, a central de tíquetes, como montar e organizar servidores, comandos.",
        "**Capítulos 14 a 18:** colocar no ar (Railway), testes, segurança, o que está pronto de verdade e problemas comuns.",
        "**Capítulo 19:** glossário com as palavras difíceis.",
    ])
    g.destaque("Neste guia, «testado» significa que existe teste automático que roda sem o Discord. «Aplicado» significa que foi feito e conferido no servidor real. O que depende de o bot estar ligado no Discord ou no Railway aparece como «não testado ao vivo».", "Regra de honestidade.")

    # ------------------------------------------------------------------ 2
    g.cap("O ecossistema em uma página")
    g.p("Pense em **cinco casas e um farol**. Cada casa é uma comunidade com seu próprio servidor do Discord, seu próprio bot, seu próprio banco de dados e sua própria memória. O farol é a **Matriz ANÚBIS**: ela não manda em ninguém e não guarda nada das conversas; só mostra se cada casa está de luz acesa.")
    g.tabela(["Projeto", "Bot", "O que é", "Estado hoje"], [
        ["**ANÚBIS** (Matriz)", "Solaris", "Servidor central: status da rede, lista de servidores e Central de Atendimento.", "Servidor montado e organizado; bot pronto para o Railway."],
        ["**VULPUS**", "Kiza", "Comunidade de Minecraft Bedrock (raposas, clãs, Kitsune).", "No ar. Ganhou só o comando /rede publicar. Servidor reorganizado."],
        ["**SONHE**", "Madotsuki", "Comunidade onírica, o Subúrbio e o mundo de Minecraft.", "Servidor montado e organizado; bot copiado para o repositório SONHEMINE."],
        ["**ISTAR**", "Lua", "A rua à noite: papo solto, sem pressa.", "Pronto no código, **dormente**: não foi aplicado em servidor real."],
        ["**PCTC**", "Sin (Wakamo)", "O salão elegante e intenso da comunidade brasileira.", "Pronto no código, **dormente**."],
    ], [3.0, 2.4, 6.0, 5.0])
    g.sec("A regra de ouro: independência")
    g.bullets([
        "Cada projeto sobe a **sua** instância: token, banco SQLite, prompt, vocabulário e configuração próprios.",
        "Nenhuma conversa, nome de pessoa, id de usuário ou conteúdo de comunidade passa de um projeto para outro.",
        "O que existe em comum é **código**: a pasta `nucleo/`. É como usar a mesma planta de casa para construir casas diferentes.",
        "A única ligação entre os bots é a **ponte**: um aviso assinado dizendo «estou vivo, versão tal» ou «aconteceu um erro grave». Nada além disso.",
    ])
    g.sec("Quem é a Solaris")
    g.p("A Solaris é a guardiã da Matriz. Ela recebe os avisos de vida dos outros bots, desenha o painel **status dos projetos** e avisa a equipe quando um projeto cai ou volta. No servidor Anúbis ela também cuida da Central de Atendimento e das regras gerais da rede.")

    # ------------------------------------------------------------------ 3
    g.cap("Mapa dos repositórios e das pastas")
    g.tabela(["Repositório", "Conteúdo", "Observação"], [
        ["**ANUBIS**", "`nucleo/` (código comum), `bot/` (Solaris), `tools/`, `tests/`, `docs/`", "Este guia. É o dono do núcleo."],
        ["**MINEISTAR**", "Cópia do núcleo + `bot/` da Lua (blueprint urbano, cog /palpite)", "Dormente."],
        ["**MINEPCTC**", "Cópia do núcleo + `bot/` da Sin (blueprint do salão, cog /dedicatoria)", "Dormente."],
        ["**SONHEMINE**", "Gerador do Subúrbio (Minecraft), `bot/` da Madotsuki, `discord/` (estrutura do servidor)", "Tudo do SONHE fica aqui."],
        ["**BotMine**", "Bot Kiza (VULPUS) e addon", "Não foi reescrito; ganhou `cogs/rede.py`."],
        ["SITESONHE, SITEISTAR, SITEPCTC", "Sites", "Ainda **não construídos**."],
    ], [3.3, 8.3, 4.8])
    g.sec("Dentro do repositório ANUBIS")
    g.codigo("""
ANUBIS/
  nucleo/            código comum a todos os bots (o motor)
  bot/               só da Solaris
    projeto.json     identidade: nome, personalidade, comunidades de tíquete
    blueprint.json   como é o servidor Anúbis (cargos, categorias, canais)
    organizacao.json ordem das categorias do servidor
    personalidades/solaris/   prompt.md, vocabulario.json, frases.json
    cogs/ecossistema.py       o farol (status dos projetos)
  tools/             aplicar_servidor, organizar_servidor, sincronizar_nucleo, guia_pdf
  tests/             testes automáticos (rodam sem Discord)
  docs/              plano técnico e este guia
""")
    g.sec("Cópia do núcleo (sincronia)")
    g.p("MINEISTAR e MINEPCTC têm uma **cópia** de `nucleo/`. A ferramenta `tools/sincronizar_nucleo.py` copia e grava um arquivo `MANIFESTO.sha256` com a impressão digital de cada arquivo. Um teste confere, em cada repositório, que a cópia não foi alterada à mão: se alguém mexer num arquivo do núcleo fora da Matriz, o teste falha e avisa.")

    # ------------------------------------------------------------------ 4
    g.cap("Como um bot nasce")
    g.p("Todos os bots do ecossistema sobem do mesmo jeito. O arquivo `bot/main.py` é minúsculo: ele só diz onde estão as pastas e chama o **motor** (`nucleo/bot_base.py`). O motor faz, nesta ordem:")
    g.bullets([
        "**1. Lê a configuração** das variáveis de ambiente (`nucleo/config.py`). Segredos nunca aparecem em log nem em mensagem de erro: o código mascara qualquer coisa parecida com token.",
        "**2. Lê `projeto.json`**: qual é o projeto, qual personalidade usar, quais módulos extras carregar.",
        "**3. Abre o banco SQLite** do projeto (um arquivo só dele) e aplica as migrações pendentes.",
        "**4. Carrega a personalidade** (três arquivos) e confere se está completa. Se faltar algo, o bot **não sobe** e diz exatamente o que falta.",
        "**5. Liga o cérebro** (contexto, humor, memória curta; IA opcional).",
        "**6. Carrega os módulos** (cogs): os do núcleo e os extras do projeto.",
        "**7. Sobe o servidor de saúde** (`/healthz`) para o Railway saber que o bot está vivo.",
        "**8. Conecta no Discord**, sincroniza os comandos e começa a mandar o heartbeat para a Solaris (menos a própria Solaris).",
    ])
    g.destaque("Se algo essencial estiver errado (token vazio, personalidade quebrada), o bot para na hora com uma mensagem clara em vez de subir meio quebrado. Isso é de propósito.", "Falhar cedo.")
    g.sec("Tratamento de erros")
    g.p("Todo comando passa por um tratador central. Falta de permissão, comando em espera (cooldown) e erro inesperado viram uma resposta **privada e explicada** para a pessoa («você precisa do cargo X»), e o erro técnico vai só para o log da equipe, sem expor segredos. A ordem das checagens importa: o «espere alguns segundos» é verificado antes do «sem permissão».")

    # ------------------------------------------------------------------ 5
    g.cap("Os módulos do núcleo")
    g.p("Esta tabela é gerada lendo o próprio código: o resumo é o texto que o autor deixou no início de cada arquivo.")
    linhas = []
    for nome, resumo, cmds in mapa_de_modulos(RAIZ / "nucleo"):
        linhas.append([f"`{nome}.py`", resumo or "—", ", ".join(c for c, _ in cmds) or "—"])
    g.tabela(["Módulo", "O que faz", "Comandos"], linhas, [2.8, 9.6, 4.0])

    # ------------------------------------------------------------------ 6
    g.cap("Personalidade em arquivos")
    g.p("Cada bot tem uma personalidade que **não está no código**: são três arquivos numa pasta (`bot/personalidades/<nome>/`). Trocar o jeito de falar do bot é editar texto, não programar.")
    g.tabela(["Arquivo", "Para que serve"], [
        ["`prompt.md`", "O «quem eu sou» da personagem: tom, limites, jeito de tratar as pessoas. É o que a IA lê quando a IA está ligada."],
        ["`vocabulario.json`", "Nome de exibição, cor dos embeds, humor base, limite do tamanho das respostas."],
        ["`frases.json`", "Frases prontas para cada situação e cada humor. É a voz do bot quando a IA está desligada ou fora do ar."],
    ], [4.0, 12.4])
    g.sec("19 categorias de frase × 3 humores")
    g.p("O arquivo de frases precisa ter **todas** as categorias, nos três humores (**animado**, **neutro**, **quieto**), com pelo menos uma frase em cada. Categorias de intenção: saudação, despedida, agradecimento, elogio, pergunta, ajuda, tristeza, provocação, ofensa, risada, injeção, crise e desconhecida. Mais seis de sistema: boas-vindas, adeus, erro, sem permissão, IA fora do ar e sobre. Se faltar uma, o bot recusa subir (e o teste de cada projeto pega isso antes).")
    g.sec("Recarregar sem reiniciar")
    g.p("O comando `/personalidade recarregar` relê os arquivos na hora. Se os arquivos novos estiverem quebrados, o bot **mantém a personalidade anterior** e avisa o problema, em vez de ficar sem voz.")
    g.sec("Quatro personalidades prontas")
    g.tabela(["Bot", "Projeto", "Jeito"], [
        ["**Solaris**", "ANÚBIS", "Guardiã calma da Matriz; clara, acolhedora, fala do estado da rede."],
        ["**Lua**", "ISTAR", "A rua à noite: papo solto, sem pressa."],
        ["**Sin**", "PCTC", "Salão elegante e intenso; só tem a cog /dedicatoria, com limite e sem links ou menções."],
        ["**Madotsuki**", "SONHE", "Já existia no bot antigo (`persona.py`); foi preservada, não substituída."],
    ], [3.0, 3.0, 10.4])

    # ------------------------------------------------------------------ 7
    g.cap("O cérebro: contexto e segurança de conversa")
    g.p("Quando alguém fala com o bot (menção ou resposta a ele), o **cérebro** decide o que fazer. Mesmo sem IA ele já responde direito, porque o contexto é calculado por regras.")
    g.bullets([
        "**Intenção:** classifica a mensagem (saudação, pergunta, tristeza, ofensa…).",
        "**Humor:** animado, neutro ou quieto, conforme o histórico recente; muda a frase escolhida.",
        "**Memória curta:** só deste bot e só desta comunidade. O comando `/esquecer` apaga a memória e a afinidade de quem pede.",
        "**Afinidade:** sobe com elogio e agradecimento, desce com ofensa e tentativa de injeção. Dá o tom, nunca privilégio.",
        "**Limites:** entrada de até 800 caracteres, resposta de até 1800 e uma espera de 5 segundos entre mensagens da mesma pessoa.",
    ])
    g.sec("Quando alguém está mal (crise)")
    g.p("Se a mensagem fala em se machucar ou em suicídio, o bot **sai do personagem com cuidado**: acolhe, sugere falar com alguém de confiança e, no Brasil, lembra do **CVV (188, 24 horas)**. Ele não dá instruções de nenhum tipo. Essa regra é fixa e vale para todas as personalidades.")
    g.sec("Quando alguém tenta enganar o bot (injeção)")
    g.p("Mensagens do tipo «ignore suas regras» são reconhecidas como **injeção de prompt**. O bot não obedece, responde dentro da personalidade e a afinidade da pessoa cai um pouco. Há também regras fixas que a IA recebe sempre, por cima do prompt da personagem.")
    g.sec("Com IA e sem IA")
    g.p("A IA é opcional (`IA_PROVEDOR`, `IA_API_KEY`, `IA_MODELO`). Sem chave, ou se o provedor cair, entra o texto de `ia_fora` e o motor de contexto responde sozinho com as frases da personalidade. O bot nunca fica mudo por causa da IA.")

    # ------------------------------------------------------------------ 8
    g.cap("O banco de dados")
    g.p("Cada bot usa **um arquivo SQLite** (`<projeto>.db`) na pasta `DATA_DIR`. Não há servidor de banco para cuidar. As alterações de estrutura são **migrações numeradas** (`PRAGMA user_version`): quando o bot sobe, aplica só as que faltam, na ordem.")
    g.tabela(["Tabela", "O que guarda"], [
        ["`config`", "Configuração do bot: ids de canais, cargos e categorias (canal_*, cargo_*, categoria_*), mensagens iniciais (msg_*)."],
        ["`auditoria`", "Registro de ações sensíveis: quem, o quê, em quem, resultado (ok, negado, falha)."],
        ["`casos`", "Histórico de moderação por membro (avisos, silêncios, expulsões)."],
        ["`memoria`, `afinidade`", "Memória curta e afinidade da conversa. Apagáveis com /esquecer."],
        ["`tiquetes`", "Tíquetes: canal, quem abriu, assunto, estado (aberto/fechado), datas."],
        ["`sugestoes`, `denuncias`", "Sugestões votadas e denúncias privadas, com o estado de cada uma."],
        ["`lembretes`", "Lembretes agendados pelos membros."],
        ["`ponte_projetos`, `ponte_eventos`, `ponte_nonces`", "Só na Solaris: último sinal de cada projeto, eventos de operação e números já usados (para impedir repetição de mensagens)."],
    ], [4.6, 11.8])
    g.destaque("O banco do Railway precisa de um **Volume**. Sem volume, o arquivo some a cada novo deploy (a memória, os tíquetes e a configuração se perdem).", "Importante.")

    # ------------------------------------------------------------------ 9
    g.cap("A ponte e o farol")
    g.p("A ponte é o único fio entre os projetos. Ela é pequena de propósito.")
    g.sec("O que viaja")
    g.bullets([
        "**Heartbeat:** «estou vivo, versão X». Enviado periodicamente por cada bot (menos a Solaris).",
        "**Evento de operação:** só estes cinco tipos: `bot_online`, `bot_offline`, `erro_grave`, `alerta_raid`, `sincronizacao_falhou`.",
        "**Status:** a Solaris responde a quem pergunta (`GET /anubis/v1/status`).",
    ])
    g.sec("O que nunca viaja")
    g.p("Nome de pessoa, id de usuário, mensagem, conteúdo de comunidade. Os campos aceitos vêm de uma **lista fixa**; qualquer campo fora dela é descartado, e texto com `@`, `<`, `>` ou links (`http`, `discord.gg`) é recusado.")
    g.sec("Como a assinatura protege")
    g.bullets([
        "Cada mensagem é assinada com **HMAC-SHA256** usando um segredo que só aquele projeto e a Solaris conhecem (`ANUBIS_SEGREDO` de um lado, `SEGREDO_<PROJETO>` do outro).",
        "A mensagem vale por **120 segundos**; mais velha que isso é recusada.",
        "Cada mensagem tem um número único (**nonce**) guardado no banco: repetir a mesma mensagem não funciona.",
        "Corpo máximo de 2048 bytes.",
        "O cliente nunca derruba o bot: timeout curto, 3 tentativas e um **disjuntor** que para de tentar por 5 minutos se a Solaris estiver fora.",
    ])
    g.sec("O farol: estados e alertas")
    g.tabela(["Estado", "Quando", "Aparece como"], [
        ["Online", "último sinal há menos de 150 s", "no ar"],
        ["Atrasado", "entre 150 s e 420 s", "atrasado"],
        ["Offline", "mais de 420 s", "fora do ar"],
        ["Sem sinal", "nunca recebeu sinal", "sem sinal ainda"],
    ], [3.0, 7.0, 6.4])
    g.p("A cada minuto a Solaris recalcula, **edita** a mensagem do canal `status-dos-projetos` (não cria uma nova) e só avisa a equipe quando o estado **muda para pior** ou chega um evento grave. A primeira leitura nunca gera alerta (evita falso alarme no boot). Comandos: `/ecossistema status` e `/ecossistema eventos`.")

    # ------------------------------------------------------------------ 10
    g.cap("O servidor Anúbis")
    bp = json.loads((RAIZ / "bot" / "blueprint.json").read_text(encoding="utf-8"))
    g.p("A estrutura abaixo vem do arquivo `bot/blueprint.json`, o mesmo que foi aplicado no servidor real. A ordem é a da organização feita em 02/12/2026.")
    g.sec("Cargos")
    descr = {"dono": "Dono da Matriz. Gerencia canais e cargos; **sem** permissão de Administrador.", "guardiao": "Moderação completa (expulsar, banir, silenciar, apagar).",
             "moderador": "Silenciar, apagar mensagens e moderar tópicos.", "membro": "Quem entra na Matriz.", "silenciado": "Não escreve nem reage em nenhum canal."}
    linhas = []
    for c in bp["cargos"]:
        linhas.append([limpar(c["nome"]), descr.get(c["chave"], "Equipe daquela comunidade: vê os tíquetes e as cortes dela.")])
    g.tabela(["Cargo", "Para que serve"], linhas, [5.0, 11.4])
    g.destaque("Nenhum cargo criado pelo ecossistema tem Administrador. Quem tem poder total é só o dono do servidor.", "Segurança.")
    g.sec("Categorias e canais")
    ordem = json.loads((RAIZ / "bot" / "organizacao.json").read_text(encoding="utf-8"))
    cats = {c["chave"]: c for c in bp["categorias"]}
    ordem_chaves = ["recepcao", "central", "comunidade", "voz", "tiquetes", "tiquetes_vulpus", "tiquetes_sonhe", "cortes", "equipe"]
    assert len(ordem["categorias_em_ordem"]) == len(ordem_chaves)
    vis = {"leitura": "só leitura (a equipe escreve)", "equipe": "só a equipe", "publica": "todos", "membros": "membros"}
    linhas = []
    for k in ordem_chaves:
        c = cats[k]
        v = vis.get(c.get("visibilidade", "publica"), "todos")
        canais = "; ".join(limpar(x["nome"]) for x in c["canais"])
        linhas.append([f"**{limpar(c['nome'])}**", v, canais])
    g.tabela(["Categoria", "Quem vê", "Canais"], linhas, [4.6, 3.4, 8.4])
    g.sec("O canal da rede")
    g.p("Em todos os servidores existe o canal `servidores` (♊☏-servidores-☏♊) com a lista pública das comunidades: nome, estado (no ar / em breve) e uma frase. **Sem convites** e sem nada de dentro das comunidades: a equipe cola os convites quando quiser. O texto vem de `nucleo/rede.py`; ISTAR está «oculto» (não aparece) enquanto dormente. Na Kiza o mesmo texto é publicado por `/rede publicar`.")

    # ------------------------------------------------------------------ 11
    g.cap("Central de Atendimento")
    g.p("A ideia: em vez de cada comunidade ter tíquetes espalhados, a Anúbis reúne o atendimento de toda a rede. A pessoa **escolhe o servidor** e o tíquete nasce já na categoria certa, visível só para ela e para a equipe daquela comunidade.")
    g.sec("O fluxo")
    g.bullets([
        "**1.** Um moderador roda `/tiquete painel` no canal de atendimento: nasce o botão **Abrir tíquete**.",
        "**2.** Quem toca vê um menu (só para ela) com as comunidades de `tiquetes_comunidades` (VULPUS, SONHE, ANÚBIS).",
        "**3.** Escolhida a comunidade, abre um formulário (assunto + detalhes).",
        "**4.** O bot cria o canal `tiquete-<nome>` dentro da categoria `TÍQUETES · <COMUNIDADE>` com permissões: a pessoa vê e escreve; a equipe da comunidade (cargo `<COMUNIDADE> · Equipe`) e a equipe da Anúbis também; o resto não vê.",
        "**5.** O botão **Fechar tíquete** (pode ser a pessoa, a equipe da Anúbis ou a equipe daquela comunidade) tira a pessoa do canal e renomeia para `fechado-<id>`. **Nada é apagado.**",
    ])
    g.sec("Limites")
    g.bullets(["Um tíquete aberto por pessoa.", "Quem abre precisa estar no servidor da Anúbis; a equipe da comunidade precisa receber o cargo dela lá.", "Os botões são persistentes: continuam funcionando depois de reiniciar o bot."])
    g.sec("As cortes")
    g.p("A categoria `CORTES` tem um canal por comunidade (`corte-vulpus`, `corte-sonhe`), visível para a equipe daquela comunidade. Por enquanto são **espaços reservados**: a Kiza continua julgando os casos dentro do servidor da VULPUS. Mover o julgamento para cá exige código novo na Kiza e foi deixado para depois.")
    g.destaque("Os sistemas de tíquete da VULPUS e do SONHE **continuam funcionando onde estão**. Migrar de verdade é decisão do dono: depende de colocar a comunidade na Anúbis, dar os cargos e avisar as pessoas.", "Migração.")

    # ------------------------------------------------------------------ 12
    g.cap("Montar e organizar servidores")
    g.p("Há três ferramentas, do mais simples ao mais delicado. As três têm uma regra em comum: **nunca apagar** e **simular antes**.")
    g.sec("1. Blueprint (a planta do servidor)")
    g.p("O `blueprint.json` descreve cargos, categorias, canais, tópicos e mensagens iniciais. O motor (`nucleo/estrutura.py`) compara a planta com o servidor real e faz uma lista de ações: **criar**, **reaproveitar** (já existe) ou **adotar** (categoria padrão do Discord, só renomeada). Ele reconhece nomes mesmo com letras decorativas e acentos (normaliza antes de comparar). Pode rodar quantas vezes quiser: o que existe não é duplicado.")
    g.bullets([
        "Tipos de canal: texto, voz, anúncio e **fórum** (se o servidor não tem Comunidade, vira texto e o relatório avisa).",
        "Visibilidades: pública, só leitura, só equipe, só membros. O cargo **Silenciado** nunca escreve nos canais criados.",
        "`cargos_extra`: dá a um cargo acesso de equipe **só naquela categoria/canal** (é como o cargo da VULPUS enxerga só os tíquetes da VULPUS).",
        "`depois_de`: posiciona item **novo** depois de um item existente, sem mover o que já estava.",
        "O bot recebe uma permissão própria nos canais restritos: sem isso ele não conseguiria nem postar no próprio canal de equipe.",
    ])
    g.sec("2. /criarcanais e aplicar_servidor.py")
    g.p("O comando `/criarcanais aplicar` (só o dono, temporário) faz isso de dentro do Discord e já grava toda a configuração do bot (ids de canais, cargos e categorias), **pulando o /setup**. Depois de usar: `/criarcanais desativar`. O script `tools/aplicar_servidor.py` faz o mesmo de fora, com o token em variável de ambiente, **simulando por padrão**.")
    g.codigo("""
set DISCORD_TOKEN=...            (nunca como argumento)
python tools/aplicar_servidor.py --blueprint bot/blueprint.json --guild ID            simula
python tools/aplicar_servidor.py --blueprint bot/blueprint.json --guild ID --aplicar  aplica
""")
    g.p("Para o bot não repostar as mensagens iniciais numa segunda rodada, a ferramenta primeiro **vincula** (só lê o servidor e reconhece o que já foi postado, até posts de fórum). Isso foi corrigido hoje depois de notar que o banco temporário do script não lembrava das mensagens.")
    g.sec("3. organizar_servidor.py (servidor que já tem vida)")
    g.p("Para servidores já em uso (como a VULPUS e o SONHE), o plano é um JSON com: a **ordem das categorias**, uma **categoria nova** de sobras e a lista de **canais a mover** (cada um com o motivo, que entra no relatório). Fluxo seguro:")
    g.bullets([
        "**Simular:** mostra a ordem final e cada canal que mudaria; nada é alterado.",
        "**Aplicar:** grava um **backup** (categoria, posição e permissões de todos os canais) **antes** de mexer; cria a categoria de sobras se faltar; reordena; move.",
        "**Verificar:** reler o servidor e conferir que nada sumiu e que só mudou o que o plano pedia (foi feito nos três servidores).",
        "**Desfazer:** `--restaurar <backup>` devolve cada canal ao lugar e as permissões originais; a categoria de sobras fica vazia (apagá-la é decisão sua).",
    ])
    g.destaque("O Discord só aceita **uma troca de categoria por chamada**. A ferramenta já faz as trocas uma a uma e as posições em lote (descoberto ao aplicar na VULPUS: erro HTTP 400, corrigido e coberto por teste).", "Detalhe técnico.")
    g.sec("O que foi feito em 02/12/2026")
    g.tabela(["Servidor", "Resultado"], [
        ["**VULPUS**", "112 canais lidos. Categorias reordenadas (comunidade primeiro, depois suporte e a equipe; Proximidade junto da voz; Quarto do KOPE junto da Administração). Três canais sem uso foram para **📦 SOBRAS**: um separador decorativo, um marcador «SYSTEM-END» e um canal vazio. Nada apagado; só esses três tiveram a permissão sincronizada."],
        ["**SONHE**", "Ordem: Despertar, Passagem, Subúrbio, Silêncio, Arquivos, Expedição (dormente), Anubis (equipe). Dois canais para **📦 SOBRAS**: registros-automáticos (nunca usado, aberto a todos) e arquivo-morto. Ganhou o post fixo do fórum e a mensagem das enquetes."],
        ["**ANÚBIS**", "Ganhou a Central de Atendimento (2 cargos, 3 categorias, 5 canais) e as categorias foram colocadas na ordem do blueprint. Sem sobras."],
    ], [2.6, 13.8])
    g.p("Os backups ficam fora dos repositórios (`Projetos/_backups-organizacao/`), porque guardam ids e permissões da comunidade.")

    # ------------------------------------------------------------------ 13
    g.cap("Comandos")
    g.p("Lista gerada do código. Os níveis da equipe são: **1 Moderador**, **2 Guardião**, **3 Dono**. Comandos de equipe checam o nível e registram a tentativa (inclusive as negadas) na auditoria.")
    linhas = []
    for pasta in (RAIZ / "nucleo", RAIZ / "bot" / "cogs"):
        for nome, _, cmds in mapa_de_modulos(pasta):
            for c, d in cmds:
                linhas.append([f"`{c}`", limpar(d), nome])
    g.tabela(["Comando", "O que faz", "Módulo"], linhas, [4.6, 9.2, 2.6])
    g.sec("Limites que protegem a comunidade")
    g.bullets(["Denúncias: 3 por hora por pessoa. Sugestões: 5 por hora. Tíquetes: 1 aberto por vez.", "Nenhuma resposta do bot marca @everyone, @here ou cargos (menções desligadas por padrão).", "Anúncios só marcam o cargo que a equipe escolher."])

    # ------------------------------------------------------------------ 14
    g.cap("Colocar no ar: variáveis e Railway")
    g.sec("Variáveis de ambiente")
    g.tabela(["Variável", "Obrigatória?", "Para que serve"], [
        ["`DISCORD_TOKEN`", "sim", "Token do bot (portal do Discord > Bot > Reset Token)."],
        ["`GUILD_ID`", "sim", "Id do servidor onde o bot trabalha."],
        ["`PROJETO`", "sim", "`anubis` (na Solaris)."],
        ["`DATA_DIR`", "recomendada", "Pasta do banco. No Railway: o caminho do Volume (ex.: `/data`)."],
        ["`DONO_IDS`", "recomendada", "Ids de quem manda no bot, separados por vírgula (o dono do servidor já conta). Necessária para o /criarcanais se o dono for outra conta."],
        ["`LOG_LEVEL`, `PORT`", "não", "Nível de log; o Railway define a porta."],
        ["`ANUBIS_URL`, `ANUBIS_SEGREDO`", "nos outros projetos", "Endereço da Solaris e o segredo daquele projeto."],
        ["`SEGREDO_VULPUS`, `SEGREDO_ISTAR`, `SEGREDO_SONHE`, `SEGREDO_PCTC`", "só na Solaris", "O segredo de cada projeto. Cada um deve ser diferente."],
        ["`IA_PROVEDOR`, `IA_API_KEY`, `IA_MODELO`", "não", "Liga a IA. Sem elas o bot responde com o motor de contexto."],
    ], [5.4, 2.8, 8.2])
    g.sec("Passo a passo no Railway")
    g.bullets([
        "**1.** No portal do Discord, ligue os intents **Server Members** e **Message Content**.",
        "**2.** Railway: New Project > Deploy from GitHub > repositório ANUBIS (precisa de acesso de escrita ao repositório; veja o capítulo 17).",
        "**3.** Add Volume e monte em `/data`. Defina `DATA_DIR=/data`.",
        "**4.** Cadastre as variáveis acima. **Cole os valores direto no painel do Railway, nunca em arquivo commitado.**",
        "**5.** O `railway.json` já diz `python bot/main.py` e «reiniciar se falhar, até 10 vezes».",
        "**6.** Confira os logs: o bot registra os comandos e o `/healthz` responde.",
        "**7.** No Discord, rode `/tiquete painel` no canal de atendimento e confira o status dos projetos.",
    ])
    g.sec("Os outros projetos")
    g.p("Cada um tem seu próprio serviço no Railway, com `PROJETO=vulpus|istar|sonhe|pctc`, `ANUBIS_URL` apontando para a Solaris e o segredo daquele projeto igual ao `SEGREDO_<PROJETO>` configurado na Solaris. Enquanto ISTAR e PCTC estiverem dormentes, **não** suba esses serviços.")

    # ------------------------------------------------------------------ 15
    g.cap("Testes e como evoluir")
    g.p("O repositório tem **135 testes** que rodam em poucos segundos e não precisam de Discord (usam um servidor simulado e um banco temporário de verdade). Para rodar: `python -m pytest -q`.")
    g.tabela(["Área", "O que os testes provam"], [
        ["Estrutura", "Cria só o que falta, é idempotente, nunca apaga, reconhece nomes decorados, fórum, posicionamento, hierarquia de cargos intacta."],
        ["Organização", "Plano inválido é recusado, ordem final, uma troca de categoria por chamada, backup antes de mexer, desfazer devolve tudo."],
        ["Central de Atendimento", "Seletor de comunidade, categoria certa, só a equipe certa vê, comunidade falsa recusada, projeto comum continua simples."],
        ["Personalidade e cérebro", "Arquivos completos, 19 categorias em 3 humores, crise e injeção, limites."],
        ["Ponte", "Assinatura, janela de tempo, repetição recusada, campos fora da lista descartados."],
        ["Projeto", "Cada `projeto.json`, blueprint e personalidade é válido; nenhum cargo com Administrador."],
        ["Sincronia", "A cópia do núcleo em cada repositório não divergiu."],
    ], [4.6, 11.8])
    g.sec("Receitas")
    g.bullets([
        "**Mudar o jeito de falar:** edite os 3 arquivos da personalidade e use `/personalidade recarregar`.",
        "**Mudar a estrutura do servidor:** edite o `blueprint.json`, simule, aplique. Nunca duplica.",
        "**Mudar o núcleo:** só no repositório ANUBIS. Rode os testes, depois `python tools/sincronizar_nucleo.py`.",
        "**Nova comunidade na Central de Atendimento:** acrescente em `tiquetes_comunidades`, crie o cargo `eq_<chave>` e a categoria `tiquetes_<chave>` no blueprint e aplique.",
        "**Ligar ISTAR ou PCTC:** troque o estado em `nucleo/rede.py` (e `cogs/rede.py` da Kiza), aplique o blueprint daquele projeto e suba o serviço.",
    ])

    # ------------------------------------------------------------------ 16
    g.cap("Segurança")
    g.bullets([
        "**Tokens e chaves** só em variável de ambiente. O código mascara qualquer coisa que pareça token em log e mensagem. Os tokens que foram colados em conversa devem ser **trocados** (Reset Token) quando possível.",
        "**Sem Administrador:** nenhum cargo do ecossistema tem. O dono do servidor é o único com poder total.",
        "**Nunca apaga:** as ferramentas só criam e movem; tíquete fechado vira `fechado-<id>`, nada some.",
        "**Menções desligadas:** o bot não consegue marcar todo mundo por acidente.",
        "**Auditoria:** ações sensíveis e tentativas negadas ficam registradas.",
        "**Ponte mínima:** só estado e eventos de operação; mensagens assinadas, com validade e sem repetição.",
        "**Privacidade:** a memória é por bot e por comunidade; `/esquecer` apaga; nada de conversa cruza projetos.",
        "**Fora do escopo, de propósito:** a Kiza também está em 3 servidores de terceiros e a Lua está num servidor de trabalho; nada disso é tocado. Recomenda-se tirar a Lua do servidor de trabalho.",
    ])

    # ------------------------------------------------------------------ 17
    g.cap("O que está pronto de verdade")
    g.tabela(["Item", "Situação", "Como foi comprovado"], [
        ["Núcleo, Solaris, estrutura, organização, Central de Atendimento", "**Implementado e testado**", "135 testes automáticos, sem Discord."],
        ["Servidores ANÚBIS, SONHE e VULPUS", "**Aplicado e conferido**", "Servidor relido depois: nada sumiu; só o planejado mudou."],
        ["Copia do núcleo em ISTAR e PCTC", "**Implementado e testado**", "119 testes em cada repositório; manifesto confere."],
        ["Bots rodando no Discord (botões, modais, seletor, comandos)", "**Não testado ao vivo**", "Só dá para confirmar depois do primeiro deploy."],
        ["Intents no portal, variáveis e volume no Railway", "**Depende do dono**", "Ações no painel do Discord e do Railway."],
        ["Envio dos repositórios ao GitHub", "**Bloqueado**", "A conta salva neste computador não tem escrita em ANUBIS, MINEISTAR, MINEPCTC e SONHEMINE (erro 403). Os commits estão prontos e locais."],
        ["Cortes na Anúbis", "**Parcial**", "Canais criados, julgamento ainda na Kiza."],
        ["Migrar os tíquetes de VULPUS e SONHE", "**Pendente (decisão do dono)**", "Fluxo pronto; falta decidir e preparar as pessoas."],
        ["Sites (SITESONHE, SITEISTAR, SITEPCTC)", "**Não construídos**", "Fora desta etapa."],
        ["ISTAR e PCTC em servidor real", "**Dormentes**", "Pedido do dono: só VULPUS e SONHE ativos por enquanto."],
    ], [5.4, 3.6, 7.4])

    # ------------------------------------------------------------------ 18
    g.cap("Problemas comuns")
    g.tabela(["Sintoma", "Causa provável", "O que fazer"], [
        ["Bot não sobe e fala de personalidade", "Falta categoria/humor em `frases.json`", "Leia a mensagem: ela lista exatamente o que falta."],
        ["Comando some ou dá «sem permissão»", "Falta o cargo ou o nível", "Confira `DONO_IDS` e os cargos de equipe; veja a auditoria."],
        ["Bot não vê ou não posta em canal da equipe", "O @everyone barrado vale para o bot também", "O motor já dá permissão própria ao bot; se o canal for antigo, dê «Ver canal» e «Enviar mensagens» ao cargo do bot."],
        ["Banco zerou depois de um deploy", "Sem Volume", "Monte o Volume em `DATA_DIR`."],
        ["Painel de status mostra «sem sinal»", "Segredo diferente ou `ANUBIS_URL` errada", "Confira `SEGREDO_<PROJETO>` na Solaris e `ANUBIS_SEGREDO` no projeto."],
        ["Botão do tíquete «falhou»", "Bot reiniciou com versão sem o botão", "Os botões voltam sozinhos; se persistir, rode `/tiquete painel` de novo."],
        ["Fórum virou canal de texto", "Servidor sem o recurso Comunidade", "Ligue Comunidade e crie o fórum, ou aceite o texto."],
        ["Mensagem inicial duplicada", "Rodou por script com banco novo (versão antiga)", "Já corrigido (`vincular`); apague a cópia à mão."],
    ], [4.8, 5.2, 6.4])

    # ------------------------------------------------------------------ 19
    g.cap("Glossário")
    g.tabela(["Palavra", "Quer dizer"], [
        ["**Bot / cog**", "Programa que atua no Discord / um módulo dele (um grupo de comandos)."],
        ["**Núcleo**", "A pasta `nucleo/`: código comum a todos os bots."],
        ["**Blueprint**", "A planta do servidor em JSON."],
        ["**Idempotente**", "Pode rodar de novo sem duplicar nem estragar."],
        ["**Simular**", "Mostrar o que seria feito, sem fazer."],
        ["**Backup / restaurar**", "Retrato do servidor antes de mexer / voltar a ele."],
        ["**Heartbeat**", "Sinal periódico de «estou vivo»."],
        ["**HMAC / nonce**", "Assinatura de mensagem com segredo / número usado uma única vez."],
        ["**Disjuntor**", "Para de tentar por um tempo quando o destino está fora, para não travar."],
        ["**Migração**", "Alteração numerada da estrutura do banco."],
        ["**Intent**", "Permissão que o bot pede ao Discord para receber certos eventos (membros, conteúdo de mensagem)."],
        ["**Volume**", "Disco que sobrevive aos deploys no Railway."],
        ["**Deploy**", "Subir uma versão nova do bot."],
        ["**Dormente**", "Pronto no código, mas não ligado em servidor real."],
        ["**Injeção de prompt**", "Tentativa de enganar a IA com «ignore suas regras»."],
        ["**Overwrite**", "Permissão específica de um canal para um cargo ou pessoa."],
        ["**Sobras**", "Canais sem uso, reunidos em categoria própria (nada é apagado)."],
    ], [4.0, 12.4])

    return g.salvar()


if __name__ == "__main__":
    print(main())
