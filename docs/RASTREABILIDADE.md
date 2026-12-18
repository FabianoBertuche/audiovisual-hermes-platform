# Rastreabilidade: do prompt 10 e do plano de fases ao código

## `10_PROMPT_HERMES.md` — ordem de trabalho

| Passo do prompt | Onde está implementado | Evidência/teste |
|---|---|---|
| 1. Ler `architecture.yaml`, `agents.yaml`, `permissions.yaml`, `skills_registry.yaml`, `integration_matrix.yaml` e os 4 schemas | Contratos copiados em `contracts/` + `schemas/`; `avp/contracts.py` carrega os schemas | `tests/test_contracts.py` |
| 2. Timeline própria + adaptador FFmpeg (contrato central) | `avp/timeline.py`, `avp/ffmpeg_adapter.py` | `tests/test_timeline.py`, `tests/test_ffmpeg.py` |
| 3. Camada de controle + adaptador Melvynx (validar no Windows) | `avp/project.py` (controle/orquestração), `avp/melvynx_adapter.py` (contrato; não executável sem CLI) | Melvynx documentado como limitação; FFmpeg validado em Windows |
| 4. `IPipeline` de análise (FFprobe → Whisper → segmentação → índice) | `avp/analysis.py` (FFprobe, áudio, cortes, quadros, índice; Whisper opcional) | `analyze` no CLI; testes de QA/e2e usam mídia real gerada |
| 5. QA automatizado + versionamento | `avp/qa.py`, `avp/versioning.py`, `avp/db.py` (renders/timelines) | `tests/test_qa.py`, e2e |
| 6. Gates de aprovação + trilha de auditoria | `avp/approvals.py`, `avp/db.py` (`approvals`, `audit_logs`) | `tests/test_approvals.py` |
| 7. Integração de publicação (privada/não listada primeiro) | `avp/publishing.py` (dry-run; real exige sender/credencial) | `tests/test_approvals.py`, e2e |

## `05_PLANO_IMPLEMENTACAO.md` — fases

| Fase | Entrega | Status |
|---|---|---|
| 1 | Arquitetura e contratos | Concluído (YAMLs/schemas + validação) |
| 2 | Biblioteca de skills | Registro consolidado em `skills/registry.yaml` + `contracts/skills_registry.yaml`; validação contra os repos de origem pendente (o usuário vai enviar 3 repos) |
| 3 | Comunicação dos agentes (Task/Result) | Concluído (schemas + `make_task`/`make_result`) |
| 4 | Persistência (projetos, assets, histórico) | Concluído (SQLite 13 tabelas + manifesto) |
| 5 | Motor audiovisual (timeline + FFmpeg) | Concluído e testado |
| 6 | Integração Melvynx | Contrato definido; execução pendente de CLI/contrato verificado |
| 7 | Análise inteligente | Implementada (sem transcrição automática sem Whisper; sem visão automática) |
| 8 | QA e versionamento | Concluído e testado |
| 9 | Operação comercial (clientes, pedidos, custos, aprovações) | Persistência e aprovações concluídas; UI/comercial pendente |
| 10 | Distribuição | Gate + dry-run concluídos; upload real pendente de adapter/credencial |

## `06_POLITICAS_E_TESTES.md` — critérios

- Níveis de autonomia: N1 automático, N2 aprovação, N3 autorização explícita → modelado em
  `permissions.yaml` e em `approvals.py` (publicação é N3).
- 5 gates → `GATES` em `approvals.py`.
- Estados QA → `avp/qa.py` (`success`, `needs_review`, `failed`; `pending`/`rejected` previstos).
- Direitos: asset com direitos desconhecidos fica pendente (campo `meta`/status no asset;
  não há liberação automática).
- Custos: tabela `financial_entries` existe; otimizações de render (preview/cache) implementadas.
- Consistência visual: `visual_bible` no manifesto; referências são dados do projeto,
  não garantia automática.

## Testes de aceitação do sistema (do spec)

1. Criar projeto comercial do briefing à entrega → e2e passa (render + QA + aprovação + dry-run).
2. Vídeo institucional com material bruto → suportado por timeline/FFmpeg (teste com mídia sintética).
3. Versão vertical a partir de longa → perfil 9:16 no timeline; renderer genérico (não há teste dedicado ainda).
4. Legendas sincronizadas → merge de SRT por clip e queima implementada; teste dedicado pendente.
5. Corrigir uma cena sem reconstruir → nova versão de timeline (versionamento implementado; teste dedicado pendente).
6. Preservar versões anteriores → hashes/versões implementados; e2e confirma 1 versão.
7. Bloquear publicação sem autorização → testado (sem gate, conta/hash errada).

## Testes do motor (5 produções)

1. Vídeo simples (imagens+narração+música+legendas) → timeline/FFmpeg cobre; legendas implementadas.
2. Vídeo comercial (cenas+identidade+textos+B-roll) → suportado (B-roll como clips de imagem/vídeo).
3. Curto vertical 9:16 → perfil genérico 1080x1920; teste dedicado pendente.
4. Material bruto → pipeline de análise + seleção por timeline; organização em `04_ASSETS`.
5. Revisões (alterar cena, re-render, preservar versão) → nova versão + cache por plano.

## Testes da camada de geração

Fornecedores são intercambiáveis por spec, mas esta entrega não chama geradores pagos:
consistência, institucional, locução multilíngue, trilha com direitos e fallback ficam
para a integração de fornecedores (fora do núcleo testado aqui).

## Extensão: texto -> vídeo (`brief-to-video`)

- `avp/brief_video.py`, comando `avp brief-to-video`, testes em `tests/test_brief_video.py`.
- Entrada: JSON com cenas (`headline`, `text`, `seconds`, `color`); saída: MP4.
- Narração pt-BR via pyttsx3/SAPI (Maria) quando disponível; cenas geradas no FFmpeg
  (cor + título + texto); concatenação e QA automático.
- Não usa mídia de entrada. Não gera imagem/vídeo IA: para fotorrealismo/B-roll, provider
  opcional. Pausas longas podem gerar `needs_review` (revisão humana), não falha.
