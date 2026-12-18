# 07 — Contratos de Software

Eliminar dependência de mensagens livres: cada especialista recebe **tarefa estruturada** e devolve **resultado padronizado**. Schemas completos em `schemas/*.json`.

## Contrato de Tarefa (Task)
Campos: `task_id`, `project_id`, `client_id`, `requested_by`, `assigned_to`, `task_type`, `input`, `constraints`, `required_outputs`, `approval_required`, `status`.

Estados: `pending, running, completed, blocked, failed, cancelled, needs_approval`.

## Contrato de Resultado (Result)
Campos: `task_id`, `status`, `agent`, `outputs`, `decisions`, `warnings`, `assumptions`, `requires_human_approval`.

> `assumptions` separa fato de hipótese — o agente pode propor, não transformar suposição em fato.

## Timeline (formato próprio)
- `project_id`, `profile` (width, height, fps, audio_sample_rate).
- `tracks[]`: video | audio | subtitle, cada um com `clips[]`.
- Clip: `scene_id`, `asset`, `start`, `duration`, `source_in`, `effects`.
- Conceitos: Asset (arquivo), Clip (uso), Cena (narrativa). Ver `schemas/timeline_schema.json`.

## Project (manifesto)
- `project_id`, `client`, `project_type`, `objective`, `target_audience`.
- `brand` (name, visual_identity, tone_of_voice).
- `deliverables[]` (type, platform, aspect_ratio, resolution).
- `workflow` (current_stage, approval_required, publication_approved).
- `assets` (source, generated, audio, exports).
- `visual_bible`, `approvals`, `versions`. Ver `schemas/project_schema.json`.

## Regras de comunicação
- Todo resultado carrega `decisions`, `warnings`, `assumptions`.
- Erros/pendências retornam ao Diretor Executivo.
- Nenhum especialista publica ou sobrescreve originais.
- Cada material tem identificação de versão.
