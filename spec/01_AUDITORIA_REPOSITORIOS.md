# 01 — Auditoria dos Repositórios

Inventário e diagnóstico dos cinco projetos. A cobertura é das árvores completas + amostra relevante de implementações/scripts/licenças; **não** é inspeção linha a linha dos 782 arquivos nem execução dos motores.

## Inventário
| Repo | Sigla | Skills | Arquivos | Licença | Papel na arquitetura |
|---|---|---|---|---|---|
| pedrambuilds/youtube-agent-skill | P | 12 | 49 | MIT | Produção de conteúdo |
| jakeschincariol/youtube-agent-skill | J | 11 | 38 | MIT | Inteligência de crescimento/análise |
| ravsau/youtuber-skills | R | 14 | 36 | MIT | Estratégia editorial |
| social-media-skills/youtube-skill | S | 1 | 53 | MIT | SEO, transcrição e publicação |
| melvynx/video-agent-skills | M | 15 | 606 | MIT | Produção audiovisual e edição |
| **Total** | | **53** | **782** | | |

> 53 = diretórios de skills; há forte sobreposição. Não são 53 funcionalidades exclusivas.

## Diagnóstico por repositório
### Pedram (P)
Hooks/roteiros, humanização, ideias e outliers, retenção, SEO, thumbnails, comentários. Scripts Python + YouTube Studio. **Decisão:** aproveitar scripts e técnicas de análise, comparando com Jake.

### Jake (J)
11 skills + 6 scripts Python. Hookscore, roteiros narrativos, outliers do canal, título+thumbnail, cortes por transcrição, retenção, planejamento editorial. **Ressalva:** `hookscore.py` distingue hooks ruins de bons, mas não prevê desempenho com segurança. **Decisão:** aproveitar engenharia sem tratar heurística como garantia.

### Ravsau (R)
Posicionamento, oportunidades, embalagem, monetização, critérios de prontidão. `youtube-virality-gate` decide publicar/corrigir/descartar. **Decisão:** camada estratégica e de QA editorial.

### Social Media Skills (S)
Transcrição, busca de expressões, títulos/descrições, capítulos, legendas, quadros para thumbnail, validação de campos, upload em partes via WoopSocial. **Decisão:** pacote de publicação + validadores + transcrição; WoopSocial opcional.

### Melvynx (M)
short-editing, youtube-editing, clips, broll, studio-script, short-translate, publish, vox, codex-images, editing (roteador). Motor Node.js + Chromium + FFmpeg + Whisper.cpp. **Decisão:** base do motor, sem assumir que substitui editor profissional.

## Problemas a resolver
- Windows/Hermes: `~/.claude`, Bash, `find`, `awk`, PASS.
- Roteador `/editing` depende do Claude → reimplementar no Hermes.
- Treg, WoopSocial, ElevenLabs, Codex → opcionais.
- B-roll pode conter GPS → controlar metadados.
- Produção para clientes: adicionar gestão de clientes/marcas/versões/aprovações.

## Classificação (Fase 0)
| Código | Significado |
|---|---|
| A | Incorporar |
| B | Adaptar |
| C | Fundir |
| D | Reconstruir |
| E | Descartar |
