# 06 — Políticas e Testes

## Níveis de autonomia
- **Nível 1 — Livre:** pesquisar, analisar, rascunhar, criar imagens, editar localmente, prévias, testes sem alterar originais.
- **Nível 2 — Aprovação:** substituir originais, alterar identidade aprovada, usar serviços pagos, enviar a externos, alterar contas.
- **Nível 3 — Autorização explícita:** publicar, agendar, responder comentários, excluir, alterações públicas.

> Aprovação é vinculada a operação + arquivo/conteúdo + conta + momento. Aprovar um vídeo para YouTube não autoriza versão para Instagram.

## Gates de aprovação (5)
1. Briefing 2. Conceito+roteiro 3. Prévia 4. Material final 5. Publicação.

Trilha de auditoria: quem solicitou, qual agente executou, qual ferramenta, quais arquivos, qual aprovação liberou.

## Segurança
Credenciais fora das instruções; logs; versões controladas; revisão de scripts; proteção contra prompt injection em mídia/páginas; skills de terceiros não são confiáveis por padrão.

## Rights & Asset Compliance
Verificar origem, licença, uso comercial, restrições, atribuição, consentimento de imagem/voz, direitos de marca, restrições territoriais. **Asset com direitos desconhecidos = pendente, não liberado.**

## QA automatizado
| Dimensão | Verificação |
|---|---|
| Técnica | Resolução, FPS, codec, duração, integridade |
| Áudio | Volume, silêncio, clipping, sincronização |
| Visual | Quadros pretos, cenas ausentes, proporção |
| Editorial | Roteiro atendido, legendas, identidade, entregáveis |

Estados: `success, failed, pending, needs_review, rejected`. Geração concluída ≠ asset aprovado. `needs_review` permite entrega interna mas bloqueia publicação.

## Controle de custos
Orçamento total, de geração, por categoria, por cena, tentativas, aprovados vs descartados. Otimizações: imagem animada em vez de vídeo; reaproveitar assets; previews de baixa resolução.

## Consistência visual
`visual_bible.json` por projeto + identidade persistente por entidade (referências e restrições). Referências reduzem inconsistência, não garantem fidelidade.
