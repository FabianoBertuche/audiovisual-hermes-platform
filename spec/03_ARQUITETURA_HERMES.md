# 03 — Arquitetura Hermes

Arquitetura híbrida em **6 camadas**, com Diretor Executivo + 8 especialistas acionados sob demanda.

## 6 camadas
1. **Orquestração** — Diretor Executivo (Hermes): interpreta, coordena, controla aprovações.
2. **Especialistas** — 8 domínios (pesquisa, estratégia, roteiro, arte, produção, edição, distribuição, análise).
3. **Serviços compartilhados** — Briefing, Planejamento, Gestão de projetos, Assets, Timeline, Aprovações, QA, Versionamento.
4. **Adaptadores e ferramentas** — Melvynx, FFmpeg, FFprobe, Python, Node.js, Whisper.cpp, Chromium, APIs.
5. **Persistência** — SQLite, mídia, manifestos, logs, cache, histórico de aprovações.
6. **Governança** — Segurança, isolamento de clientes, permissões, orçamento, aprovação humana, auditoria.

> A governança atravessa todas as camadas: nenhum especialista pode contornar permissões ou publicar sozinho.

## Os 8 especialistas
| # | Especialista | Missão | Origem |
|---|---|---|---|
| 01 | Pesquisa e Inteligência | Mercado, tendências, concorrência | R + P/J/M |
| 02 | Estratégia Editorial | Público, posicionamento, formato | R + P |
| 03 | Roteiro e Narrativa | Hooks, roteiros, cenas | J + P |
| 04 | Direção de Arte | Conceito visual, thumbnails, identidade | P + R |
| 05 | Produção Audiovisual | Captação, voz, imagens, B-roll | M |
| 06 | Edição e Pós | Montagem, legendas, áudio, render | M |
| 07 | Distribuição | Metadados, formatos, publicação | S + M |
| 08 | Análise e Otimização | Retenção, desempenho, QA | J + P + R |

## Fluxo end-to-end (10 etapas)
Briefing → Pesquisa → Planejamento → Roteiro → Direção visual → Produção → Edição → Distribuição → Controle final → **Aprovação humana**.

## Motor audiovisual híbrido
| Componente | Responsabilidade |
|---|---|
| Hermes | Decidir o que produzir |
| Camada própria | Converter decisões em timeline reproduzível |
| Melvynx | Fluxos de edição compatíveis |
| FFmpeg | Execução efetiva de vídeo/áudio |
| Node.js/Python | Orquestração, automação, análise |
| Whisper.cpp | Transcrição e sincronização |
| Chromium | Renderização de elementos visuais |

**Regra:** Hermes decide *o que*; motor executa *como*; QA verifica o resultado. FFmpeg executa, mas não decide a edição.

## Timeline própria (contrato central)
Independente do motor. Suporta múltiplas faixas, cortes, velocidade, transições, sobreposições, legendas, imagens, animações, efeitos e diferentes proporções. Conceitos: **Asset** (arquivo), **Clip** (uso na timeline), **Cena** (unidade narrativa). Ver `schemas/timeline_schema.json`.

## Interface central de execução
`inspect_media`, `transcribe`, `prepare_assets`, `build_timeline`, `render_preview`, `render_final`, `validate_output`. Adaptadores substituíveis (Melvynx, FFmpeg, Python, Media).

## Estrutura de diretórios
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

## Organização por projeto (cliente)
```
WORKSPACE/CLIENTE_001/PRJ_0001/
├── 00_BRIEFING/ 01_RESEARCH/ 02_CREATIVE/ 03_PRE_PRODUCTION/
├── 04_ASSETS/ 05_TIMELINE/ 06_PREVIEWS/ 07_RENDER/
├── 08_QUALITY/ 09_APPROVALS/ 10_DELIVERY/
└── project_manifest.json
```

## Persistência (SQLite) — tabelas

> SQLite (banco embarcado, arquivo único) — leve, sem servidor, ideal para instalação local no Windows. O armazenamento de mídia pesada fica em disco; o SQLite guarda metadados, estados e histórico.
`orders, projects, tasks, agents, assets, scenes, timelines, timeline_clips, renders, approvals, publications, analytics, financial_entries, audit_logs`.

### Regras obrigatórias de dados
- Toda info operacional vinculada a `client_id`.
- Projetos com identificadores estáveis.
- Assets originais nunca sobrescritos.
- Timeline aprovada não é alterada silenciosamente.
- Aprovação identifica a versão exata aprovada.
- Publicação aponta para a versão aprovada que a originou.

## Camada de geração de mídia (Media Generation & Asset Intelligence)
Fornecedores intercambiáveis: GPT Image/Stability (imagem), Veo/Runway (vídeo), ElevenLabs (voz), Eleven Music/Stable Audio (música), Pexels/Pixabay (stock). Roteador escolhe por qualidade, consistência, aderência, custo por resultado aprovado, direitos e disponibilidade. Ver `schemas/project_schema.json` (visual_bible) e documento de políticas.
