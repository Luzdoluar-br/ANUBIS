# ANÚBIS · a Matriz da rede

Repositório da **Solaris**, o bot do servidor ANÚBIS, e do **núcleo técnico** (`nucleo/`) que os bots dos outros projetos reutilizam.
Cada projeto continua com bot, banco, personalidade e configuração **próprios**: o núcleo é só código; nada de memória ou conversa é compartilhado.

| Projeto | Bot | Repositório | Estado |
| --- | --- | --- | --- |
| ANÚBIS (Matriz) | Solaris | este | no servidor, pronto para o Railway |
| VULPUS | Kiza | BotMine / SiteMine | no ar (não mudou, ganhou só `/rede publicar`) |
| SONHE | Madotsuki | SONHEMINE / SITESONHE | servidor montado; bot atual em `Projetos/bot` |
| ISTAR | Lua | MINEISTAR | pronto, **dormente** (não aplicado em servidor real) |
| PCTC | Sin / Wakamo | MINEPCTC | pronto, **dormente** |

## O que tem aqui
- `nucleo/`: configuração, banco SQLite com migrações, personalidade em arquivos, cérebro (contexto, crise, injeção), ponte assinada, saúde (`/health`), moderação, suporte (tíquetes, sugestões, denúncias), conversa, comunidade, setup do servidor, motor de estrutura (`/criarcanais`) e de organização.
- `bot/`: o que é só da Solaris (`projeto.json`, `blueprint.json`, personalidade, `cogs/ecossistema.py`).
- `tools/`: `aplicar_servidor.py` (monta um servidor pelo blueprint), `organizar_servidor.py` (reordena e separa sobras, com backup e desfazer), `sincronizar_nucleo.py` (copia o núcleo para MINEISTAR e MINEPCTC e prova que não divergiu).
- `tests/`: 135 testes (rodam sem Discord).
- `docs/PLANO_TECNICO.md`: decisões e arquitetura.

## Como rodar
```
pip install -r requirements-dev.txt
python -m pytest -q
```
Variáveis de ambiente (veja `.env.example`; nunca commite valores): `DISCORD_TOKEN`, `GUILD_ID`, `PROJETO`, `DATA_DIR`, `DONO_IDS`, `PORT`, `ANUBIS_URL`, `ANUBIS_SEGREDO`, `ANUBIS_SITE_URL`, `ANUBIS_SITE_SEGREDO` (campanhas de parceria; só na Solaris), `IA_PROVEDOR`, `IA_API_KEY`, `IA_MODELO`. A Solaris ainda lê `SEGREDO_VULPUS`, `SEGREDO_ISTAR`, `SEGREDO_SONHE`, `SEGREDO_PCTC`.

## Railway
`railway.json` já define `python bot/main.py` e reinício em falha. Crie um **volume** e aponte `DATA_DIR` para ele (o banco fica lá). No portal do Discord, ligue os intents **Server Members** e **Message Content**.

## Central de Atendimento (tíquetes de toda a rede)
`/tiquete painel` publica o botão. Quem toca escolhe a comunidade (VULPUS, SONHE ou ANÚBIS), preenche o formulário e o canal nasce na categoria daquela comunidade, visível só para a pessoa e para a equipe dela (cargos `🦊 VULPUS · Equipe`, `🌙 SONHE · Equipe`). As comunidades vêm de `tiquetes_comunidades` em `bot/projeto.json`.
**Chat interno:** cada tíquete nasce com um tópico privado (`interno-N`) dentro do canal. Só a equipe vê (cargo com *Gerenciar tópicos*); quem abriu o tíquete não vê nem é avisado. Quem assume o tíquete entra no tópico; ao fechar, ele é arquivado e vai junto na transcrição. Desligue com `tiquete_interno` = `0` na config.
Os tíquetes da VULPUS e do SONHE continuam nos próprios servidores até o dono decidir migrar (a pessoa precisa estar no servidor da Anúbis e a equipe precisa receber o cargo lá).

## Organizar um servidor que já existe
```
DISCORD_TOKEN=... python tools/organizar_servidor.py --plano plano.json --guild ID            # simula
DISCORD_TOKEN=... python tools/organizar_servidor.py --plano plano.json --guild ID --aplicar  # aplica e grava backup
DISCORD_TOKEN=... python tools/organizar_servidor.py --restaurar backups/backup-organizacao-....json --guild ID --aplicar
```
Nunca apaga nem renomeia. Move só os canais listados no plano; ao mover pode sincronizar a permissão com a categoria nova, e o backup guarda a original. Planos usados: `bot/organizacao.json` (Anúbis), `SONHEMINE/discord/estrutura/organizacao.json`, `BotMine/docs/organizacao/plano-vulpus.json`.

## O que está provado e o que não está
- **Testado:** o motor de estrutura e de organização (com servidor simulado), tíquetes por comunidade, personalidade, contexto, ponte, moderação, sincronia do núcleo.
- **Aplicado e relido no Discord real:** estrutura dos servidores ANÚBIS, SONHE e VULPUS (organização).
- **Não testado ao vivo:** o comportamento dos bots dentro do Discord (botões, modais, seletor), os intents no portal e o Railway; só dá para confirmar depois do primeiro deploy.
