# Plataforma Audiovisual Inteligente — Hermes Agent

**Pacote de especificação técnica para construir, no Hermes Agent (Windows), uma plataforma de produção audiovisual coordenada por IA, com arquitetura híbrida (Melvynx + motor próprio), especialistas independentes e aprovação humana obrigatória para publicação.**

> **Regra central**: não copiar os 5 repositórios inteiros. Extrair capacidades, comparar implementações, selecionar a melhor por função, adaptar o aproveitável e construir camada própria para as lacunas — sempre com rastreabilidade até o arquivo de origem.

---

## Decisões Consolidadas

| Item | Decisão |
|------|---------|
| **Plataforma** | Hermes Agent |
| **Alcance** | Produção audiovisual completa (não só YouTube; inclui clientes/empresas) |
| **Autonomia** | Produção autônoma; publicação só com aprovação humana |
| **Arquitetura** | Híbrida: Diretor Executivo + 8 especialistas + skills compartilhadas |
| **Motor audiovisual** | Híbrido: Melvynx (referência) + motor próprio |
| **Executor** | FFmpeg (base), com adaptadores substituíveis |
| **Formato de edição** | Timeline própria, independente do motor |
| **Persistência** | SQLite + armazenamento de mídia + manifestos |
| **Ambiente** | Windows |

---

## Conteúdo do Pacote

### Documentação

| Arquivo | Finalidade |
|---------|------------|
| `01_AUDITORIA_REPOSITORIOS.md` | Diagnóstico dos cinco repositórios |
| `02_MATRIZ_DE_FUSAO.md` | Destino de cada skill/capacidade |
| `03_ARQUITETURA_HERMES.md` | Arquitetura de 6 camadas, agentes, motor, persistência |
| `04_FONTES_E_REPOSITORIOS_ORIGINAIS.md` | Guia: investigar/aproveitar/adaptar/unificar/desenvolver/descartar por repo |
| `05_PLANO_IMPLEMENTACAO.md` | Fases, ordem de construção, critérios de conclusão |
| `06_POLITICAS_E_TESTES.md` | Segurança, aprovações, QA, custos |
| `07_CONTRATOS_SOFTWARE.md` | Task/Result/Timeline/Project + estados |
| `08_PIPELINE_ANALISE_MIDIA.md` | Ingestão, transcrição, segmentação, índice semântico |
| `09_ESPECIFICACAO_MESTRA.md` | Visão consolidada end-to-end |
| `10_PROMPT_HERMES.md` | Instrução de execução para o Hermes desenvolver |

### Contratos (YAML/JSON)

| Arquivo | Finalidade |
|---------|------------|
| `architecture.yaml` | Camadas, componentes e responsabilidades |
| `agents.yaml` | Os 9 papéis (Diretor + 8 especialistas) |
| `permissions.yaml` | Níveis de autonomia e gates de aprovação |
| `skills_registry.yaml` | Registro de skills com origem/licença/status |
| `integration_matrix.yaml` | Mapa de integração dos 5 repositórios |
| `schemas/task_schema.json` | Contrato de tarefa entre agentes |
| `schemas/result_schema.json` | Contrato de retorno de tarefa |
| `schemas/timeline_schema.json` | Formato da timeline independente |
| `schemas/project_schema.json` | Manifesto do projeto |

> **Regra central**: **não copiar os 5 repositórios inteiros**. Extrair capacidades, comparar implementações, escolher a melhor por função, adaptar o aproveitável e construir camada própria para as lacunas — sempre com rastreabilidade até o arquivo de origem.

---

## 01 — Auditoria dos Repositórios

Inventário e diagnóstico dos cinco projetos. Cobertura das árvores completas + amostra relevante de implementações/scripts/licenças; **não** é inspeção linha a linha dos 782 arquivos nem execução dos motores.

### Inventário

| Repo | Sigla | Skills | Arquivos | Licença | Papel na arquitetura |
|------|-------|--------|----------|---------|----------------------|
| pedrambuilds/youtube-agent-skill | P | 12 | 49 | MIT | Produção de conteúdo |
| jakeschincariol/youtube-agent-skill | J | 11 | 38 | MIT | Inteligência de crescimento/análise |
| ravsau/youtuber-skills | R | 14 | 36 | MIT | Estratégia editorial |
| social-media-skills/youtube-skill | S | 1 | 53 | MIT | SEO, transcrição e publicação |
| melvynx/video-agent-skills | M | 15 | 606 | MIT | Produção audiovisual e edição |
| **Total** | | **53** | **782** | | |

> 53 = diretórios de skills; há forte sobreposição. Não são 53 funcionalidades exclusivas.

### Diagnóstico por Repositório

**Pedro (P)** — Hooks/roteiros, humanização, ideias e outliers, retenção, SEO, thumbnails, comentários. Scripts Python + YouTube Studio. **Decisão**: aproveitar scripts e técnicas de análise, comparando com Jake.

**Jake (J)** — 11 skills + 6 scripts Python. Hookscore, roteiros narrativos, outliers do canal, título+thumbnail, cortes por transcrição, retenção, planejamento editorial. **Ressalva**: `hookscore.py` distingue hooks ruins de bons, mas não prevê desempenho com segurança. **Decisão**: aproveitar engenharia sem tratar heurística como garantia.

**Ravsau (R)** — Posicionamento, oportunidades, embalagem, monetização, critérios de prontidão. `youtube-virality-gate` decide publicar/corrigir/descartar. **Decisão**: camada estratégica e de QA editorial.

**Social Media Skills (S)** — Transcrição, busca de expressões, títulos/descrições, capítulos, legendas, quadros para thumbnail, validação de campos, upload em partes via WoopSocial. **Decisão**: pacote de publicação + validadores + transcrição; WoopSocial opcional.

**Melvynx (M)** — short-editing, youtube-editing, clips, broll, studio-script, short-translate, publish, vox, codex-images, editing (roteador). Motor Node.js + Chromium + FFmpeg + Whisper.cpp. **Decisão**: base do motor, sem assumir que substitui editor profissional.

### Problemas aResolver

- Windows/Hermes: `~/.claude`, Bash, `find`, `awk`, PASS.
- Roteador `/editing` depende do Claude → reimplementar no Hermes.
- Treg, WoopSocial, ElevenLabs, Codex → opcionais.
- B-roll pode conter GPS → controlar metadados.
- Produção para clientes: adicionar gestão de clientes/marcas/versões/aprovações.

### Classificação (Fase 0)

| Código | Significado |
|--------|-------------|
| A | Incorporar |
| B | Adaptar |
| C | Fundir |
| D | Reconstruir |
| E | Descartar |

---

## 02 — Matriz de Fusão

Destino de cada skill/capacidade extraída dos 5 repositórios, com política de duplicidades e tratamento por repositório.

### Política de Incorporação

Cada skill extraída recebe um registro:

```yaml
skill_id: video_retention_analysis
name: Video Retention Analysis
category: analytics
origin_repository: jakeschincariol/youtube-agent-skill
original_skill: yt-retention
integration_method: adapted   # incorporate | adapted | merged | rebuilt | discarded
target_agent: analytics
dependencies: [transcript, video_segments]
permissions: { read_assets: true, modify_assets: false, publish: false }
license: MIT
status: pending_validation
```

### Tratamento de Duplicidades

Quando 2+ repos oferecem a mesma capacidade, cria-se **uma** skill consolidada com métodos complementares e indicação de origem de cada contribuição. Preserva-se a **capacidade**, não o nome/estrutura/implementação original.

### Licenças

Os cinco declaram MIT — reutilização e adaptação permitidas, preservando avisos de copyright. Verificar licenças de dependências e ativos de terceiros separadamente.

---

## 03 — Arquitetura Hermes

Arquitetura híbrida em **6 camadas**, com Diretor Executivo + 8 especialistas acionados sob demanda.

### 6 Camadas

1. **Orquestração** — Diretor Executivo (Hermes): interpreta, coordena, controla aprovações.
2. **Especialistas** — 8 domínios (pesquisa, estratégia, roteiro, arte, produção, edição, distribuição, análise).
3. **Serviços compartilhados** — Briefing, Planejamento, Gestão de projetos, Assets, Timeline, Aprovações, QA, Versionamento.
4. **Adaptadores e ferramentas** — Melvynx, FFmpeg, FFprobe, Python, Node.js, Whisper.cpp, Chromium, APIs.
5. **Persistência** — SQLite, mídia, manifestos, logs, cache, histórico de aprovações.
6. **Governança** — Segurança, isolamento de clientes, permissões, orçamento, aprovação humana, auditoria.

> A governança atravessa todas as camadas: nenhum especialista pode contornar permissões ou publicar sozinho.

### Os 8 Especialistas

| # | Especialista | Missão | Origem |
|---|------------|--------|--------|
| 01 | Pesquisa e Inteligência | Mercado, tendências, concorrência | R + P/J/M |
| 02 | Estratégia Editorial | Público, posicionamento, formato | R + P |
| 03 | Roteiro e Narrativa | Hooks, roteiros, cenas | J + P |
| 04 | Direção de Arte | Conceito visual, thumbnails, identidade | P + R |
| 05 | Produção Audiovisual | Captação, voz, imagens, B-roll | M |
| 06 | Edição e Pós | Montagem, legendas, áudio, render | M |
| 07 | Distribuição | Metadados, formatos, publicação | S + M |
| 08 | Análise e Otimização | Retenção, desempenho, QA | J + P + R |

### Fluxo end-to-end (10 Etapas)

Briefing → Pesquisa → Planejamento → Roteiro → Direção visual → Produção → Edição → Distribuição → Controle final → **Aprovação humana**.

### Motor Audiovisual Híbrido

| Componente | Responsabilidade |
|------------|------------------|
| Hermes | Decidir o que produzir |
| Camada própria | Converter decisões em timeline reproduzível |
| Melvynx | Fluxos de edição compatíveis |
| FFmpeg | Execução efetiva de vídeo/áudio |
| Node.js/Python | Orquestração, automação, análise |
| Whisper.cpp | Transcrição e sincronização |
| Chromium | Renderização de elementos visuais |

**Regra**: Hermes decide *o que*; motor executa *como*; QA verifica o resultado. FFmpeg executa, mas não decide a edição.

### Timeline Própria (Contrato Central)

Independente do motor. Suporta múltiplas faixas, cortes, velocidade, transições, sobreposições, legendas, imagens, animações, efeitos e diferentes proporções. Conceitos:

- **Asset** (arquivo)
- **Clip** (uso na timeline)
- **Cena** (unidade narrativa)

Ver `schemas/timeline_schema.json`.

### Interface Central de Execução

`inspect_media`, `transcribe`, `prepare_assets`, `build_timeline`, `render_preview`, `render_final`, `validate_output`. Adaptadores substituíveis (Melvynx, FFmpeg, Python, Media).

### Estrutura de Diretórios

```
AUDIOVISUAL_AI/
├── CORE/        director/ specialists/ standards/
├── SKILLS/      research strategy scripting visual_design production editing distribution analytics
├── TOOLS/       python node ffmpeg whisper image_generation audio integrations
├── DATA/        clients projects brand_kits templates knowledge_base
├── WORKSPACE/   active completed archived
├── OUTPUT/      videos shorts thumbnails audio documents
└── SYSTEM/      configuration logs tests manifests
```

### Organização por Projeto (Cliente)

```
WORKSPACE/CLIENTE_001/PRJ_0001/
├── 00_BRIEFING/ 01_RESEARCH/ 02_CREATIVE/ 03_PRE_PRODUCTION/
├── 04_ASSETS/ 05_TIMELINE/ 06_PREVIEWS/ 07_RENDER/
├── 08_QUALITY/ 09_APPROVALS/ 10_DELIVERY/
└── project_manifest.json
```

### Persistência (SQLite) — Tabelas

SQLite (banco embarcado, arquivo único) — leve, sem servidor, ideal para instalação local no Windows. O armazenamento de mídia pesada fica em disco; o SQLite guarda metadados, estados e histórico.

`orders, projects, tasks, agents, assets, scenes, timelines, timeline_clips, renders, approvals, publications, analytics, financial_entries, audit_logs`.

### Regras Obrigatórias de Dados

- Toda info operacional vinculada a `client_id`.
- Projetos com identificadores estáveis.
- Assets originais nunca sobrescritos.
- Timeline aprovada não é alterada silenciosamente.
- Aprovação identifica a versão exata aprovada.
- Publicação aponta para a versão aprovada que a originou.

### Camada de Geração de Mídia (Media Generation & Asset Intelligence)

Fornecedores intercambiáveis: GPT Image/Stability (imagem), Veo/Runway (vídeo), ElevenLabs (voz), Eleven Music/Stable Audio (música), Pexels/Pixabay (stock). Roteador escolhe por qualidade, consistência, aderência, custo por resultado aprovado, direitos e disponibilidade. Ver `schemas/project_schema.json` (visual_bible) e documento de políticas.

---

## 05 — Plano de Implementação

Construção progressiva no Hermes/Windows, com critérios objetivos para avançar de fase.

### Fases

| Fase | Entrega | Critério para Avançar |
|------|---------|----------------------|
| 1 | Arquitetura e contratos | Interfaces e responsabilidades definidas |
| 2 | Biblioteca de skills | Skills selecionadas, normalizadas e rastreadas |
| 3 | Comunicação dos agentes | Tarefas e respostas padronizadas |
| 4 | Persistência | Projetos, assets e histórico registrados |
| 5 | Motor audiovisual | Timeline + adaptador FFmpeg funcionais |
| 6 | Integração Melvynx | Operações validadas no Windows |
| 7 | Análise inteligente | Transcrição, segmentação e busca de trechos |
| 8 | QA e versionamento | Revisões e validações reproduzíveis |
| 9 | Operação comercial | Clientes, pedidos, custos, aprovações |
| 10 | Distribuição | Publicação autorizada e auditável |

### Ordem de Construção do Motor

| Ordem | Componente | Prioridade |
|-------|------------|------------|
| 1 | Formato de timeline e manifesto | Crítica |
| 2 | Interface central de execução | Crítica |
| 3 | Adaptador FFmpeg | Crítica |
| 4 | Gerenciamento de assets | Crítica |
| 5 | Adaptador Melvynx | Alta |
| 6 | Previews | Alta |
| 7 | Whisper + legendas | Alta |
| 8 | QA automatizado | Alta |
| 9 | Render multi-formato | Alta |
| 10 | Publicação | Posterior |

### Pré-requisitos Windows

- Python + deps
- Node.js 20+
- FFmpeg/FFprobe
- Chrome/Chromium
- Whisper.cpp (modelo/idioma)
- SQLite

### Renderização em 3 Níveis

Preview rápido (baixa) → Preview de revisão (intermediária) → Render final (entrega). Usar hashes para não re-renderizar cenas inalteradas.

### Testes de Aceitação (Sistema)

- Criar projeto comercial do briefing à entrega.
- Vídeo institucional usando material bruto.
- Versão vertical a partir de vídeo longo.
- Legendas sincronizadas.
- Corrigir uma cena sem reconstruir o projeto.
- Preservar versões anteriores.
- Bloquear publicação sem autorização.

### Testes do Motor (5 Produções)

1. Vídeo simples (imagens+narração+música+legendas).
2. Vídeo comercial (cenas+identidade+textos+B-roll).
3. Curto vertical 9:16.
4. Material bruto (organização/seleção/montagem).
5. Revisões (alterar cena, re-render, preservar versão).

### Testes da Camada de Geração

- Consistência de produto entre cenas.
- Institucional (real+IA).
- Locução multilíngue.
- Trilha com direitos.
- Fallback de fornecedor.

---

## 06 — Políticas e Testes

### Níveis de Autonomia

- **Nível 1 — Livre**: pesquisar, analisar, rascunhar, criar imagens, editar localmente, prévias, testes sem alterar originais.
- **Nível 2 — Aprovação**: substituir originais, alterar identidade aprovada, usar serviços pagos, enviar a externos, alterar contas.
- **Nível 3 — Autorização explícita**: publicar, agendar, responder comentários, excluir, alterações públicas.

> Aprovação é vinculada a operação + arquivo/conteúdo + conta + momento. Aprovar um vídeo para YouTube não autoriza versão para Instagram.

### Gates de Aprovação (5)

1. Briefing
2. Conceito+roteiro
3. Prévia
4. Material final
5. Publicação

### Trilha de Auditoria

Quem solicitou, qual agente executou, qual ferramenta, quais arquivos, qual aprovação liberou.

### Segurança

- Credenciais fora das instruções
- Logs
- Versões controladas
- Revisão de scripts
- Proteção contra prompt injection em mídia/páginas
- Skills de terceiros não são confiáveis por padrão

### Rights & Asset Compliance

Verificar origem, licença, uso comercial, restrições, atribuição, consentimento de imagem/voz, direitos de marca, restrições territoriais. **Asset com direitos desconhecidos = pendente, não liberado.**

### QA Automatizado

| Dimensão | Verificação |
|----------|-------------|
| Técnica | Resolução, FPS, codec, duração, integridade |
| Áudio | Volume, silêncio, clipping, sincronização |
| Visual | Quadros pretos, cenas ausentes, proporção |
| Editorial | Roteiro atendido, legendas, identidade, entregables |

Estados: `success, failed, pending, needs_review, rejected`. Geração concluída ≠ asset aprovado. `needs_review` permite entrega interna mas bloqueia publicação.

### Controle de Custos

Orçamento total, de geração, por categoria, por cena, tentativas, aprovados vs descartados. Otimizações: imagem animada em vez de vídeo; reaproveitar assets; previews de baixa resolução.

### Consistência Visual

`visual_bible.json` por projeto + identidade persistente por entidade (referências e restrições). Referências reduzem inconsistência, não garantem fidelidade.

---

## 07 — Contratos de Software

Eliminar dependência de mensagens livres: cada especialista recebe **tarefa estruturada** e devolve **resultado padronizado**. Schemas completos em `schemas/*.json`.

### Contrato de Tarefa (Task)

Campos: `task_id`, `project_id`, `client_id`, `requested_by`, `assigned_to`, `task_type`, `input`, `constraints`, `required_outputs`, `approval_required`, `status`.

Estados: `pending, running, completed, blocked, failed, cancelled, needs_approval`.

### Contrato de Resultado (Result)

Campos: `task_id`, `status`, `agent`, `outputs`, `decisions`, `warnings`, `assumptions`, `requires_human_approval`.

> `assumptions` separa fato de hipótese — o agente pode propor, não transformar suposição em fato.

### Timeline (Formato Próprio)

- `project_id`, `profile` (width, height, fps, audio_sample_rate).
- `tracks[]`: video | audio | subtitle, cada um com `clips[]`.
- Clip: `scene_id`, `asset`, `start`, `duration`, `source_in`, `effects`.
- Conceitos: Asset (arquivo), Clip (uso), Cena (narrativa). Ver `schemas/timeline_schema.json`.

### Project (Manifesto)

- `project_id`, `client`, `project_type`, `objective`, `target_audience`.
- `brand` (name, visual_identity, tone_of_voice).
- `deliverables[]` (type, platform, aspect_ratio, resolution).
- `workflow` (current_stage, approval_required, publication_approved).
- `assets` (source, generated, audio, exports).
- `visual_bible`, `approvals`, `versions`. Ver `schemas/project_schema.json`.

### Regras de Comunicação

- Todo resultado carrega `decisions`, `warnings`, `assumptions`.
- Erros/pendências retornam ao Diretor Executivo.
- Nenhum especialista publica ou sobrescreve originais.
- Cada material tem identificação de versão.

---

## 08 — Pipeline de Análise de Mídia

Antes de editar, o sistema compreende o material recebido sem exigir que alguém assista tudo.

### Pipeline

| Operação | Tecnologia Candidata | Resultado |
|----------|---------------------|-----------|
| Inspeção técnica | FFprobe | Duração, FPS, resolução, codecs |
| Extração de áudio | FFmpeg | Faixa para análise |
| Transcrição | Whisper.cpp | Texto + marcações temporais |
| Extração de quadros | FFmpeg | Amostras visuais |
| Reconhecimento de cenas | OpenCV | Mudanças de plano |
| Análise visual | Modelo multimodal | Descrição do conteúdo |
| Detecção de silêncio | FFmpeg/Python | Trechos sem fala |
| Organização | Python | Índice pesquisável |

> Tecnologias **candidatas**, não componentes instalados/testados neste projeto.

### Índice Semântico de Vídeos

Busca por significado (descrições de quadros + transcrições + metadados), não por nome de arquivo. Cada vídeo é dividido em segmentos pesquisáveis:

```json
{
  "asset_id": "VIDEO_001",
  "segments": [
    {"segment_id": "SEG_001", "start": 0, "end": 8.5,
     "description": "Funcionário operando máquina industrial",
     "visual_tags": ["fabrica", "producao", "maquinas"],
     "quality": {"sharpness": 0.91, "stability": 0.86}}
  ]
}
> Métricas numéricas são ilustrativas; exigem método de cálculo e calibração definidos.

### Biblioteca de Assets

Cada asset tem metadados: `asset_id`, `project_id`, `type`, `category`, `file`, `source` (provider/model/generation_id), `rights` (commercial_use, license, restrictions), `technical` (width, height, fps, duration), `references`, `status`.

Organização física: `ORIGINAL/ GENERATED/ STOCK/ VOICE/ MUSIC/ SOUND_EFFECTS/ REFERENCES/ APPROVED/ METADATA/`.

---

## 09 — Especificação Mestra

Visão consolidada end-to-end da plataforma.

### Objetivo

Receber uma solicitação comercial → pesquisar → planejar → roteirizar → produzir assets → editar → preparar distribuição → entregar para aprovação humana. Tudo coordenado pelo Diretor Executivo (Hermes), com 8 especialistas e biblioteca compartilhada.

### Camadas

Orquestração → Especialistas → Serviços → Adaptadores/Ferramentas → Persistência (SQLite) → Governança.

### Fluxo de Produção

1. **Briefing Inteligente** (classifica Confirmada / Hipótese / Pendente).
2. **Planejamento Criativo** (conceitos A/B/C, narrativa).
3. **Direção de Produção** (roteiro técnico, shot list, storyboard, asset plan, plano de áudio/edição).
4. **Geração/aquisição de assets** (roteador de fornecedores).
5. **Timeline própria** → motor híbrido → preview.
6. **QA** (técnica/áudio/visual/editorial).
7. **Aprovações humanas** (briefing → conceito → prévia → final → publicação).
8. **Entrega e versões**.

### Documentos Centrais por Projeto

`briefing.json`, `creative_plan.json`, `production_plan.json`, `timeline.json`, `visual_bible.json`, `project_manifest.json`.

### Contratos de Projeto (YAML)

```yaml
project:
  id: "PRJ-0001"
  client: "Cliente"
  project_type: "commercial_video"
  objective: "Apresentar produto"
  workflow: { current_stage: research, approval_required: true, publication_approved: false }
  deliverables:
    - { type: video, platform: youtube, aspect_ratio: "16:9", resolution: "1920x1080" }
    - { type: short_video, platform: instagram, aspect_ratio: "9:16", resolution: "1080x1920" }
```

### Regras Invioláveis

- Nenhum especialista publica sozinho.
- Originais nunca sobrescritos.
- Toda versão identificada.
- Fontes/licenças registradas.
- Publicação só com aprovação explícita vinculada à versão.

### Definição de Pronto

O sistema está pronto quando: produz pesquisa com fontes, estratégia com público, roteiro revisável, thumbnails coerentes, vídeo reproduzível, legendas sincronizadas, pacote de publicação completo, memória recupera versões corretas, orquestra sem duplicar e nunca publica sem autorização.

---

## 10 — Prompt de Execução para o Hermes

Instrução para o Hermes desenvolver a plataforma a partir deste pacote.

### Objetivo

Implementar, em fases, uma plataforma de produção audiovisual coordenada por IA com arquitetura híbrida (Melvynx + motor próprio), 8 especialistas e aprovação humana obrigatória antes de publicar.

### Ordem de Trabalho

1. Ler `architecture.yaml`, `agents.yaml`, `permissions.yaml`, `skills_registry.yaml`, `integration_matrix.yaml` e os 4 schemas em `schemas/`.
2. Implementar primeiro a **timeline própria** e o **adaptador FFmpeg** (contrato central).
3. Construir a camada de controle, depois o adaptador Melvynx (validar no Windows).
4. Implementar IPipeline de análise de mídia (FFprobe → Whisper → segmentação → índice).
5. Implementar QA automatizado e versionamento.
6. Implementar gates de aprovação e trilha de auditoria.
7. Só então integrar publicação (privada/não listada primeiro).

### Regras Obrigatórias

- Não copiar repositórios inteiros; extrair capacidades conforme `04_FONTES_E_REPOSITORIOS_ORIGINAIS.md`.
- Toda skill registrada em `skills_registry.yaml` com origem, licença e status.
- Não publicar nem sobrescrever originais sem aprovação.
- Ferramentas essenciais funcionam localmente; externos são opcionais/substituíveis.
- Usar `schemas/*.json` para validar tarefas, resultados, timelines e projetos.

### Critério de Aceite

Reproduzir um projeto do briefing à entrega, preservando versões, respeitando aprovações e bloqueando publicação sem autorização.

---

## Referências Cruzadas

- **Arquitetura**: `03_ARQUITETURA_HERMES.md` → `architecture.yaml`
- **Agentes**: `03_ARQUITETURA_HERMES.md` → `agents.yaml`
- **Permissões**: `06_POLITICAS_E_TESTES.md` → `permissions.yaml`
- **Skills**: `04_FONTES_E_REPOSITORIOS_ORIGINAIS.md` → `skills_registry.yaml`
- **Integração**: `02_MATRIZ_DE_FUSAO.md` → `integration_matrix.yaml`
- **Schemas**: `07_CONTRATOS_SOFTWARE.md` → `schemas/*.json`
- **Implementação**: `05_PLANO_IMPLEMENTACAO.md` → fases e ordem de construção
- **Execução**: `10_PROMPT_HERMES.md` → instrução detalhada de desenvolvimento