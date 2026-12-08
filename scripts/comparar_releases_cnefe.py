#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compara duas releases dos dados padronizados do CNEFE para um município (decisão 174).

Gera (ou reaproveita) a base SQLite do município nas duas releases, mede a
busca exata do `CnefeGeocoder` na release candidata contra a de referência e
imprime um relatório Markdown em stdout. Serve antes de cada troca de
`DATA_RELEASE` em `sig_bus/cnefe_base.py`.

Exemplo de uso:

    python3 scripts/comparar_releases_cnefe.py \\
        --estado MG --municipio "Belo Horizonte" --release-b v0.5.0

Códigos de saída:
    0: comparação concluída e aprovada nas guardas;
    1: erro de base (DuckDB ausente, base inválida);
    3: comparação concluída, mas reprovada em pelo menos uma guarda.
"""

import argparse
import math
import os
import random
import re
import sys
import time
from collections import Counter

# Garante acesso ao pacote sig_bus quando o script roda direto, sem instalar
# o plugin no ambiente (mesmo bloco de scripts/preparar_base_cnefe.py).
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from sig_bus.cnefe_base import (
    DATA_RELEASE,
    BaseInvalida,
    DuckDbAusente,
    abrir_base,
    construir_base,
    descrever_base,
)
from sig_bus.cnefe_geocoder import CnefeGeocoder
from sig_bus.cnefe_padrao import (
    normalizar_logradouro_cnefe,
    normalizar_municipio,
    normalizar_uf,
)


#: Tipos de acerto considerados exatos (número exato na via, com ou sem bairro).
TIPOS_EXATOS = ("dn03", "dn04")

#: Aumento máximo tolerado, em pontos percentuais, na taxa de nomes não ponto fixo.
LIMITE_NAO_PONTO_FIXO_PP = 0.5

#: Queda máxima tolerada, em pontos percentuais, na taxa de acertos exatos no replay.
LIMITE_QUEDA_EXATO_PP = 2.0

#: Máximo de itens listados por seção de exemplos do relatório.
MAX_EXEMPLOS = 20


# ---------------------------------------------------------------- funções puras


def nao_ponto_fixo(nomes):
    """Taxa de nomes de logradouro que **não** são ponto fixo da normalização.

    Um nome é ponto fixo quando `normalizar_logradouro_cnefe(n) == n`.
    Conta apenas nomes distintos; vazios são ignorados.

    :return: `(taxa, exemplos)` — `taxa` é a fração de nomes distintos que
        divergem ao normalizar (`0.0` para entrada vazia) e `exemplos` é a
        lista ordenada desses nomes.
    """
    distintos = sorted(set(n for n in nomes if n))
    divergentes = [n for n in distintos if normalizar_logradouro_cnefe(n) != n]
    taxa = len(divergentes) / float(len(distintos)) if distintos else 0.0
    return taxa, divergentes


def diferenca_nomes(nomes_a, nomes_b):
    """Nomes de logradouro presentes só em uma das duas bases.

    :return: `(so_a, so_b)` — duas listas ordenadas.
    """
    set_a = set(nomes_a)
    set_b = set(nomes_b)
    return sorted(set_a - set_b), sorted(set_b - set_a)


def percentis(valores, ps=(50, 90, 99)):
    """Percentis por interpolação linear (mesma do `numpy.percentile` padrão).

    Ignora `None`; sem valores, todas as chaves recebem `None`.

    :return: dict `{50: x, 90: y, 99: z}` para o padrão `ps`.
    """
    limpos = sorted(float(v) for v in valores if v is not None)
    if not limpos:
        return {p: None for p in ps}
    n = len(limpos)
    resultado = {}
    for p in ps:
        pos = (p / 100.0) * (n - 1)
        lo = math.floor(pos)
        hi = math.ceil(pos)
        resultado[p] = limpos[lo] + (pos - lo) * (limpos[hi] - limpos[lo])
    return resultado


def endereco_de_linha(logradouro, numero, localidade):
    """Monta o endereço no padrão que `address_format.parse_address` entende.

    Com número e localidade: `"LOG, NUM, LOCALIDADE"`; sem localidade:
    `"LOG, NUM"`; sem número: `"LOG"` (a localidade é ignorada, porque
    `"LOG, , LOC"` não é um formato que o parser entenda).
    """
    log = (logradouro or "").strip()
    if not log:
        return ""
    num = "" if numero is None else str(numero).strip()
    if not num:
        return log
    if localidade:
        return "{}, {}, {}".format(log, num, localidade)
    return "{}, {}".format(log, num)


def tipo_do_resultado(candidatos):
    """`tipo_resultado` do primeiro candidato; `"sem_resultado"` para `[]`."""
    if not candidatos:
        return "sem_resultado"
    return candidatos[0]["tipo_resultado"]


def resumir_replay(pares):
    """Resume o replay de geocodificação entre as duas bases.

    :param pares: lista de `(endereco, tipo_a, tipo_b)`, onde `tipo_a`/`tipo_b`
        vêm de `tipo_do_resultado`.
    :return: dict com `distribuicao_a`/`distribuicao_b`
        (`collections.Counter`), `exato_a`/`exato_b` (fração com tipo em
        `TIPOS_EXATOS`; amostra vazia → `0.0`) e `perdidos` (endereços exatos
        em A e não exatos em B, na ordem da amostra).
    """
    distribuicao_a = Counter()
    distribuicao_b = Counter()
    exatos_a = 0
    exatos_b = 0
    perdidos = []
    total = 0
    for endereco, tipo_a, tipo_b in pares:
        total += 1
        distribuicao_a[tipo_a] += 1
        distribuicao_b[tipo_b] += 1
        exato_a = tipo_a in TIPOS_EXATOS
        exato_b = tipo_b in TIPOS_EXATOS
        if exato_a:
            exatos_a += 1
        if exato_b:
            exatos_b += 1
        if exato_a and not exato_b:
            perdidos.append(endereco)
    fracao_a = exatos_a / float(total) if total else 0.0
    fracao_b = exatos_b / float(total) if total else 0.0
    return {
        "distribuicao_a": distribuicao_a,
        "distribuicao_b": distribuicao_b,
        "exato_a": fracao_a,
        "exato_b": fracao_b,
        "perdidos": perdidos,
    }


def avaliar_guardas(npf_a, npf_b, exato_a, exato_b):
    """Guardas de regressão da troca de release.

    Reprova quando `(npf_b - npf_a) * 100` passa de `LIMITE_NAO_PONTO_FIXO_PP`
    ou `(exato_a - exato_b) * 100` passa de `LIMITE_QUEDA_EXATO_PP` —
    estritamente maior: igualar o limite passa. `npf_*` e `exato_*` são frações.

    :return: lista de mensagens `"REPROVADO: <limite>"` — vazia = aprovado.
    """
    motivos = []
    delta_npff_pp = (npf_b - npf_a) * 100
    if round(delta_npff_pp, 9) > LIMITE_NAO_PONTO_FIXO_PP:
        motivos.append(
            "REPROVADO: nao_ponto_fixo subiu de {:.2f}% (A) para {:.2f}% "
            "(B) — limite {:.2f} pp".format(
                npf_a * 100, npf_b * 100, LIMITE_NAO_PONTO_FIXO_PP
            )
        )
    queda_exato_pp = (exato_a - exato_b) * 100
    if round(queda_exato_pp, 9) > LIMITE_QUEDA_EXATO_PP:
        motivos.append(
            "REPROVADO: acerto exato caiu de {:.2f}% (A) para {:.2f}% "
            "(B) — limite {:.2f} pp".format(
                exato_a * 100, exato_b * 100, LIMITE_QUEDA_EXATO_PP
            )
        )
    return motivos


def _lista_truncada(itens, max_exemplos=MAX_EXEMPLOS):
    """`itens` como string de itens separados por vírgula, com `(+N)` se sobrar."""
    texto = ", ".join(str(i) for i in itens[:max_exemplos])
    restantes = len(itens) - max_exemplos
    if restantes > 0:
        texto += " (+{})".format(restantes)
    return texto


def _fmt_metros(valor):
    return "n/d" if valor is None else "{:.1f} m".format(valor)


def _fmt_geracao(segundos):
    return "reaproveitada" if segundos is None else "{:.1f} s".format(segundos)


def formatar_relatorio(dados):
    """Relatório Markdown com as 5 seções da issue e o veredito final.

    `dados` é um dict com: `info_a`/`info_b` (saída de `descrever_base`),
    `tempo_a`/`tempo_b` (segundos de geração, ou `None` quando a base foi
    reaproveitada), `npf_a`/`npf_b` (saída de `nao_ponto_fixo`),
    `so_a`/`so_b` (saída de `diferenca_nomes`), `desvios_a`/`desvios_b`
    (saída de `percentis`), `replay` (saída de `resumir_replay`) e `motivos`
    (saída de `avaliar_guardas`; lista vazia = aprovado). Exemplos e listas
    são truncados em `MAX_EXEMPLOS`, com `(+N)` quando houver mais.
    """
    info_a = dados["info_a"]
    info_b = dados["info_b"]
    rel_a = info_a.get("data_release") or "A"
    rel_b = info_b.get("data_release") or "B"
    npf_a, exemplos_a = dados["npf_a"]
    npf_b, exemplos_b = dados["npf_b"]
    desvios_a = dados["desvios_a"]
    desvios_b = dados["desvios_b"]
    replay = dados["replay"]
    motivos = dados["motivos"]
    total_amostra = sum(replay["distribuicao_a"].values())

    linhas = [
        "## 1. Bases",
        "",
        "| | {} | {} |".format(rel_a, rel_b),
        "|---|---|---|",
        "| Município | {} ({}) | {} ({}) |".format(
            info_a.get("municipio", "?"), info_a.get("estado", "?"),
            info_b.get("municipio", "?"), info_b.get("estado", "?"),
        ),
        "| Endereços | {} | {} |".format(
            info_a.get("enderecos", 0), info_b.get("enderecos", 0)
        ),
        "| Logradouros | {} | {} |".format(
            info_a.get("logradouros", 0), info_b.get("logradouros", 0)
        ),
        "| Geração | {} | {} |".format(
            _fmt_geracao(dados.get("tempo_a")), _fmt_geracao(dados.get("tempo_b"))
        ),
        "",
        "## 2. Nomes que não são ponto fixo",
        "",
        "| | {} | {} |".format(rel_a, rel_b),
        "|---|---|---|",
        "| Não ponto fixo | {} | {} |".format(len(exemplos_a), len(exemplos_b)),
        "| Taxa | {:.2f}% | {:.2f}% |".format(npf_a * 100, npf_b * 100),
    ]
    if exemplos_b:
        linhas.append("")
        linhas.append(
            "- Exemplos em {}: {}".format(
                rel_b, _lista_truncada(exemplos_b, MAX_EXEMPLOS)
            )
        )
    linhas.extend([
        "",
        "## 3. Nomes só em A / só em B",
        "",
        "- Só em A ({}): {}".format(
            len(dados["so_a"]), _lista_truncada(dados["so_a"], MAX_EXEMPLOS)
        ),
        "- Só em B ({}): {}".format(
            len(dados["so_b"]), _lista_truncada(dados["so_b"], MAX_EXEMPLOS)
        ),
        "",
        "## 4. desvio_metros",
        "",
        "| | {} | {} |".format(rel_a, rel_b),
        "|---|---|---|",
        "| p50 | {} | {} |".format(
            _fmt_metros(desvios_a.get(50)), _fmt_metros(desvios_b.get(50))
        ),
        "| p90 | {} | {} |".format(
            _fmt_metros(desvios_a.get(90)), _fmt_metros(desvios_b.get(90))
        ),
        "| p99 | {} | {} |".format(
            _fmt_metros(desvios_a.get(99)), _fmt_metros(desvios_b.get(99))
        ),
        "",
        "## 5. Replay",
        "",
        "- Amostra: {} endereços".format(total_amostra),
        "- Acerto exato ({}): {:.2f}% ({}) → {:.2f}% ({})".format(
            "/".join(TIPOS_EXATOS),
            replay["exato_a"] * 100, rel_a,
            replay["exato_b"] * 100, rel_b,
        ),
        "- Distribuição {}: {}".format(
            rel_a, _lista_truncada(sorted(_fmt_distribuicao(replay["distribuicao_a"])))
        ),
        "- Distribuição {}: {}".format(
            rel_b, _lista_truncada(sorted(_fmt_distribuicao(replay["distribuicao_b"])))
        ),
        "- Perdidos (exatos em A, não exatos em B): {}".format(len(replay["perdidos"])),
    ])
    if replay["perdidos"]:
        linhas.append("")
        for endereco in replay["perdidos"][:MAX_EXEMPLOS]:
            linhas.append("  - {}".format(endereco))
        restantes = len(replay["perdidos"]) - MAX_EXEMPLOS
        if restantes > 0:
            linhas.append("  (+{})".format(restantes))
    linhas.extend([
        "",
        "## Veredito",
        "",
    ])
    if motivos:
        linhas.extend(motivos)
    else:
        linhas.append("APROVADO")
    return "\n".join(linhas) + "\n"


def _fmt_distribuicao(contador):
    return ["{} {}".format(tipo, n) for tipo, n in contador.items()]


# ------------------------------------------------------------------ I/O e CLI


def _slug(texto):
    limpo = re.sub(r"[^0-9A-Za-z._-]+", "_", str(texto or "").strip())
    return limpo.strip("_")


def caminho_base(pasta, estado, municipio, release):
    """Caminho determinístico da base de uma release: `cnefe_<UF>_<MUN>_<release>.sqlite`."""
    uf = normalizar_uf(estado)
    mun = normalizar_municipio(municipio)
    if not uf or not mun:
        raise BaseInvalida("Informe o estado e o município.")
    nome = "cnefe_{}_{}_{}.sqlite".format(
        uf.lower(), mun.lower().replace(" ", "_"), _slug(release)
    )
    return os.path.join(pasta, nome)


def obter_base(pasta, estado, municipio, release, construir=construir_base, progresso=None):
    """Base SQLite da release em `pasta`, reaproveitando arquivo existente.

    :return: `(caminho, segundos_ou_None)` — `None` quando o arquivo já
        existia e nada foi construído.
    """
    caminho = caminho_base(pasta, estado, municipio, release)
    if os.path.isfile(caminho):
        if progresso:
            progresso("Reaproveitando {}.".format(caminho))
        return caminho, None
    if progresso:
        progresso("Gerando base {} em {}.".format(release, caminho))
    inicio = time.perf_counter()
    construir(estado, municipio, caminho, progresso=progresso, release=release)
    return caminho, time.perf_counter() - inicio


def ler_nomes(caminho):
    """Set dos nomes distintos de `logradouro` da tabela `logradouros`."""
    conn = abrir_base(caminho)
    try:
        return {linha[0] for linha in conn.execute("SELECT DISTINCT logradouro FROM logradouros")}
    finally:
        conn.close()


def ler_desvios(caminho):
    """Lista dos valores não nulos de `desvio_metros` da tabela `enderecos`."""
    conn = abrir_base(caminho)
    try:
        return [
            float(linha[0])
            for linha in conn.execute(
                "SELECT desvio_metros FROM enderecos WHERE desvio_metros IS NOT NULL"
            )
        ]
    finally:
        conn.close()


def amostrar_enderecos(caminho, n, semente):
    """Amostra determinística de linhas `(logradouro, numero, localidade)`.

    `random.Random(semente).sample` sobre as linhas de `enderecos` ordenadas
    por `rowid`; `n` maior que a tabela devolve todos.
    """
    conn = abrir_base(caminho)
    try:
        linhas = conn.execute(
            "SELECT logradouro, numero, localidade FROM enderecos ORDER BY rowid"
        ).fetchall()
    finally:
        conn.close()
    if n >= len(linhas):
        return linhas
    return random.Random(semente).sample(linhas, n)


def criar_parser():
    """Argumentos da CLI da comparação de releases."""
    parser = argparse.ArgumentParser(
        description=(
            "Compara duas releases dos dados padronizados do CNEFE para um "
            "município (decisão 174)."
        )
    )
    parser.add_argument(
        "--estado", required=True,
        help="UF do município, por extenso ou sigla (ex.: MG, Minas Gerais).",
    )
    parser.add_argument(
        "--municipio", required=True,
        help='Nome do município (ex.: "Belo Horizonte").',
    )
    parser.add_argument(
        "--release-a",
        default=DATA_RELEASE,
        help="Release de referência (padrão: {}).".format(DATA_RELEASE),
    )
    parser.add_argument(
        "--release-b", required=True,
        help="Release candidata (ex.: v0.5.0).",
    )
    parser.add_argument(
        "--pasta", default=".",
        help="Pasta onde as bases .sqlite são geradas e reaproveitadas (padrão: diretório corrente).",
    )
    parser.add_argument(
        "--amostra", type=int, default=2000,
        help="Tamanho da amostra de endereços para o replay (padrão: 2000).",
    )
    parser.add_argument(
        "--semente", type=int, default=42,
        help="Semente da amostragem do replay (padrão: 42).",
    )
    return parser


def main(argv=None):
    """Executa a comparação; ver códigos de saída na docstring do módulo."""
    parser = criar_parser()
    args = parser.parse_args(argv)

    def progresso(msg):
        print(msg, file=sys.stderr)

    try:
        caminho_a, tempo_a = obter_base(
            args.pasta, args.estado, args.municipio, args.release_a, progresso=progresso
        )
        caminho_b, tempo_b = obter_base(
            args.pasta, args.estado, args.municipio, args.release_b, progresso=progresso
        )

        info_a = descrever_base(caminho_a)
        info_b = descrever_base(caminho_b)

        nomes_a = ler_nomes(caminho_a)
        nomes_b = ler_nomes(caminho_b)
        npf_a = nao_ponto_fixo(nomes_a)
        npf_b = nao_ponto_fixo(nomes_b)
        so_a, so_b = diferenca_nomes(nomes_a, nomes_b)

        desvios_a = percentis(ler_desvios(caminho_a))
        desvios_b = percentis(ler_desvios(caminho_b))

        pares = []
        for logradouro, numero, localidade in amostrar_enderecos(
            caminho_a, args.amostra, args.semente
        ):
            endereco = endereco_de_linha(logradouro, numero, localidade)
            if not endereco:
                continue
            pares.append(
                (
                    endereco,
                    tipo_do_resultado(CnefeGeocoder.geocode(endereco, {}, caminho_a)),
                    tipo_do_resultado(CnefeGeocoder.geocode(endereco, {}, caminho_b)),
                )
            )
        CnefeGeocoder.esquecer()
        replay = resumir_replay(pares)
    except (DuckDbAusente, BaseInvalida) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    motivos = avaliar_guardas(npf_a[0], npf_b[0], replay["exato_a"], replay["exato_b"])
    dados = {
        "info_a": info_a,
        "info_b": info_b,
        "tempo_a": tempo_a,
        "tempo_b": tempo_b,
        "npf_a": npf_a,
        "npf_b": npf_b,
        "so_a": so_a,
        "so_b": so_b,
        "desvios_a": desvios_a,
        "desvios_b": desvios_b,
        "replay": replay,
        "motivos": motivos,
    }
    print(formatar_relatorio(dados), end="")

    if motivos:
        for motivo in motivos:
            print(motivo, file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
