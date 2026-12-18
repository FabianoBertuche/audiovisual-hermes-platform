# 05 — Plano de Implementação

Construção progressiva no Hermes/Windows, com critérios objetivos para avançar de fase.

## Fases
| Fase | Entrega | Critério para avançar |
|---|---|---|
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

## Ordem de construção do motor
| Ordem | Componente | Prioridade |
|---|---|---|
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

## Pré-requisitos Windows
Python + deps; Node.js 20+; FFmpeg/FFprobe; Chrome/Chromium; Whisper.cpp (modelo/idioma); SQLite.

## Renderização em 3 níveis
Preview rápido (baixa) → Preview de revisão (intermediária) → Render final (entrega). Usar hashes para não re-renderizar cenas inalteradas.

## Testes de aceitação (sistema)
- Criar projeto comercial do briefing à entrega.
- Vídeo institucional usando material bruto.
- Versão vertical a partir de vídeo longo.
- Legendas sincronizadas.
- Corrigir uma cena sem reconstruir o projeto.
- Preservar versões anteriores.
- Bloquear publicação sem autorização.

## Testes do motor (5 produções)
1. Vídeo simples (imagens+narração+música+legendas).
2. Vídeo comercial (cenas+identidade+textos+B-roll).
3. Curto vertical 9:16.
4. Material bruto (organização/seleção/montagem).
5. Revisões (alterar cena, re-render, preservar versão).

## Testes da camada de geração
Consistência de produto entre cenas; institucional (real+IA); locução multilíngue; trilha com direitos; fallback de fornecedor.
