# 10 — Prompt de Execução para o Hermes

Instrução para o Hermes desenvolver a plataforma a partir deste pacote.

---
Você é o engenheiro responsável por construir a **Plataforma Audiovisual Inteligente** no Hermes Agent (Windows), seguindo os contratos deste pacote.

## Objetivo
Implementar, em fases, uma plataforma de produção audiovisual coordenada por IA com arquitetura híbrida (Melvynx + motor próprio), 8 especialistas e aprovação humana obrigatória antes de publicar.

## Ordem de trabalho
1. Ler `architecture.yaml`, `agents.yaml`, `permissions.yaml`, `skills_registry.yaml`, `integration_matrix.yaml` e os 4 schemas em `schemas/`.
2. Implementar primeiro a **timeline própria** e o **adaptador FFmpeg** (contrato central).
3. Construir a camada de controle, depois o adaptador Melvynx (validar no Windows).
4. Implementar IPipeline de análise de mídia (FFprobe → Whisper → segmentação → índice).
5. Implementar QA automatizado e versionamento.
6. Implementar gates de aprovação e trilha de auditoria.
7. Só então integrar publicação (privada/não listada primeiro).

## Regras obrigatórias
- Não copiar repositórios inteiros; extrair capacidades conforme `04_FONTES_E_REPOSITORIOS_ORIGINAIS.md`.
- Toda skill registrada em `skills_registry.yaml` com origem, licença e status.
- Não publicar nem sobrescrever originais sem aprovação.
- Ferramentas essenciais funcionam localmente; externos são opcionais/substituíveis.
- Usar `schemas/*.json` para validar tarefas, resultados, timelines e projetos.

## Critério de aceite
Reproduzir um projeto do briefing à entrega, preservando versões, respeitando aprovações e bloqueando publicação sem autorização.
---

## Observação
Este prompt pressupõe que os contratos YAML/JSON estão presentes no repositório do projeto. Ajuste caminhos conforme a instalação real do Hermes.
