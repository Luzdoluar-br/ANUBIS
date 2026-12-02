# ANÚBIS — Plano técnico

Versão 1 · 02/12/2026 · escrito antes de qualquer implementação.

## 1. Auditoria (o que existe de verdade)

Feita só com leitura: API do Discord (cada bot consulta os próprios servidores), `git ls-remote` e as pastas locais.

| Item | Achado |
| --- | --- |
| Repositórios `Luzdoluar-br` | Só **BotMine** (bot VULPUS, Python) e **SiteMine** (site estático) têm código. `ANUBIS`, `MINEISTAR`, `SITEISTAR`, `SITESONHE`, `SITEPCTC`, `MINEPCTC` estão **vazios**. `SONHEMINE` está vazio no GitHub, mas existe localmente com 1 commit (gerador do Subúrbio, Minecraft) **ainda não enviado**. |
| SONHE já tem bot | `Projetos/bot` (remote `neyokashida-cpu/bot`): 3.390 linhas, 33 commits, Madotsuki com `persona.py` próprio, cogs de greet, verificação, tickets, bridge Minecraft, economia, vinculação. **Não é do zero.** |
| Tokens | Os 5 do prompt autenticam: Solaris, Kiza, Lua, Madotsuki e Wakamo (cargo "Sin"). Um valor antigo que aparece no histórico da conversa já é inválido (401). Os 4 bots novos/atuais têm **Administrador** no servidor próprio. |
| Servidor **Anúbis** (`1577418639995576441`) | Vazio: 2 categorias, `geral`, 1 voz. Cargos: `@everyone` e `Solaris`. |
| Servidor **ISTAR** (`1577048595503386687`) | Vazio, mesmo modelo. Bot no servidor: **Lua**. |
| Servidor **PCTC** (`1577048187888476381`) | Vazio, mesmo modelo. Bot no servidor: **Wakamo** (cargo "Sin 🩸"). |
| Servidor **SONHE** (`1533795652600070174`) | Já estruturado: 7 categorias, ~35 canais, ~25 cargos, com cargos "ANÚBIS", "Direção", "Guarda", "Silenciado". Bot: **Madotsuki**. |
| Fora do escopo | A Kiza também está em 3 servidores de terceiros e a **Lua está no servidor de trabalho "Campinense — TI"**. **Não serão tocados.** |
| Dono | O mesmo usuário (`1532908192269602958`) é dono dos 5 servidores. |

### Três correções a pedidos anteriores (decididas pelo que é mais claro)

1. **"Lua exclusiva do SONHE"** contradiz o servidor real e o primeiro prompt (Lua = ISTAR, Madotsuki = SONHE). Aplico **Lua = ISTAR** e **Madotsuki = SONHE**. A troca é só configuração (`projeto.json`).
2. **SONHE "do zero"** destruiria um bot que já funciona. Aplico **preservar e integrar**: a Madotsuki mantém `persona.py`, banco e cogs; ganha só um cliente de ponte (cog novo).
3. **Lua no servidor da Campinense**: recomendo tirar a Lua de lá (misturar bot pessoal com servidor de trabalho). Não mexo.

## 2. Arquitetura

```
              ┌────────────────────────────┐
              │  ANÚBIS-MATRIZ · Solaris   │  repo ANUBIS
              │  ponte (HTTP, HMAC) + painel│
              └──────▲──────▲──────▲───────┘
        heartbeat/   │      │      │   eventos assinados (HMAC-SHA256)
         eventos     │      │      │
        ┌────────────┘   ┌──┘      └────────────┐
   VULPUS·Kiza      ISTAR·Lua   SONHE·Madotsuki   PCTC·Sin
   (BotMine,        (MINEISTAR)  (bot existente)  (MINEPCTC)
    inalterada)
```

- **Núcleo técnico compartilhado** (`nucleo/`, Python): vive no repo ANUBIS e é **copiado (vendored)** para cada bot por `tools/sincronizar_nucleo.py`, com teste que falha se a cópia divergir. Motivo: cada bot sobe do próprio repo no Railway **sem depender de outro repositório**; uma queda ou quebra no ANUBIS não derruba os outros.
- **Instâncias independentes:** token, banco SQLite (`DATA_DIR`), prompt, histórico, memória, configuração e serviço Railway próprios. **Nada de memória, conversa ou contexto compartilhado.** A ligação entre eles é a **narrativa** (cada personagem cita a Anúbis do jeito dela) e a **ponte técnica** (só status e eventos de operação, nunca dados de usuários).
- **Ponte:** cada bot manda a cada 60 s um *heartbeat* assinado (`projeto`, `versao`, `ping`, `uptime`) e eventos de operação (`bot_online`, `erro_grave`, `alerta_raid`). A Solaris valida a assinatura, guarda o último estado e publica o painel de disponibilidade. Falha de rede: o bot segue funcionando (timeout 5 s, 3 tentativas com recuo, disjuntor de 5 min). Mensagens com mais de 120 s ou repetidas são recusadas (anti-reenvio).
- **Isolamento de dados:** a ponte só aceita campos de uma lista fixa; texto livre, nomes ou IDs de usuário são recusados.

### Núcleo (módulos)

| Módulo | Função |
| --- | --- |
| `config` | variáveis de ambiente, validação, **nunca** imprime segredo |
| `banco` | aiosqlite + migrações numeradas |
| `personalidade` | lê `personalidades/<nome>/` (prompt.md, vocabulario.json, frases.json); recarrega sem reiniciar (`/personalidade recarregar`) |
| `cerebro` | intenção → humor → memória curta por canal/usuário (só deste bot) → resposta; IA opcional (`IA_API_KEY`), com fallback sem IA; filtro de segurança |
| `moderacao` | avisar, silenciar, expulsar, banir, histórico, hierarquia, auditoria |
| `suporte` | tíquetes (botão), sugestões, denúncias (formulário → canal privado da equipe) |
| `boas_vindas` | entrada e saída com texto da personalidade |
| `estrutura` | aplica o **blueprint** do servidor: reaproveita o que existe, cria o que falta, **nunca apaga**, simula antes (`--simular`) |
| `ponte` | cliente e servidor HMAC |
| `saude` | `/healthz` para o Railway |

## 3. Repositórios

| Repo | Conteúdo | Estado |
| --- | --- | --- |
| `ANUBIS` | Solaris + `nucleo/` canônico + ponte + docs + testes | criar |
| `MINEISTAR` | Lua (bot) | criar |
| `MINEPCTC` | Sin/Wakamo (bot) | criar |
| `SONHEMINE` | Minecraft (gerador do Subúrbio) | **não tocar**; só enviar o commit local quando o dono decidir |
| bot SONHE (`neyokashida-cpu/bot`) | Madotsuki | adicionar cog da ponte, sem reescrever |
| `BotMine` / `SiteMine` | Kiza / site VULPUS | **inalterados** (integração opcional depois) |
| `SITEISTAR`, `SITESONHE`, `SITEPCTC` | sites | fase 3 |

Estrutura de cada bot:

```
bot/ (main.py, projeto.json, cogs/, personalidades/<nome>/, blueprint.json)
nucleo/ (cópia)       tests/        railway.json   requirements.txt
.env.example          README.md ARCHITECTURE.md COMMANDS.md ENVIRONMENT.md DEPLOYMENT.md DATABASE.md SECURITY.md COESAO_E_COERENCIA.md CHANGELOG.md
```

## 4. Dependências (nenhuma nova no projeto)

`discord.py==2.6.4`, `aiosqlite==0.21.0`, `aiohttp`, `python-dotenv==1.1.1`, `tzdata`. IA via `aiohttp` direto (sem SDK). Testes: `pytest` (+ `pytest-asyncio` não é usado; os testes usam `asyncio.run`).

## 5. Variáveis de ambiente (nomes definidos aqui)

Todo bot: `DISCORD_TOKEN`, `GUILD_ID`, `DATA_DIR` (volume), `PROJETO` (`anubis|istar|sonhe|pctc`), `DONO_IDS`, `LOG_LEVEL`, `PORT`, `ANUBIS_URL`, `ANUBIS_SEGREDO` (HMAC deste projeto), `IA_PROVEDOR`, `IA_API_KEY`, `IA_MODELO` (as três de IA são opcionais).
Solaris, além disso: `SEGREDO_VULPUS`, `SEGREDO_ISTAR`, `SEGREDO_SONHE`, `SEGREDO_PCTC`.
**Segredos só no Railway.** Nada em código, commit, log ou documento. Os testes locais pegam o token na sessão, só em memória.

## 6. Servidores (blueprints)

Regras: nunca excluir; reaproveitar por nome normalizado; permissões mínimas; áreas da equipe privadas; cargo da equipe sem `Administrador` (só o dono). Detalhe no `blueprint.json` de cada projeto.

- **Anúbis (Solaris):** `RECEPÇÃO` (boas-vindas, regras, anúncios), `CENTRAL` (painel-do-ecossistema, status-dos-projetos, mural), `COMUNIDADE` (conversa, ideias, mídias), `VOZ`, `EQUIPE` privada (comando, logs, auditoria, denúncias, sugestões-revisão). Cargos: Anúbis (dono), Guardião, Moderador, Membro, Silenciado.
- **ISTAR (Lua):** tema mais solto, urbano e noturno, em tom casual (recepção, "rua" para conversa, "esquina" para ideias, "arquivo" para sugestões), equipe privada.
- **PCTC (Sin):** tema elegante e intenso (recepção, "salão", "cartas" para sugestões, "juramentos" para regras), equipe privada.
- **SONHE (Madotsuki):** estrutura existente mantida; só **auditar** e propor ajustes (canal de status da ponte, se o dono quiser).

## 7. Qualidade (a cada etapa)

Registro em `COESAO_E_COERENCIA.md`: objetivo atendido? nomes, permissões e comandos coerentes? duplicação? algo só simulado? dependência faltando? a documentação bate com o código? Cada funcionalidade é classificada: **implementada e testada**, **implementada e não testada**, **parcial**, **pendente**, **bloqueada por dependência**.
Testes: unidade, banco, permissões, ponte (assinatura, reenvio, falha), estrutura (idempotência e "nunca apaga" com Discord simulado), cérebro (isolamento de memória). Sem acesso ao Discord real nos testes automáticos; a aplicação real é conferida relendo o servidor depois.

## 8. Etapas

1. Núcleo + testes (config, banco, personalidade, cérebro, moderação, suporte, estrutura, ponte, saúde).
2. Solaris (ponte servidora, painel, comandos) + estrutura do servidor Anúbis.
3. Lua e Sin (personalidade, blueprint, comandos próprios) + estrutura dos dois servidores.
4. Madotsuki: cog da ponte no bot existente.
5. Aplicar blueprints nos servidores reais (simular → aplicar → reler e conferir).
6. Enviar aos repositórios com `railway.json`; o dono liga o Railway com as variáveis.
7. Sites (fase 3), depois da validação dos bots.

## 9. Riscos conhecidos

- A ponte só vale depois que o Railway tiver as variáveis e a URL da Solaris.
- Sem `IA_API_KEY` as personalidades usam o motor de contexto sem IA (menos livre).
- O que depende do Discord real (permissões finas, limites de taxa) só se confirma aplicando.
- Os tokens foram colados em texto: devem ser girados depois dos testes (o dono já avisou).
