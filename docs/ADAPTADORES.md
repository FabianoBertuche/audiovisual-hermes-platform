# Adaptadores e fronteiras de integração

Princípio do spec: **Hermes decide o que; o motor executa como; QA verifica**.
Todo adaptador segue o contrato de execução (`timeline → output`) e pode ser
substituído sem mudar a timeline, os contratos nem os gates.

## FFmpeg (`avp/ffmpeg_adapter.py`) — executor padrão

- Entrada: timeline validada (schema + semântica + assets existentes).
- Saída: MP4 H.264/AAC, `yuv420p`, FPS/amostragem do perfil, duração exata.
- Construção: um input por asset (imagens em loop), trim/atrim por clip, concat por
  trilha, fade opcional, scale/pad para o perfil, `apad` para durar o projeto.
- Legendas: clips de legenda são fundidos em SRT temporário (tempos relativos) e
  queimados no primeiro track de legenda com cues. Tracks de legenda sem clips são ignorados.
- Cache: `plan_hash` = SHA-256 da timeline + preset + perfil + versão do FFmpeg +
  (caminho, tamanho, mtime) dos assets. Mesma edição não re-renderiza.
- Validação: `probe` + `validate_output` conferem resolução/FPS/duração/áudio.
- Nunca move/renomeia/assets de entrada; escreve só no destino e no cache.

Limitações: sem undo/history de edição (isso é versão de timeline), sem efeitos além
de fade, sem motion tracking nem rodada de IA. Effects futuros entram como filtros
novos no adaptador, com testes.

## Melvynx (`avp/melvynx_adapter.py`) — reservado

- Contrato: `render(timeline, output, preset)` e `capabilities()`.
- Por que não executa: o pacote Melvynx dependia de roteador Claude e não há CLI
  pública verificada que receba a timeline própria. O adaptador falha com
  `AdapterUnavailable` e mensagem clara; o FFmpeg assume.
- Para integrar: implementar `render` chamando o CLI/equivalente do Melvynx, validar
  no Windows (Node 20+, FFmpeg, Whisper, Chromium), e trocar no `Project.render`
  injetando o adaptador. Ainda assim, a timeline e os gates continuam sendo a fonte
  de verdade — o motor só executa.

## Whisper.cpp (`avp/analysis.py`) — opcional

- `transcribe` exige binário (`whisper-cli` por padrão) e modelo; sem isso retorna
  `{"available": false, "reason": ...}` e a análise segue.
- Fluxo: extrai WAV 48 kHz → transcreve → índice por segmentos. Transcrição não é
  obrigatória para render/QA.

## Publicação (`avp/publishing.py`) — gate + credencial + sender

- `check_publication` exige: projeto com `publication_approved`, aprovação de gate
  `publication` com status approved, SHA-256 do artefato, plataforma e conta.
- Dry-run grava `publications` com status `dry_run` e audit; não envia.
- Real exige `sender` (upload) e credencial (`YOUTUBE_CLIENT_SECRETS` etc.). Sem
  sender/credencial, lança `PublishingBlocked` e não publica.
- Aprovar para uma plataforma/conta não autoriza outra (testado).

## Como adicionar um adaptador

1. Implemente `probe(path)` e `render(timeline, output, preset)` (e `validate_output` se aplicável).
2. Valide com a mesma timeline de teste do FFmpeg, incluindo cache/legenda/áudio.
3. Injete em `Project.render(adapter=...)` ou na CLI; não faça atalhos na timeline.
4. Atualize `docs/RASTREABILIDADE.md` e o registro do adaptador.