#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Abre uma issue quando sai release novo do CNEFE (decisão 177).

Compara o `DATA_RELEASE` de `sig_bus/cnefe_base.py` com o último release de
`ipeaGIT/padronizacao_cnefe` e com o `data_release` do `geocodebr`. Só biblioteca
padrão; o DuckDB é opcional e serve apenas à conferência de esquema. O módulo
não importa `sig_bus` (o pacote puxa o QGIS): as constantes saem por `ast`.

Saída: 0 (nada novo, issue já existe ou issue aberta); 1 em erro de rede/API.
"""
import argparse
import ast
import json
import os
import re
import sys
import urllib.error
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CNEFE_BASE = os.path.join(RAIZ, "sig_bus", "cnefe_base.py")

API = "https://api.github.com"
REPO_PADRONIZACAO = "ipeaGIT/padronizacao_cnefe"
URL_RELEASE_LATEST = f"{API}/repos/{REPO_PADRONIZACAO}/releases/latest"
URL_CACHE_GEOCODEBR = f"{API}/repos/ipeaGIT/geocodebr/contents/r-package/R/cache.R"
REPO_PADRAO = "d-camargo/sig-bus"
ROTULO = {"name": "cnefe", "color": "1d76db",
          "description": "Base de endereços do CNEFE/IBGE"}
LIMITE_NOTAS = 4000
USER_AGENT = "sig-bus-cnefe-check"

_NOMES = ("DATA_RELEASE", "COLUNAS", "TABELAS_PARQUET", "URL_BASE_PARQUET")


# ---------------------------------------------------------------- funções puras
def ler_constantes(fonte):
    """Lê DATA_RELEASE, COLUNAS, TABELAS_PARQUET e URL_BASE_PARQUET do texto."""
    achadas = {}
    for no in ast.parse(fonte).body:
        if isinstance(no, ast.Assign):
            alvos = [a.id for a in no.targets if isinstance(a, ast.Name)]
        elif isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name):
            alvos = [no.target.id]
        else:
            continue
        for nome in alvos:
            if nome in _NOMES and no.value is not None:
                achadas[nome] = ast.literal_eval(no.value)
    faltam = [n for n in _NOMES if n not in achadas]
    if faltam:
        raise ValueError("constantes ausentes em cnefe_base: " + ", ".join(faltam))
    return achadas


def ler_release_geocodebr(texto):
    """Extrai `data_release <- "vX.Y.Z"` do cache.R do geocodebr (ou None)."""
    m = re.search(r'data_release\s*<-\s*"([^"]+)"', texto or "")
    return m.group(1) if m else None


def versao_tupla(v):
    """`vX.Y.Z` -> (X, Y, Z); None se não casar com o formato."""
    m = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", (v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def versoes_novas(nossa, candidatas):
    """Candidatas mais novas que `nossa`, sem duplicatas, da mais nova à mais antiga."""
    base = versao_tupla(nossa)
    if base is None:
        return []
    vistas = []
    for c in candidatas:
        t = versao_tupla(c)
        if t is not None and t > base and c.strip() not in vistas:
            vistas.append(c.strip())
    return sorted(vistas, key=versao_tupla, reverse=True)


def issue_existente(issues, versao):
    """Primeira issue (aberta ou fechada, não PR) cujo título cita a versão."""
    for it in issues:
        if "pull_request" in it:
            continue
        if versao in (it.get("title") or ""):
            return it
    return None


def titulo_issue(versao, nossa):
    return f"CNEFE: dados {versao} disponíveis (o plugin usa {nossa})"


def _secao_esquema(faltantes, motivo):
    if motivo:
        return f"não conferido ({motivo})"
    if not faltantes:
        return "conferido: todas as colunas presentes"
    linhas = ["faltam colunas:"]
    for tabela, cols in faltantes.items():
        linhas.append(f"- `{tabela}`: " + ", ".join(f"`{c}`" for c in cols))
    return "\n".join(linhas)


def montar_issue(versao, nossa, release, geocodebr, faltantes=None, motivo_esquema=None):
    """Devolve (título, corpo). `faltantes` = {tabela: [colunas]} ou None.

    `motivo_esquema` preenchido significa "não conferido".
    """
    release = release or {}
    notas = release.get("body") or ""
    aviso = ""
    if len(notas) > LIMITE_NOTAS:
        notas = notas[:LIMITE_NOTAS]
        aviso = f"_(notas cortadas em {LIMITE_NOTAS} caracteres; veja o release completo)_"
    # Texto de terceiros: em bloco cercado, @menções e #N não viram notificação/link.
    maior = max((len(m) for m in re.findall(r"`+", notas)), default=0)
    cerca = "`" * max(3, maior + 1)
    bloco = [f"{cerca}text", notas, cerca]
    if aviso:
        bloco += ["", aviso]
    link = release.get("html_url") or f"https://github.com/{REPO_PADRONIZACAO}/releases/tag/{versao}"
    if geocodebr is None:
        adotou = "não foi possível ler a versão do `geocodebr`."
    elif versao_tupla(geocodebr) is not None and versao_tupla(geocodebr) >= versao_tupla(versao):
        adotou = f"sim, o `geocodebr` já usa `{geocodebr}`."
    else:
        adotou = f"ainda não, o `geocodebr` usa `{geocodebr}`."
    corpo = "\n".join([
        f"Saiu a versão **{versao}** dos dados do CNEFE padronizado; o plugin usa **{nossa}**.",
        "",
        f"- Versão do plugin: `{nossa}`",
        f"- Versão nova: `{versao}`",
        f"- Release: {link}",
        f"- `geocodebr` já adotou: {adotou}",
        "",
        "## Esquema",
        "",
        _secao_esquema(faltantes, motivo_esquema),
        "",
        "<details><summary>Notas do release</summary>",
        "",
        *bloco,
        "",
        "</details>",
        "",
        "## Checklist",
        "",
        "- [ ] comparar com scripts/comparar_releases_cnefe.py",
        "- [ ] trocar DATA_RELEASE em sig_bus/cnefe_base.py",
        "- [ ] rodar a suíte",
        "- [ ] registrar no CHANGELOG",
        "",
        "---",
        "Aberta automaticamente por .github/workflows/cnefe-release.yml",
        "",
    ])
    return titulo_issue(versao, nossa), corpo


# -------------------------------------------------------------------------- I/O
def http_real(metodo, url, corpo=None, token=None, raw=False):
    """Requisição à API. Devolve JSON decodificado (ou texto, se `raw`)."""
    cab = {"User-Agent": USER_AGENT,
           "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json"}
    if token:
        cab["Authorization"] = f"Bearer {token}"
    dados = None
    if corpo is not None:
        dados = json.dumps(corpo).encode("utf-8")
        cab["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
    with urllib.request.urlopen(req, timeout=30) as resp:
        texto = resp.read().decode("utf-8")
    if raw:
        return texto
    return json.loads(texto) if texto else None


def duckdb_schema_real(url):
    """Nomes das colunas de um parquet remoto, via DuckDB (levanta se faltar)."""
    import duckdb  # noqa: PLC0415 - opcional
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    linhas = con.execute("SELECT name FROM parquet_schema(?)", [url]).fetchall()
    return [r[0] for r in linhas]


def conferir_esquema(versao, consts, duckdb_schema):
    """(faltantes, motivo). `motivo` não vazio = não conferido."""
    faltantes = {}
    try:
        for tabela, arquivo in consts["TABELAS_PARQUET"].items():
            url = consts["URL_BASE_PARQUET"].format(release=versao, arquivo=arquivo)
            presentes = set(duckdb_schema(url))
            ausentes = [c for c in consts["COLUNAS"][tabela] if c not in presentes]
            if ausentes:
                faltantes[tabela] = ausentes
    except ImportError:
        return None, "DuckDB não instalado"
    except Exception as exc:  # noqa: BLE001 - qualquer falha vira "não conferido"
        return None, f"{type(exc).__name__}: {exc}"
    return faltantes, None


def main(argv=None, http=None, duckdb_schema=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="só imprime título e corpo, sem criar rótulo nem issue")
    args = ap.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN") or None
    repo = os.environ.get("GITHUB_REPOSITORY") or REPO_PADRAO
    if http is None:
        def http(metodo, url, corpo=None, raw=False):
            return http_real(metodo, url, corpo, token=token, raw=raw)
    if duckdb_schema is None:
        duckdb_schema = duckdb_schema_real

    try:
        with open(CNEFE_BASE, encoding="utf-8") as f:
            consts = ler_constantes(f.read())
        nossa = consts["DATA_RELEASE"]

        release = http("GET", URL_RELEASE_LATEST)
        geocodebr = ler_release_geocodebr(http("GET", URL_CACHE_GEOCODEBR, raw=True))
        candidatas = [(release or {}).get("tag_name"), geocodebr]
        novas = versoes_novas(nossa, [c for c in candidatas if c])
        if not novas:
            print("nada novo")
            return 0

        issues = http("GET", f"{API}/repos/{repo}/issues?labels=cnefe&state=all&per_page=100")
        rotulo_criado = False
        for versao in novas:
            if issue_existente(issues or [], versao):
                print(f"já existe issue para {versao}")
                continue
            faltantes, motivo = conferir_esquema(versao, consts, duckdb_schema)
            rel = release if (release or {}).get("tag_name") == versao else {}
            titulo, corpo = montar_issue(versao, nossa, rel, geocodebr, faltantes, motivo)
            if args.dry_run:
                print(titulo)
                print()
                print(corpo)
                continue
            if not rotulo_criado:
                try:
                    http("POST", f"{API}/repos/{repo}/labels", ROTULO)
                except urllib.error.HTTPError as exc:
                    if exc.code != 422:
                        raise
                rotulo_criado = True
            http("POST", f"{API}/repos/{repo}/issues",
                 {"title": titulo, "body": corpo, "labels": ["cnefe"]})
            print(f"issue aberta: {titulo}")
    except (urllib.error.URLError, urllib.error.HTTPError) as exc:
        print(f"erro de rede/API: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
