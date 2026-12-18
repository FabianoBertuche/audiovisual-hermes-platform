# 09 — Especificação Mestra

Visão consolidada end-to-end da plataforma.

## Objetivo
Receber uma solicitação comercial → pesquisar → planejar → roteirizar → produzir assets → editar → preparar distribuição → entregar para aprovação humana. Tudo coordenado pelo Diretor Executivo (Hermes), com 8 especialistas e biblioteca compartilhada.

## Camadas
Orquestração → Especialistas → Serviços → Adaptadores/Ferramentas → Persistência (SQLite) → Governança.

## Fluxo de produção
1. Briefing Inteligente (classifica Confirmada / Hipótese / Pendente).
2. Planejamento Criativo (conceitos A/B/C, narrativa).
3. Direção de Produção (roteiro técnico, shot list, storyboard, asset plan, plano de áudio/edição).
4. Geração/aquisição de assets (roteador de fornecedores).
5. Timeline própria → motor híbrido → preview.
6. QA (técnica/áudio/visual/editorial).
7. Aprovações humanas (briefing → conceito → prévia → final → publicação).
8. Entrega e versões.

## Documentos centrais por projeto
`briefing.json`, `creative_plan.json`, `production_plan.json`, `timeline.json`, `visual_bible.json`, `project_manifest.json`.

## Contratos de projeto (YAML)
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

## Regras invioláveis
- Nenhum especialista publica sozinho.
- Originais nunca sobrescritos.
- Toda versão identificada.
- Fontes/licenças registradas.
- Publicação só com aprovação explícita vinculada à versão.

## Definição de pronto
O sistema está pronto quando: produz pesquisa com fontes, estratégia com público, roteiro revisável, thumbnails coerentes, vídeo reproduzível, legendas sincronizadas, pacote de publicação completo, memória recupera versões corretas, orquestra sem duplicar e nunca publica sem autorização.
