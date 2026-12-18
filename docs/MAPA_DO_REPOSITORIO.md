# Mapa do repositório

## Raiz

| Caminho | Finalidade |
|---|---|
| `avp/` | Motor Python da plataforma |
| `avp/cli.py` | Comandos `avp` (project, timeline, render, qa, approve, publish, analyze, audit, versions) |
| `avp/contracts.py` | Validação JSON Schema + semântica (sobreposição, duração, volume, assets) |
| `avp/timeline.py` | Modelo Asset/Clip/Cena e timeline independente de motor |
| `avp/ffmpeg_adapter.py` | Execução FFmpeg, cache por plan_hash, probe/validação de saída, legendas queimadas |
| `avp/melvynx_adapter.py` | Contrato do adaptador Melvynx (não executável sem CLI verificada) |
| `avp/analysis.py` | FFprobe, extração de áudio, detecção de cenas, quadros, transcrição opcional, índice |
| `avp/qa.py` | QA técnico/áudio/visual/editorial e estados |
| `avp/approvals.py` | 5 gates, aprovação por hash+conta, auditoria |
| `avp/publishing.py` | Publicação dry-run/real bloqueada sem gate e credencial |
| `avp/versioning.py` | SHA-256, snapshots imutáveis, registros de versão |
| `avp/db.py` | SQLite com as 13 tabelas do spec |
| `avp/project.py` | Projeto, manifesto, assets, timeline, render, QA |
| `tests/` | Testes de contratos, timeline, FFmpeg, QA, aprovações, e2e e CLI |
| `schemas/` | Contratos JSON do spec (task/result/timeline/project) |
| `contracts/` | YAMLs de arquitetura, agentes, permissões, matriz e skills do spec |
| `spec/` | Documentos 00–10 originalmente fornecidos |
| `skills/registry.yaml` | Skills consolidadas com procedência e licença |
| `examples/` | Briefing de exemplo |
| `docs/` | Mapa, rastreabilidade, adaptadores, status de implementação |

## Ciclo de uso no código

1. `Project.create` → estrutura + `project_manifest.json` + SQLite + agentes semente.
2. `Project.add_asset` → cópia em `04_ASSETS/<categoria>/originals|generated`, SHA-256, audit.
3. `Project.save_timeline` → valida schema/semântica/assets, grava `05_TIMELINE/timeline_vNN.json`,
   insere `timelines`/`timeline_clips`, registra versão.
4. `Project.render` → FFmpeg com resolver de assets, cache, grava `07_RENDER`, `renders`,
   versão, audit.
5. `Project.qa` → `avp/qa.py`, grava `08_QUALITY/qa_*.json`, atualiza manifesto.
6. `ApprovalService.request/decide` → `approvals`, audit, e no gate `publication` atualiza
   `workflow.publication_approved` (só a aprovação humana).
7. `PublishingAdapter.publish` → exige gate + hash + conta; grava `publications`
   (`dry_run` ou `published` via sender) e audit.

## Convenções

- Caminhos absolutos no manifesto/banco; assets referenciados por ID `AST-####` na timeline.
- Timestamps ISO-8601 UTC (`utc_now`).
- Nada de sobrescrita: `versioning.copy_immutable` falha se o destino existir com conteúdo diferente.
- Erros de domínio em `avp/errors.py`; CLI mapeia para código 1 (2 em QA `needs_review`).