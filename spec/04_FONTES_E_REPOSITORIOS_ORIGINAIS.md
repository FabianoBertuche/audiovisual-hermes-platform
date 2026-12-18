# 04 — Fontes e Repositórios Originais

Guia operacional para o Hermes: **o que investigar, aproveitar, adaptar, unificar, desenvolver do zero e descartar** em cada repositório. Cada decisão deve ser rastreável até o arquivo de origem.

## Regra central
Não copiar os cinco repositórios inteiros. Extrair capacidades, comparar implementações, selecionar a melhor por função, adaptar o aproveitável e construir camada própria para as lacunas.

## Pedro — pedrambuilds/youtube-agent-skill
- **Investigar:** os 12 `SKILL.md`; scripts Python de thumbnail/SEO/comentários; dependências; caminhos de execução.
- **Aproveitar:** geração de hooks/roteiros, humanização, extração/composição de thumbnail, análise de retenção, SEO.
- **Adaptar:** comandos Claude → Hermes; caminhos de arquivo; remover dependência de YouTube Studio onde possível.
- **Unificar:** roteiro (com Jake), retenção (com Jake/Ravsau), thumbnails (com Ravsau).
- **Desenvolver do zero:** integração com a timeline própria (não possui).
- **Descartar:** qualquer script atrelado a serviço pago essencial sem alternativa.

## Jake — jakeschincariol/youtube-agent-skill
- **Investigar:** os 6 scripts Python (`hookscore.py`, retenção, outliers, título+thumbnail, cortes por transcrição), templates, instruções.
- **Aproveitar:** engenharia dos scripts de análise, detecção de outliers, geração conjunta título+thumbnail, lista de cortes por transcrição.
- **Adaptar:** ressalva metodológica do hookscore (não prometer previsão de desempenho); portar para Python 3 no Windows.
- **Unificar:** retenção e roteiro com Pedro/Ravsau.
- **Desenvolver do zero:** orquestração via Hermes (hoje depende de Claude Code).
- **Descartar:** métricas heurísticas apresentadas como garantia.

## Ravsau — ravsau/youtuber-skills
- **Investigar:** 14 skills; `youtube-virality-gate`, `youtube-lane`, packaging, monetização.
- **Aproveitar:** estratégia editorial, posicionamento, oportunidades, embalagem, critérios de prontidão, monetização.
- **Adaptar:** instruções de fluxo para o contrato de tarefas Hermes.
- **Unificar:** embalagem (referência principal) com Pedro/Jake.
- **Desenvolver do zero:** ligação direta com o motor audiovisual.
- **Descartar:** conteúdo puramente educacional sem função operacional.

## Social Media Skills — social-media-skills/youtube-skill
- **Investigar:** mecanismo de upload em partes, dependências do WoopSocial, testes, validadores de campos, transcrição.
- **Aproveitar:** gerador de pacote de publicação, validadores de metadados, transcrição, legendas, capítulos.
- **Adaptar:** WoopSocial → adaptador opcional (não dependência obrigatória); publicação sempre com aprovação.
- **Unificar:** metadados com Pedro/Jake; transcrição com Melvynx.
- **Desenvolver do zero:** publicação nativa via YouTube Data API como alternativa.
- **Descartar:** rotas de publicação automática sem gate humano.

## Melvynx — melvynx/video-agent-skills
- **Investigar:** motor de renderização (Node.js/Chromium/FFmpeg/Whisper.cpp), `editing` (roteador), `youtube-editing`, `short-editing`, `clips`, `broll`, `vox`, `studio-script`, `codex-images`, `short-translate`, configs e exemplos.
- **Aproveitar:** motor de edição, B-roll, clips, animações (vox), tradução/dublagem, renderização.
- **Adaptar:** validar no Windows (Node 20+, FFmpeg, Whisper, Chromium); desacoplar do roteador Claude; encapsular como adaptador.
- **Unificar:** planejamento de edição com Jake/Ravsau.
- **Desenvolver do zero:** timeline própria e camada de controle acima do motor.
- **Descartar:** `steal` (direitos autorais) e `pourquoi-acheter-editing-ia-pro` (promocional).

## Política de incorporação (registro por skill)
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

## Tratamento de duplicidades
Quando 2+ repos oferecem a mesma capacidade, cria-se **uma** skill consolidada com métodos complementares e indicação de origem de cada contribuição. Preserva-se a **capacidade**, não o nome/estrutura/implementação original.

## Licenças
Os cinco declaram MIT — reutilização e adaptação permitidas, preservando avisos de copyright. Verificar licenças de dependências e ativos de terceiros separadamente.
