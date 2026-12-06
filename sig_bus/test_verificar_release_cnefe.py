# -*- coding: utf-8 -*-
"""Verificador de release do CNEFE (decisão 177). Sem rede: `http` e
`duckdb_schema` são injetados."""
import importlib.util
import io
import os
import sys
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

_spec = importlib.util.spec_from_file_location(
    "verificar_release_cnefe", os.path.join(RAIZ, "scripts", "verificar_release_cnefe.py"))
V = importlib.util.module_from_spec(_spec)
sys.modules["verificar_release_cnefe"] = V
_spec.loader.exec_module(V)

from sig_bus import cnefe_base  # noqa: E402

NOSSA = cnefe_base.DATA_RELEASE
NOVA = "v99.0.0"


class HttpFalso:
    def __init__(self, tag=NOVA, geocodebr=None, issues=(), rotulo_422=False, falha=None):
        self.tag = tag
        self.geocodebr = geocodebr or tag
        self.issues = list(issues)
        self.rotulo_422 = rotulo_422
        self.falha = falha
        self.posts = []

    def __call__(self, metodo, url, corpo=None, raw=False):
        if self.falha:
            raise self.falha
        if metodo == "POST":
            self.posts.append((url, corpo))
            if url.endswith("/labels") and self.rotulo_422:
                raise urllib.error.HTTPError(url, 422, "exists", {}, None)
            return {}
        if "releases/latest" in url:
            return {"tag_name": self.tag, "body": "notas do release",
                    "html_url": "https://exemplo/release", "published_at": "2026-01-01"}
        if url.endswith("cache.R"):
            return f'data_release <- "{self.geocodebr}"\nresto <- 1\n'
        if "/issues" in url:
            return self.issues
        raise AssertionError(url)


def esquema_completo(url):
    return list(cnefe_base.COLUNAS["enderecos"]) + list(cnefe_base.COLUNAS["logradouros"])


def rodar(http, duckdb_schema=esquema_completo, args=()):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = V.main(list(args), http=http, duckdb_schema=duckdb_schema)
    return rc, out.getvalue(), err.getvalue()


class TestFuncoesPuras(unittest.TestCase):
    def test_ler_constantes_arquivo_real(self):
        with open(os.path.join(RAIZ, "sig_bus", "cnefe_base.py"), encoding="utf-8") as f:
            c = V.ler_constantes(f.read())
        self.assertEqual(c["DATA_RELEASE"], cnefe_base.DATA_RELEASE)
        self.assertEqual(c["COLUNAS"], cnefe_base.COLUNAS)
        self.assertEqual(c["TABELAS_PARQUET"], cnefe_base.TABELAS_PARQUET)
        self.assertEqual(c["URL_BASE_PARQUET"], cnefe_base.URL_BASE_PARQUET)

    def test_ler_constantes_ausente(self):
        with self.assertRaises(ValueError):
            V.ler_constantes('DATA_RELEASE = "v1.0.0"\n')

    def test_ler_release_geocodebr(self):
        self.assertEqual(V.ler_release_geocodebr('data_release <- "v0.5.0"\nx'), "v0.5.0")
        self.assertEqual(V.ler_release_geocodebr('data_release<-  "v1.2.3"'), "v1.2.3")
        self.assertIsNone(V.ler_release_geocodebr("nada"))

    def test_versao_tupla(self):
        self.assertEqual(V.versao_tupla("v0.10.2"), (0, 10, 2))
        self.assertGreater(V.versao_tupla("v0.10.0"), V.versao_tupla("v0.9.9"))
        for ruim in ("0.5.0", "v0.5", "v0.5.0-rc1", "", None):
            self.assertIsNone(V.versao_tupla(ruim))

    def test_versoes_novas(self):
        self.assertEqual(V.versoes_novas("v0.4.1", ["v0.5.0", "v0.5.0", "v0.4.1", "v0.3.0"]),
                         ["v0.5.0"])
        self.assertEqual(V.versoes_novas("v0.4.1", ["v0.5.0", "v0.6.0"]), ["v0.6.0", "v0.5.0"])
        self.assertEqual(V.versoes_novas("v0.4.1", ["v0.4.1", "lixo", "v0.4.0"]), [])

    def test_issue_existente(self):
        issues = [
            {"title": "CNEFE: dados v0.5.0 disponíveis", "state": "open", "pull_request": {}},
            {"title": "CNEFE: dados v0.6.0 disponíveis", "state": "closed"},
        ]
        self.assertIsNone(V.issue_existente(issues, "v0.5.0"))
        self.assertIs(V.issue_existente(issues, "v0.6.0"), issues[1])

    def test_montar_issue(self):
        rel = {"body": "x" * 5000, "html_url": "https://exemplo/r"}
        titulo, corpo = V.montar_issue("v0.5.0", "v0.4.1", rel, "v0.5.0")
        self.assertEqual(titulo, "CNEFE: dados v0.5.0 disponíveis (o plugin usa v0.4.1)")
        self.assertIn("https://exemplo/r", corpo)
        self.assertIn("já usa `v0.5.0`", corpo)
        self.assertIn("<details><summary>Notas do release</summary>", corpo)
        self.assertIn("cortadas em 4000", corpo)
        self.assertNotIn("x" * 4001, corpo)
        for item in ("- [ ] comparar com scripts/comparar_releases_cnefe.py",
                     "- [ ] trocar DATA_RELEASE em sig_bus/cnefe_base.py",
                     "- [ ] rodar a suíte", "- [ ] registrar no CHANGELOG"):
            self.assertIn(item, corpo)
        self.assertTrue(corpo.strip().endswith(
            "Aberta automaticamente por .github/workflows/cnefe-release.yml"))

    def _fora_da_cerca(self, corpo):
        fora, dentro = [], False
        for linha in corpo.splitlines():
            if linha.startswith("```"):
                dentro = not dentro
                continue
            if not dentro:
                fora.append(linha)
        return fora

    def test_notas_em_cerca(self):
        rel = {"body": "obrigado @fulano, ver #45"}
        _, corpo = V.montar_issue("v0.5.0", "v0.4.1", rel, None)
        self.assertIn("```text\nobrigado @fulano, ver #45\n```", corpo)
        self.assertFalse([l for l in self._fora_da_cerca(corpo) if "@fulano" in l])

    def test_notas_com_crases_usam_cerca_maior(self):
        rel = {"body": "antes\n```\ncodigo @fulano\n```\ndepois"}
        _, corpo = V.montar_issue("v0.5.0", "v0.4.1", rel, None)
        self.assertIn("````text\n", corpo)
        self.assertIn("\n````\n", corpo)

    def test_aviso_de_corte_depois_da_cerca(self):
        rel = {"body": "x" * 5000}
        _, corpo = V.montar_issue("v0.5.0", "v0.4.1", rel, None)
        self.assertGreater(corpo.index("notas cortadas"), corpo.rindex("\n```\n"))

    def test_montar_issue_esquema(self):
        _, ok = V.montar_issue("v0.5.0", "v0.4.1", {}, "v0.4.1", {}, None)
        self.assertIn("conferido: todas as colunas presentes", ok)
        self.assertIn("ainda não", ok)
        _, falta = V.montar_issue("v0.5.0", "v0.4.1", {}, None, {"enderecos": ["lat"]}, None)
        self.assertIn("`enderecos`: `lat`", falta)
        _, nao = V.montar_issue("v0.5.0", "v0.4.1", {}, None, None, "sem rede")
        self.assertIn("não conferido (sem rede)", nao)


class TestMain(unittest.TestCase):
    def test_dry_run_sem_post(self):
        http = HttpFalso()
        rc, out, _ = rodar(http, args=["--dry-run"])
        self.assertEqual(rc, 0)
        self.assertEqual(http.posts, [])
        self.assertIn(f"CNEFE: dados {NOVA} disponíveis (o plugin usa {NOSSA})", out)

    def test_abre_uma_issue(self):
        http = HttpFalso()
        rc, _, _ = rodar(http)
        self.assertEqual(rc, 0)
        rotulos = [p for p in http.posts if p[0].endswith("/labels")]
        issues = [p for p in http.posts if p[0].endswith("/issues")]
        self.assertEqual(len(rotulos), 1)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0][1]["title"],
                         f"CNEFE: dados {NOVA} disponíveis (o plugin usa {NOSSA})")
        self.assertEqual(issues[0][1]["labels"], ["cnefe"])

    def test_rotulo_ja_existe_422(self):
        http = HttpFalso(rotulo_422=True)
        rc, _, _ = rodar(http)
        self.assertEqual(rc, 0)
        self.assertEqual(len([p for p in http.posts if p[0].endswith("/issues")]), 1)

    def test_issue_fechada_bloqueia(self):
        http = HttpFalso(issues=[{"title": f"CNEFE: dados {NOVA} disponíveis", "state": "closed"}])
        rc, _, _ = rodar(http)
        self.assertEqual(rc, 0)
        self.assertEqual(http.posts, [])

    def test_versao_antiga_ou_igual_nao_abre(self):
        for tag in ("v0.0.1", NOSSA):
            http = HttpFalso(tag=tag)
            rc, out, _ = rodar(http)
            self.assertEqual(rc, 0)
            self.assertIn("nada novo", out)
            self.assertEqual(http.posts, [])

    def test_so_geocodebr_novo(self):
        http = HttpFalso(tag=NOSSA, geocodebr=NOVA)
        rc, _, _ = rodar(http)
        self.assertEqual(rc, 0)
        self.assertEqual(len([p for p in http.posts if p[0].endswith("/issues")]), 1)

    def test_esquema_com_coluna_faltando(self):
        def faltando(url):
            return [c for c in esquema_completo(url) if c != "lat"]
        _, out, _ = rodar(HttpFalso(), duckdb_schema=faltando, args=["--dry-run"])
        self.assertIn("faltam colunas", out)
        self.assertIn("`lat`", out)

    def test_esquema_completo(self):
        _, out, _ = rodar(HttpFalso(), args=["--dry-run"])
        self.assertIn("conferido: todas as colunas presentes", out)

    def test_sem_duckdb_ou_com_erro(self):
        def quebra(url):
            raise RuntimeError("sem rede para o parquet")
        _, out, _ = rodar(HttpFalso(), duckdb_schema=quebra, args=["--dry-run"])
        self.assertIn("não conferido (RuntimeError: sem rede para o parquet)", out)

        def sem_pacote(url):
            raise ImportError("duckdb")
        _, out, _ = rodar(HttpFalso(), duckdb_schema=sem_pacote, args=["--dry-run"])
        self.assertIn("não conferido (DuckDB não instalado)", out)

    def test_erro_de_rede_sai_1(self):
        http = HttpFalso(falha=urllib.error.URLError("sem rede"))
        rc, _, err = rodar(http)
        self.assertEqual(rc, 1)
        self.assertIn("sem rede", err)

    def test_erro_de_api_sai_1(self):
        http = HttpFalso(falha=urllib.error.HTTPError("u", 500, "boom", {}, None))
        rc, _, err = rodar(http)
        self.assertEqual(rc, 1)
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
