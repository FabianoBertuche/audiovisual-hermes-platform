# Plataforma Audiovisual Inteligente — Hermes Agent

Pacote de especificação técnica para construir, no Hermes Agent (Windows), uma plataforma de produção audiovisual coordenada por IA, com arquitetura híbrida (Melvynx + motor próprio), especialistas independentes e **aprovação humana obrigatória** para publicação.

## Decisões consolidadas
| Item | Decisão |
|---|---|
| Plataforma | Hermes Agent |
| Alcance | Produção audiovisual completa (não só YouTube; inclui clientes/empresas) |
| Autonomia | Produção autônoma; publicação só com aprovação humana |
| Arquitetura | Híbrida: Diretor Executivo + 8 especialistas + skills compartilhadas |
| Motor audiovisual | Híbrido: Melvynx (referência) + motor próprio |
| Executor | FFmpeg (base), com adaptadores substituíveis |
| Formato de edição | Timeline própria, independente do motor |
| Persistência | SQLite + armazenamento de mídia + manifestos |
| Ambiente | Windows |

## Conteúdo do pacote
### Documentação
| Arquivo | Finalidade |
|---|---|
| `01_AUDITORIA_REPOSITORIOS.md` | Diagnóstico dos cinco repositórios |
| `02_MATRIZ_DE_FUSAO.md` | Destino de cada skill/capacidade |
| `03_ARQUITETURA_HERMES.md` | Arquitetura de 6 camadas, agentes, motor, persistência |
| `04_FONTES_E_REPOSITORIOS_ORIGINAIS.md` | Guia investigar/aproveitar/adaptar/unificar/desenvolver/descartar por repo |
| `05_PLANO_IMPLEMENTACAO.md` | Fases, ordem de construção, critérios de conclusão |
| `06_POLITICAS_E_TESTES.md` | Segurança, aprovações, QA, custos |
| `07_CONTRATOS_SOFTWARE.md` | Task/Result/Timeline/Project + estados |
| `08_PIPELINE_ANALISE_MIDIA.md` | Ingestão, transcrição, segmentação, índice semântico |
| `09_ESPECIFICACAO_MESTRA.md` | Visão consolidada end-to-end |
| `10_PROMPT_HERMES.md` | Instrução de execução para o Hermes desenvolver |

### Contratos (YAML/JSON)
| Arquivo | Finalidade |
|---|---|
| `architecture.yaml` | Camadas, componentes e responsabilidades |
| `agents.yaml` | Os 9 papéis (Diretor + 8 especialistas) |
| `permissions.yaml` | Níveis de autonomia e gates de aprovação |
| `skills_registry.yaml` | Registro de skills com origem/licença/status |
| `integration_matrix.yaml` | Mapa de integração dos 5 repositórios |
| `schemas/task_schema.json` | Contrato de tarefa entre agentes |
| `schemas/result_schema.json` | Contrato de retorno de tarefa |
| `schemas/timeline_schema.json` | Formato da timeline independente |
| `schemas/project_schema.json` | Manifesto do projeto |

> Regra central: **não copiar os 5 repositórios inteiros**. Extrair capacidades, comparar implementações, escolher a melhor por função, adaptar o aproveitável e construir camada própria para as lacunas — sempre com rastreabilidade até o arquivo de origem.
