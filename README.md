# Plataforma Audiovisual Inteligente (AVP) — Hermes Agent

**Repositório:** https://github.com/FabianoBertuche/audiovisual-hermes-platform (público, para análise)

Plataforma de produção audiovisual coordenada por IA, com **timeline própria**, motor
FFmpeg, contratos validados por JSON Schema, persistência SQLite, QA automatizado,
gates de aprovação humana e auditoria. Desenvolvida para o Hermes Agent em Windows.

> **Estado atual:** motor core implementado e testado (render real, QA real,
> bloqueio de publicação sem aprovação). A integração dentro do Hermes agente
> fica **para depois da análise deste repositório**, conforme a instrução do prompt 10.

---

## Por que existe

O pacote de especificação define uma plataforma híbrida (Melvynx + motor próprio)
com 8 especialistas e aprovação obrigatória antes de publicar. Este repositório
entrega o **núcleo executável** dessa proposta:

- a timeline é o contrato central e é **independente do motor**;
- o FFmpeg executa, mas não decide a edição;
- nada é publicado sem aprovação humana vinculada ao **SHA-256 exato** do artefato
  e à conta;
- originais nunca são sobrescritos; toda versão é identificada;
- QA separa `success`, `needs_review` e `failed` — gerar não é aprovar.

---

## O que já funciona (testado)

| Capacidade | Status | Evidência |
|---|---|---|
| Contratos Task/Result/Timeline/Projeto com JSON Schema + regras semânticas | Implementado | 40+ testes unitários |
| Timeline própria (faixas vídeo/áudio/legenda, cortes, volume, fade, cenas) | Implementado | `avp/timeline.py`, testes |
| Render FFmpeg com cache por hash do plano | Implementado | render real de 5s, cache confirmado |
| Probe/validação de saída (resolução, FPS, duração, áudio) | Implementado | `FFmpegAdapter.validate_output` |
| QA técnico/áudio/visual/editorial | Implementado | loudness, clipping, silêncio, blackdetect, checklist |
| Persistência SQLite (13 tabelas do spec) | Implementado | `avp/db.py` |
| Gates de aprovação + auditoria + publicação bloqueada | Implementado | testes de aprovação e e2e |
| Análise de mídia (FFprobe, áudio, cortes, quadros, índice) | Implementado | `avp/analysis.py` |
| Vídeo a partir de texto (`brief-to-video`) | Implementado | Narração pt-BR + cenas geradas + QA; sem vídeo/áudio de entrada |
| Transcrição Whisper.cpp | Opcional | só com binário + modelo; sem dependência oculta |
| Adaptador Melvynx | Contrato definido, não executável | sem CLI pública verificada; FFmpeg assume |
| Publicação real (upload) | Não implementada | exige sender/credencial; padrão é dry-run |
| Módulos comerciais (orders, financeiro, analytics) | Tabelas + registros, sem UI | escopo posterior |

---

## Estrutura

```
Audiovisual_Hermes_Platform/
├── avp/                     # motor (Python 3.10+)
│   ├── cli.py               # interface de linha de comando
│   ├── contracts.py         # schemas + regras semânticas
│   ├── timeline.py          # timeline própria
│   ├── ffmpeg_adapter.py    # executor central + cache + validação
│   ├── melvynx_adapter.py   # adaptador reservado (não executa sem CLI)
│   ├── analysis.py          # inspeção, áudio, cortes, quadros, índice
│   ├── qa.py                # QA automatizado
│   ├── approvals.py         # 5 gates + auditoria
│   ├── publishing.py        # publicação dry-run/exata, bloqueada sem gate
│   ├── versioning.py        # SHA-256, snapshots, versões
│   ├── db.py                # SQLite (13 tabelas)
│   └── project.py           # projeto, manifesto, assets, render, QA
├── tests/                   # unittest (sem dependências externas)
├── schemas/                 # contratos JSON (task/result/timeline/project)
├── contracts/               # YAMLs de arquitetura/agentes/permissões/matriz
├── spec/                    # documentos 00–10 do pacote
├── skills/registry.yaml     # skills consolidadas com procedência/licença
├── examples/                # briefing de exemplo
└── docs/                    # mapa, rastreabilidade e adaptadores
```

---

## Começando

Pré-requisitos: Python 3.10+, FFmpeg/FFprobe no PATH (testado com FFmpeg 9),
Node 20+ (só para o adaptador Melvynx, quando houver contrato), SQLite (embutido no Python).

```bash
# 1. Criar projeto (estrutura de pastas + manifesto + banco)
avp project create \
  --base "C:/FB/YT-Agents/workspace" \
  --client "Cliente Exemplo" \
  --name "Reel de lançamento" \
  --type commercial_video \
  --objective "Apresentar o produto em 30s"

# 2. Ingerir mídia (copia para 04_ASSETS/.../originals; a origem não muda)
avp project asset --project "<project_dir>" --source "raw.mp4" --category video

# 3. Timeline v1 com trilhas v1 (vídeo), a1 (áudio), s1 (legenda)
avp timeline init --project "<project_dir>" --profile 1920x1080 --fps 30

# 4. Adicionar clips (IDs AST-0001..., cenas, janela, fade)
avp timeline add --project "<project_dir>" --track v1 --asset AST-0001 \
  --scene S1 --start 0 --duration 5 --effect fade_in
avp timeline add --project "<project_dir>" --track a1 --asset AST-0001 \
  --scene S1 --start 0 --duration 5

# 5. Render (preview/review/final) e QA
avp render --project "<project_dir>" --preset final
avp qa --project "<project_dir>"

# 6. Gates de aprovação (decisão humana registrada com responsável)
avp approve --project "<project_dir>" --gate preview --artifact <sha256> --reviewer "Seu Nome"
avp approve --project "<project_dir>" --gate final_material --artifact <sha256> --reviewer "Seu Nome"
avp approve --project "<project_dir>" --gate publication \
  --artifact <sha256> --reviewer "Seu Nome" --platform youtube --account "canal"

# 7. Publicar: dry-run por padrão; exige aprovação exata do hash e da conta
avp publish --project "<project_dir>" --platform youtube --account "canal" --approval-id APR-XXXX
```

`avp --help`, `avp <comando> --help` detalham opções. O código retorna códigos de
saída úteis: `0` ok, `1` erro/bloqueio, `2` QA com `needs_review`.

---

## Regras de governança implementadas

1. **Nenhum especialista publica.** `distribution.can_publish = approval_required`.
2. **Aprovação vinculada**: gate `publication` exige hash do artefato + plataforma + conta.
   Aprovar para YouTube não autoriza Instagram (testado).
3. **Originais intocados**: assets são copiados para o projeto; a origem original não é
   movida/renomeada/sobrescrita (testado).
4. **Versões**: timeline e render têm SHA-256; aprovado não é editado silenciosamente
   (nova versão).
5. **QA ≠ aprovação**: `needs_review` permite entrega interna e bloqueia publicação; a CLI também exige QA `success` para o exato artefato antes de publicar.
6. **Auditoria**: quem solicitou, quem executou, qual ferramenta, arquivos e aprovação
   que liberaram (tabela `audit_logs`).

---

### Criar vídeo do zero (só texto)

O agente escreve o roteiro; este comando produz o vídeo sem você enviar mídia:

```json
{
  "title": "Meditação para iniciantes",
  "width": 1080, "height": 1920, "fps": 30,
  "scenes": [
    {"headline": "Meditação", "text": "Sente-se confortavelmente, com os pés no chão.", "seconds": 9, "color": "#1b263b"}
  ]
}
```

```bash
avp brief-to-video --script script.json --out reel.mp4 --voice auto
```

Gera narração pt-BR (Microsoft Maria), cenas com FFmpeg (cor + texto), concatena e roda QA.
Limite: é gráfico/motion graphics; para cenas fotorrealistas ou B-roll, integre um provider
de imagem/vídeo (opcional). Pausas longas de silêncio podem resultar em `needs_review`,
que é o gate correto para revisão humana.

## Testes

```bash
python3 -m unittest discover -s tests -v
```

Os testes geram mídia sintética com FFmpeg (sem mídia real nem créditos), cobrem
contratos, timeline, render/cache, QA, aprovações/publicação e um fluxo ponta a ponta
como: briefing → projeto → asset → timeline → render → QA → aprovação → dry-run →
bloqueio por conta/hash errada.

---

## Limites honestos

- **Melvynx** não é executado aqui: não há CLI pública verificada que aceite a timeline
  própria. O adaptador implementa o contrato e falha com mensagem explícita; o FFmpeg
  é o executor até a integração ser validada.
- **Whisper.cpp** é opcional: sem binário/modelo, a análise retorna `transcript: null`
  com motivo, sem instalar nada.
- **Publicação real** não envia nada por padrão (dry-run). Upload exige um `sender`
  configurado e credencial; sem isso, bloqueia com mensagem e não publica.
- Módulos de pedidos/financeiro/analytics têm persistência definida, mas sem interface
  de negócio ainda.
- A análise sem modelo multimodal gera segmentos por corte, sem descrição visual
  automática (o campo `description` fica vazio até integração de visão).

---

## Licença e procedência

Código deste repositório: MIT (ver `LICENSE`). Os cinco repositórios de origem citados
no pacote declaram MIT; a matriz de fusão e o registro de skills estão em
`contracts/integration_matrix.yaml`, `contracts/skills_registry.yaml` e
`skills/registry.yaml`, com origem e método de integração por capacidade
(incorporar/adaptar/fundir/reconstruir/descartar). Não copiamos repositórios inteiros:
a capacidade é preservada, não o nome/estrutura/implementação original.

Este repositório é o pacote para análise e, só depois, implementação no Hermes agente.