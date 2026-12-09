# Medição CNEFE — Belo Horizonte (MG): v0.4.1 × v0.5.0

- **Data:** 2026-12-08 08:02:55 UTC
- **Comando:** `~/.venvs/sigbus-cnefe/bin/python scripts/comparar_releases_cnefe.py --estado MG --municipio "Belo Horizonte" --release-a v0.4.1 --release-b v0.5.0 --pasta ~/.cache/sigbus-cnefe`
- **Ambiente:** Python 3.11.15 / duckdb 2.0.1 (`~/.venvs/sigbus-cnefe`)
- **Código de saída:** `0`
- **Stderr (fora de progresso):** _(nenhuma)_

## 1. Bases

| | v0.4.1 | v0.5.0 |
|---|---|---|
| Município | BELO HORIZONTE (MG) | BELO HORIZONTE (MG) |
| Endereços | 463447 | 463439 |
| Logradouros | 17443 | 17430 |
| Geração | 8.2 s | 4.0 s |

## 2. Nomes que não são ponto fixo

| | v0.4.1 | v0.5.0 |
|---|---|---|
| Não ponto fixo | 0 | 7 |
| Taxa | 0.00% | 0.06% |

- Exemplos em v0.5.0: ANEL RODOVIARIO BR-262, RODOVIA BR-040, RODOVIA BR-262, RODOVIA MG-020, RUA TENENTE-CORONEL JOAO DE ASSIS, TREVO VIA DE LIGACAO BR-262, VIA LIGACAO BR-262

## 3. Nomes só em A / só em B

- Só em A (29): ANEL RODOVIARIO BR 262, AVENIDA PRESIDENTE JUSCELINO KUBITSCHECK, RODOVIA BR 040, RODOVIA BR 262, RODOVIA MG 020, RODOVIA MG020, RUA 02, RUA 03, RUA 07, RUA AVE DO PARAISO, RUA BECO CENTRAL, RUA BECO E, RUA CAMPOS ELISEOS, RUA ESTRADA DE FERRO, RUA ESTRADA DE LAGOA SANTA, RUA ESTRADA DO CERCADINHO, RUA ESTRADA DO JATOBA, RUA ESTRADA FREITAS, RUA ESTRADA NOVA, RUA ESTRADA VELHA DE NOVA LIMA (+9)
- Só em B (22): ANEL RODOVIARIO BR-262, AVENIDA DO PARAISO, ESTRADA DE FERRO, ESTRADA DE LAGOA SANTA, ESTRADA FREITAS, ESTRADA NOVA, ESTRADA VELHA DE NOVA LIMA, PRACA DA COMUNIDADE, PRACA DOS ESPORTES, PRACA DOS TOURAS, PRACA DOS TOUROS, RODOVIA BR-040, RODOVIA BR-262, RODOVIA MG-020, RUA, RUA 3, RUA 7, RUA CAMPOS ELISIOS, RUA TENENTE-CORONEL JOAO DE ASSIS, TRAVESSA NOSSA SENHORA APARECIDA (+2)

## 4. desvio_metros

| | v0.4.1 | v0.5.0 |
|---|---|---|
| p50 | 6.0 m | 6.0 m |
| p90 | 7.9 m | 7.7 m |
| p99 | 21.1 m | 20.4 m |

## 5. Replay

- Amostra: 2000 endereços
- Acerto exato (dn03/dn04): 100.00% (v0.4.1) → 99.75% (v0.5.0)
- Distribuição v0.4.1: dn03 2000
- Distribuição v0.5.0: dn03 1992, dn04 3, pa04 2, pn03 3
- Perdidos (exatos em A, não exatos em B): 5

  - AVENIDA PRESIDENTE JUSCELINO KUBITSCHECK, 3313, CALAFATE
  - RODOVIA MG 020, 26, NOVO AARAO REIS
  - RUA CAMPOS ELISEOS, 254, BARROCA
  - RODOVIA MG 020, 29, NOVO AARAO REIS
  - RODOVIA BR 262, 24158, GOIANIA

## Veredito

APROVADO

## Veredito da issue #3

**Bloqueia #4.**

### (a) Código de saída e guardas

- Código de saída `0`, stderr vazio, e as duas bases são do mesmo município
  (BELO HORIZONTE/MG): a medição vale.
- Volume estável: endereços 463447 → 463439 (−8), logradouros 17443 → 17430 (−13);
  `desvio_metros` igual ou melhor (p90 7.9 → 7.7 m, p99 21.1 → 20.4 m).
- O `APROVADO` do script só olha os limites numéricos (0,06% de nomes que não são
  ponto fixo, 99,75% de acerto exato). Este veredito olha **a forma** dos nomes
  que mudaram, e é por isso que dá resultado diferente.
- As listas cortadas na seção 3 (`+9`/`+2`) foram completadas com uma consulta só
  de leitura à tabela `logradouros` das duas bases em `~/.cache/sigbus-cnefe`
  (dá os mesmos 29/22 do relatório). Os 9 nomes que faltavam em A:
  `RUA PRACA DA COMUNIDADE`, `RUA PRACA DOS ESPORTES`, `RUA PRACA DOS TOURAS`,
  `RUA PRACA DOS TOUROS`, `RUA R`, `RUA TENENTE CORONEL JOAO DE ASSIS`,
  `TRAVESSA NOSSA SENHORA DA APARECIDA`, `TREVO VIA DE LIGACAO BR 262`,
  `VIA LIGACAO BR 262`. Os 2 que faltavam em B: `TREVO VIA DE LIGACAO BR-262`,
  `VIA LIGACAO BR-262`.

### (b) Padrões nos nomes da v0.5.0

**P1 — hífen passa a ser gravado (sistemático, quebra o normalizador).**
A v0.5.0 grava o código da rodovia com hífen (`BR-262`, `MG-020`) e o título
composto também (`TENENTE-CORONEL`). O `normalizar_texto` troca `-` por espaço,
então nenhum desses nomes volta igual a si mesmo. Esse padrão explica
**os 7 nomes da seção 2** e **3 dos 5 perdidos no replay**.
- `RODOVIA BR 262` (A) × `RODOVIA BR-262` (B)
- `RODOVIA BR 040` × `RODOVIA BR-040`
- `RODOVIA MG 020` e `RODOVIA MG020` × `RODOVIA MG-020`
- `ANEL RODOVIARIO BR 262` × `ANEL RODOVIARIO BR-262`
- `TREVO VIA DE LIGACAO BR 262` × `TREVO VIA DE LIGACAO BR-262`
- `VIA LIGACAO BR 262` × `VIA LIGACAO BR-262`
- `RUA TENENTE CORONEL JOAO DE ASSIS` × `RUA TENENTE-CORONEL JOAO DE ASSIS`
- Perdidos no replay: `RODOVIA MG 020, 26` e `RODOVIA MG 020, 29` (NOVO AARAO REIS),
  `RODOVIA BR 262, 24158` (GOIANIA).

Hoje o normalizador devolve `Rodovia BR-262` → `RODOVIA BR 262`, que não bate com
nenhum nome da v0.5.0. Sem ajuste, **todo endereço em rodovia federal ou estadual
perde o acerto exato.**

**P2 — zero à esquerda em número de rua sai (sistemático, quebra o normalizador).**
- `RUA 02` × `RUA 2` (a `RUA 2` já existia na v0.4.1 e foi de 1 para 2 entradas
  na `logradouros` da v0.5.0, absorvendo a `RUA 02`)
- `RUA 03` × `RUA 3`
- `RUA 07` × `RUA 7`

Fora dos códigos de rodovia (`BR-040`/`MG-020`, que mantêm o zero), nenhum nome da
v0.5.0 tem número com zero à esquerda; a v0.4.1 tinha 5 (estes 3 e os códigos
`BR 040`/`MG 020` do P1). Hoje `Rua 03` → `RUA 03`, que não bate.

**P3 — tipo duplicado `RUA <TIPO>` foi limpo (sistemático, correção do dado).**
- `RUA ESTRADA DE FERRO` × `ESTRADA DE FERRO`; também `ESTRADA DE LAGOA SANTA`,
  `ESTRADA FREITAS`, `ESTRADA NOVA`, `ESTRADA VELHA DE NOVA LIMA`
- `RUA PRACA DA COMUNIDADE` × `PRACA DA COMUNIDADE`; também `PRACA DOS ESPORTES`,
  `PRACA DOS TOURAS`, `PRACA DOS TOUROS`
- `RUA AVE DO PARAISO` × `AVENIDA DO PARAISO`

`RUA BECO CENTRAL`, `RUA BECO E`, `RUA ESTRADA DO CERCADINHO`,
`RUA ESTRADA DO JATOBA` e `RUA R` → `RUA` somem sem par equivalente.
**Não exige regra:** quem digita `Estrada Nova` ou `Pç. dos Esportes` agora bate
direto (antes precisava do `RUA` espúrio), e nenhum dos 5 perdidos no replay vem
daqui. Tirar o `RUA` da frente no normalizador também iria contra a regra do
próprio módulo (`RUA PRACA DA LIBERDADE` não muda). Fica fora do ajuste.

**P4 — ortografia corrigida pelo IBGE (sistemático, correção do dado).**
- `AVENIDA PRESIDENTE JUSCELINO KUBITSCHECK` (39 endereços) fundida em
  `... KUBITSCHEK` (96 → 135)
- `RUA CAMPOS ELISEOS` × `RUA CAMPOS ELISIOS` (107 endereços)
- `TRAVESSA NOSSA SENHORA DA APARECIDA` × `TRAVESSA NOSSA SENHORA APARECIDA` (43)

Isto explica os outros 2 perdidos no replay (`AVENIDA PRESIDENTE JUSCELINO KUBITSCHECK, 3313`
e `RUA CAMPOS ELISEOS, 254`). A v0.5.0 está **mais certa**. A entrada escrita do
jeito antigo cai no casamento aproximado (pa04/pn03), não no exato. Uma regra de
forma não resolve isso, só uma tabela de apelidos. **Não bloqueia.**

**Sem mudança:** nenhum título com forma nova (`DR`/`DOUTOR`, `STA`/`SANTA`,
`PROF`, `CEL`, `PE`… seguem por extenso, como o módulo já expande). Nenhuma
mudança de acento, e nenhum ordinal. O único sinal novo de pontuação é o hífen do P1.
`AVE` → `AVENIDA` aparece uma vez só (P3) e não sustenta regra.

### (c) Conclusão: **bloqueia #4**

P1 e P2 são mudanças de forma que o `sig_bus/cnefe_padrao.py` não produz. Com a
v0.5.0 como padrão, perderia o acerto exato em toda rodovia e em toda rua
numerada com zero à esquerda. Antes da #4 é preciso ajustar o normalizador:

---

**Título sugerido:** `cnefe_padrao: grave hífen em código de rodovia e em TENENTE-CORONEL, e tire zero à esquerda (v0.5.0)`

**Contexto.** A medição `medicoes/cnefe-bh-v0.4.1-v0.5.0.md` (issue #3) mostrou que
a v0.5.0 do CNEFE grava `BR-262`/`MG-020`/`TENENTE-CORONEL` com hífen e `RUA 3`
sem zero à esquerda. O normalizador devolve `RODOVIA BR 262` e `RUA 03`, então
esses 7 nomes não são ponto fixo e 3 de 5 endereços perderam o acerto exato no replay.

**Regras para `normalizar_logradouro_cnefe`** (no fim, depois da expansão de
tipo/títulos e operando sobre a lista de palavras já normalizada):

1. **Código de rodovia vira `UF-NNN`.** A sigla `BR` ou uma sigla de UF (as chaves
   de `_UFS.values()`), seguida de 3 dígitos (como palavra separada ou colada),
   vira uma palavra só `<SIGLA>-<NNN>`, mantendo os zeros do código.
   - `RODOVIA BR 262` → `RODOVIA BR-262`
   - `Rodovia BR-040` → `RODOVIA BR-040`
   - `RODOVIA MG 020` → `RODOVIA MG-020`
   - `RODOVIA MG020` → `RODOVIA MG-020`
   - `Rod. MG-020` → `RODOVIA MG-020`
   - `ANEL RODOVIARIO BR 262` → `ANEL RODOVIARIO BR-262`
   - `TREVO VIA DE LIGACAO BR 262` → `TREVO VIA DE LIGACAO BR-262`
   - `VIA LIGACAO BR 262` → `VIA LIGACAO BR-262`
   - idempotente: `RODOVIA BR-262` → `RODOVIA BR-262`
   - Atenção: a regra roda depois dos títulos, então a sigla `PE` já virou
     `PADRE` e uma rodovia `PE-xxx` não seria reconhecida. Em BH isso não acontece;
     é só para registrar.
2. **`TENENTE-CORONEL` com hífen.** A sequência `TENENTE CORONEL`, e também
   `TEN CORONEL` (forma que o normalizador já entrega hoje para `Ten. Cel.`, porque
   expande `CEL` mas não `TEN`), vira `TENENTE-CORONEL`.
   - `RUA TENENTE CORONEL JOAO DE ASSIS` → `RUA TENENTE-CORONEL JOAO DE ASSIS`
   - `Rua Tenente-Coronel João de Assis` → `RUA TENENTE-CORONEL JOAO DE ASSIS`
   - `R. Ten. Cel. João de Assis` → `RUA TENENTE-CORONEL JOAO DE ASSIS`
3. **Número solto sem zero à esquerda.** Uma palavra só de dígitos com zero à
   esquerda perde os zeros (`0` sozinho fica `0`). Não vale para o código de
   rodovia da regra 1, que já virou `BR-040`.
   - `RUA 02` → `RUA 2`
   - `RUA 03` → `RUA 3`
   - `R. 07` → `RUA 7`
   - não mexe: `RODOVIA BR 040` → `RODOVIA BR-040`; `RUA 235` → `RUA 235`

**Aceite.** Os casos acima em `sig_bus/test_cnefe_padrao.py`. Ao rodar de novo
`scripts/comparar_releases_cnefe.py` (BH, v0.4.1 × v0.5.0), a seção 2 da v0.5.0
precisa dar `Não ponto fixo 0` e os 3 perdidos de rodovia (`RODOVIA MG 020, 26`,
`RODOVIA MG 020, 29`, `RODOVIA BR 262, 24158`) precisam voltar a acerto exato.
Os 2 perdidos por grafia (P4) continuam fora do escopo.

---
