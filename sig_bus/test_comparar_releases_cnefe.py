# -*- coding: utf-8 -*-
"""Testes de `scripts/comparar_releases_cnefe.py` (decisão 174).

Funções puras, relatório e CLI de ponta a ponta com bases SQLite montadas
à mão em diretório temporário: sem rede, sem DuckDB, sem Qt."""
import importlib.util
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

_spec = importlib.util.spec_from_file_location(
    "comparar_releases_cnefe",
    os.path.join(RAIZ, "scripts", "comparar_releases_cnefe.py"),
)
C = importlib.util.module_from_spec(_spec)
sys.modules["comparar_releases_cnefe"] = C
_spec.loader.exec_module(C)

from sig_bus.address_format import parse_address  # noqa: E402
from sig_bus.cnefe_base import DATA_RELEASE, VERSAO_ESQUEMA, BaseInvalida  # noqa: E402
from sig_bus.cnefe_geocoder import CnefeGeocoder  # noqa: E402


class TestConstantesEDocstring(unittest.TestCase):
    """Constantes de guarda e o contrato documentado na docstring do módulo."""

    def test_constantes(self):
        self.assertIsInstance(C.TIPOS_EXATOS, tuple)
        self.assertEqual(C.TIPOS_EXATOS, ("dn03", "dn04"))
        self.assertEqual(C.LIMITE_NAO_PONTO_FIXO_PP, 0.5)
        self.assertEqual(C.LIMITE_QUEDA_EXATO_PP, 2.0)
        self.assertEqual(C.MAX_EXEMPLOS, 20)

    def test_docstring_do_modulo(self):
        doc = C.__doc__ or ""
        self.assertIn("174", doc)
        for codigo in ("0", "1", "3"):
            self.assertIn(codigo, doc)


class TestNaoPontoFixo(unittest.TestCase):
    """nao_ponto_fixo: taxa e exemplos dos nomes que divergem da normalização."""

    def test_todos_ponto_fixo(self):
        self.assertIsInstance(C.nao_ponto_fixo(["RUA DRESDE"]), tuple)
        self.assertEqual(C.nao_ponto_fixo(["RUA DRESDE"]), (0.0, []))

    def test_misto(self):
        self.assertEqual(
            C.nao_ponto_fixo(["RUA DRESDE", "AV AMAZONAS"]),
            (0.5, ["AV AMAZONAS"]),
        )

    def test_vazio(self):
        self.assertEqual(C.nao_ponto_fixo([]), (0.0, []))

    def test_ignora_vazios_e_duplicatas(self):
        self.assertEqual(
            C.nao_ponto_fixo(["", "AV AMAZONAS", "AV AMAZONAS"]),
            (1.0, ["AV AMAZONAS"]),
        )


class TestDiferencaNomes(unittest.TestCase):
    """diferenca_nomes: listas ordenadas de nomes exclusivos de cada base."""

    def test_sobras_ordenadas(self):
        self.assertEqual(
            C.diferenca_nomes(["RUA A", "RUA B", "RUA C"], ["RUA B", "RUA D"]),
            (["RUA A", "RUA C"], ["RUA D"]),
        )


class TestPercentis(unittest.TestCase):
    """percentis: interpolação linear, chaves inteiras e None ignorado."""

    def test_um_a_cem(self):
        p = C.percentis(list(range(1, 101)))
        self.assertEqual(sorted(p), [50, 90, 99])
        self.assertTrue(all(isinstance(chave, int) for chave in p))
        self.assertAlmostEqual(p[50], 50.5, places=6)
        self.assertAlmostEqual(p[90], 90.1, places=6)
        self.assertAlmostEqual(p[99], 99.01, places=6)

    def test_vazio_devolve_none(self):
        self.assertEqual(C.percentis([]), {50: None, 90: None, 99: None})

    def test_none_ignorado(self):
        p = C.percentis([None] + list(range(100, 0, -1)) + [None])
        self.assertAlmostEqual(p[50], 50.5, places=6)
        self.assertAlmostEqual(p[90], 90.1, places=6)
        self.assertAlmostEqual(p[99], 99.01, places=6)
        self.assertEqual(C.percentis([None, None]), {50: None, 90: None, 99: None})


class TestEnderecoDeLinha(unittest.TestCase):
    """endereco_de_linha: os três formatos e a ida-e-volta com parse_address."""

    def test_tres_formatos(self):
        self.assertEqual(
            C.endereco_de_linha("AVENIDA AMAZONAS", 1020, "CENTRO"),
            "AVENIDA AMAZONAS, 1020, CENTRO",
        )
        self.assertEqual(
            C.endereco_de_linha("AVENIDA AMAZONAS", 1020, None),
            "AVENIDA AMAZONAS, 1020",
        )
        self.assertEqual(
            C.endereco_de_linha("AVENIDA AMAZONAS", None, "CENTRO"),
            "AVENIDA AMAZONAS",
        )

    def test_ida_e_volta_parse_address(self):
        casos = [
            ("AVENIDA AMAZONAS, 1020, CENTRO",
             {"logradouro": "AVENIDA AMAZONAS", "numero": "1020", "bairro": "CENTRO"}),
            ("AVENIDA AMAZONAS, 1020",
             {"logradouro": "AVENIDA AMAZONAS", "numero": "1020", "bairro": None}),
            ("AVENIDA AMAZONAS",
             {"logradouro": "AVENIDA AMAZONAS", "numero": None, "bairro": None}),
        ]
        for texto, partes in casos:
            self.assertEqual(parse_address(texto), partes)


class TestTipoDoResultado(unittest.TestCase):
    """tipo_do_resultado: tipo do primeiro candidato ou sem_resultado."""

    def test_extrai_ou_sem_resultado(self):
        self.assertEqual(C.tipo_do_resultado([{"tipo_resultado": "dn03"}]), "dn03")
        self.assertEqual(C.tipo_do_resultado([]), "sem_resultado")


class TestResumirReplay(unittest.TestCase):
    """resumir_replay: distribuições, taxas de acerto exato e perdidos."""

    def test_distribuicoes_taxas_e_perdidos(self):
        pares = [
            ("E1", "dn03", "dn03"),
            ("E2", "dn04", "sem_resultado"),
            ("E3", "dn03", "da04"),
            ("E4", "dl04", "dl04"),
        ]
        resumo = C.resumir_replay(pares)
        self.assertEqual(resumo["distribuicao_a"], Counter({"dn03": 2, "dn04": 1, "dl04": 1}))
        self.assertEqual(
            resumo["distribuicao_b"],
            Counter({"dn03": 1, "sem_resultado": 1, "da04": 1, "dl04": 1}),
        )
        self.assertEqual(resumo["exato_a"], 0.75)
        self.assertEqual(resumo["exato_b"], 0.25)
        self.assertEqual(resumo["perdidos"], ["E2", "E3"])

    def test_amostra_vazia(self):
        resumo = C.resumir_replay([])
        self.assertEqual(resumo["exato_a"], 0.0)
        self.assertEqual(resumo["exato_b"], 0.0)
        self.assertEqual(resumo["perdidos"], [])


class TestAvaliarGuardas(unittest.TestCase):
    """avaliar_guardas: limites em pp, reprovando só estritamente acima."""

    def test_igualar_os_limites_passa(self):
        self.assertEqual(C.avaliar_guardas(0.0, 0.005, 0.95, 0.93), [])

    def test_nao_ponto_fixo_acima_reprova(self):
        motivos = C.avaliar_guardas(0.0, 0.0051, 0.95, 0.95)
        self.assertEqual(len(motivos), 1)
        self.assertIn("REPROVADO:", motivos[0])
        self.assertIn("0.00", motivos[0])
        self.assertIn("0.51", motivos[0])
        self.assertIn("0.50", motivos[0])

    def test_queda_exato_acima_reprova(self):
        motivos = C.avaliar_guardas(0.0, 0.0, 0.95, 0.9299)
        self.assertEqual(len(motivos), 1)
        self.assertIn("REPROVADO:", motivos[0])
        self.assertIn("95.00", motivos[0])
        self.assertIn("92.99", motivos[0])
        self.assertIn("2.00", motivos[0])

    def test_as_duas_guardas_reprovam_juntas(self):
        motivos = C.avaliar_guardas(0.0, 0.0051, 0.95, 0.9299)
        self.assertEqual(len(motivos), 2)
        self.assertNotEqual(motivos[0], motivos[1])
        for motivo in motivos:
            self.assertTrue(motivo.startswith("REPROVADO:"))


class TestFormatarRelatorio(unittest.TestCase):
    """formatar_relatorio: seções, geração, veredito e truncamento."""

    @staticmethod
    def _dados(**sobreposicooes):
        dados = {
            "info_a": {
                "estado": "MG",
                "municipio": "BELO HORIZONTE",
                "data_release": "v0.4.1",
                "enderecos": 4,
                "logradouros": 4,
            },
            "info_b": {
                "estado": "MG",
                "municipio": "BELO HORIZONTE",
                "data_release": "v0.5.0",
                "enderecos": 4,
                "logradouros": 4,
            },
            "tempo_a": 12.3,
            "tempo_b": None,
            "npf_a": C.nao_ponto_fixo(["RUA DRESDE"]),
            "npf_b": C.nao_ponto_fixo(["AV NPF B 00"]),
            "so_a": [],
            "so_b": [],
            "desvios_a": C.percentis([4.0, 6.0, 8.0, 12.0]),
            "desvios_b": C.percentis([4.0, 6.0, 8.0, 12.0]),
            "replay": C.resumir_replay([
                (C.endereco_de_linha("AVENIDA AMAZONAS", 1020, "CENTRO"), "dn03", "dn03"),
                (C.endereco_de_linha("RUA DRESDE", 42, "SAVASSI"), "dn04", "sem_resultado"),
            ]),
            "motivos": [],
        }
        dados.update(sobreposicooes)
        return dados

    def test_cabecalhos_e_geracao(self):
        rel = C.formatar_relatorio(self._dados())
        for cabecalho in (
            "## 1. Bases",
            "## 2. Nomes que não são ponto fixo",
            "## 3. Nomes só em A / só em B",
            "## 4. desvio_metros",
            "## 5. Replay",
            "## Veredito",
        ):
            self.assertIn(cabecalho, rel)
        self.assertIn("{:.1f} s".format(12.3), rel)
        self.assertIn("reaproveitada", rel)

    def test_veredito_aprovado_e_reprovado(self):
        aprovado = C.formatar_relatorio(self._dados(motivos=[]))
        self.assertIn("APROVADO", aprovado)

        motivos = C.avaliar_guardas(0.0, 0.0051, 0.95, 0.9299)
        reprovado = C.formatar_relatorio(self._dados(motivos=motivos))
        self.assertNotIn("APROVADO", reprovado)
        for motivo in motivos:
            self.assertIn(motivo, reprovado)

    def test_trunca_em_max_exemplos(self):
        so_a = ["RUA SO A {:02d}".format(i) for i in range(25)]
        npf_b = C.nao_ponto_fixo(["AV NPF B {:02d}".format(i) for i in range(25)])
        perdidos = [
            C.endereco_de_linha("RUA PERDIDA {:02d}".format(i), 10, "CENTRO")
            for i in range(25)
        ]
        replay = C.resumir_replay(
            [(endereco, "dn03", "sem_resultado") for endereco in perdidos]
        )
        rel = C.formatar_relatorio(
            self._dados(so_a=so_a, npf_b=npf_b, replay=replay)
        )
        for visivel, cortado in (
            ("RUA SO A 19", "RUA SO A 20"),
            ("AV NPF B 19", "AV NPF B 20"),
            ("RUA PERDIDA 19, 10, CENTRO", "RUA PERDIDA 20, 10, CENTRO"),
        ):
            self.assertIn(visivel, rel)
            self.assertNotIn(cortado, rel)
        self.assertIn("(+5)", rel)


# ------------------------------------------------------------------ I/O e CLI

#: (logradouro, numero, localidade, lat, lon, desvio_metros, n_casos)
_ENDERECOS = (
    ("AVENIDA AMAZONAS", 1020, "CENTRO", -19.9210, -43.9400, 6.0, 4),
    ("RUA DRESDE", 42, "SAVASSI", -19.9350, -43.9300, 4.0, 2),
    ("PRACA DA LIBERDADE", 10, "FUNCIONARIOS", -19.9320, -43.9380, 8.0, 3),
    ("ALAMEDA DOS ANJOS", 500, "PAMPULHA", -19.8600, -43.9700, 12.0, 1),
)

#: (logradouro, localidade, lat, lon, desvio_metros, n_casos)
_LOGRADOUROS = (
    ("AVENIDA AMAZONAS", "CENTRO", -19.9210, -43.9400, 6.0, 4),
    ("RUA DRESDE", "SAVASSI", -19.9350, -43.9300, 4.0, 2),
    ("PRACA DA LIBERDADE", "FUNCIONARIOS", -19.9320, -43.9380, 8.0, 3),
    ("ALAMEDA DOS ANJOS", "PAMPULHA", -19.8600, -43.9700, 12.0, 1),
)


def _montar_base(caminho, enderecos=_ENDERECOS, logradouros=_LOGRADOUROS,
                 release="v0.4.1", estado="MG", municipio="BELO HORIZONTE"):
    """Cria à mão a base SQLite de uma release, no esquema do construir_base."""
    conn = sqlite3.connect(caminho)
    try:
        conn.execute(
            "CREATE TABLE enderecos (estado TEXT, municipio TEXT, logradouro TEXT, "
            "numero INTEGER, localidade TEXT, lat REAL, lon REAL, "
            "desvio_metros REAL, n_casos INTEGER, endereco_completo TEXT)"
        )
        conn.execute(
            "CREATE TABLE logradouros (estado TEXT, municipio TEXT, logradouro TEXT, "
            "localidade TEXT, lat REAL, lon REAL, desvio_metros REAL, "
            "n_casos INTEGER, endereco_completo TEXT)"
        )
        conn.executemany(
            "INSERT INTO enderecos VALUES (?,?,?,?,?,?,?,?,?,?)",
            [
                (estado, municipio, log, num, loc, lat, lon, desvio, casos,
                 "{}, {} - {}".format(log, num, loc))
                for log, num, loc, lat, lon, desvio, casos in enderecos
            ],
        )
        conn.executemany(
            "INSERT INTO logradouros VALUES (?,?,?,?,?,?,?,?,?)",
            [
                (estado, municipio, log, loc, lat, lon, desvio, casos,
                 "{}, {}".format(log, loc))
                for log, loc, lat, lon, desvio, casos in logradouros
            ],
        )
        conn.execute("CREATE TABLE metadata (chave TEXT PRIMARY KEY, valor TEXT)")
        conn.executemany(
            "INSERT INTO metadata (chave, valor) VALUES (?, ?)",
            [
                ("estado", estado),
                ("municipio", municipio),
                ("data_release", release),
                ("gerado_em", "2026-08-20T00:00:00"),
                ("versao_esquema", str(VERSAO_ESQUEMA)),
            ],
        )
        conn.commit()
    finally:
        conn.close()
    return caminho


class TestCaminhoBase(unittest.TestCase):
    """caminho_base: determinismo com UF/município normalizados."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def test_normalizacao_iguala_caminhos(self):
        self.assertEqual(
            C.caminho_base(self.pasta, "MG", "Belo Horizonte", "v0.4.1"),
            C.caminho_base(self.pasta, "Minas Gerais", "  belo   horizonte ", "v0.4.1"),
        )

    def test_release_diferente_e_sufixo_sqlite(self):
        caminho = C.caminho_base(self.pasta, "MG", "Belo Horizonte", "v0.4.1")
        self.assertNotEqual(
            caminho, C.caminho_base(self.pasta, "MG", "Belo Horizonte", "v0.5.0")
        )
        self.assertTrue(caminho.endswith(".sqlite"))

    def test_estado_ou_municipio_vazio_levanta(self):
        with self.assertRaises(BaseInvalida):
            C.caminho_base(self.pasta, "", "Belo Horizonte", "v0.4.1")
        with self.assertRaises(BaseInvalida):
            C.caminho_base(self.pasta, "MG", "", "v0.4.1")


class TestObterBase(unittest.TestCase):
    """obter_base: reaproveita arquivo existente e injeta o construir."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def test_reaproveita_existente_sem_construir(self):
        caminho = C.caminho_base(self.pasta, "MG", "Belo Horizonte", "v0.4.1")
        _montar_base(caminho, release="v0.4.1")

        def nao_deve_rodar(*args, **kwargs):
            raise AssertionError("construir não deveria ser chamado")

        self.assertEqual(
            C.obter_base(self.pasta, "MG", "Belo Horizonte", "v0.4.1",
                         construir=nao_deve_rodar),
            (caminho, None),
        )

    def test_constroi_quando_falta(self):
        recebido = {}

        def construir(estado, municipio, caminho, progresso=None, release=None):
            recebido["estado"] = estado
            recebido["municipio"] = municipio
            recebido["caminho"] = caminho
            recebido["release"] = release
            _montar_base(caminho, release=release)

        caminho, segundos = C.obter_base(
            self.pasta, "MG", "Belo Horizonte", "v0.5.0", construir=construir)

        self.assertEqual(
            caminho, C.caminho_base(self.pasta, "MG", "Belo Horizonte", "v0.5.0"))
        self.assertIsInstance(segundos, float)
        self.assertGreaterEqual(segundos, 0.0)
        self.assertTrue(os.path.isfile(caminho))
        self.assertEqual(recebido["estado"], "MG")
        self.assertEqual(recebido["municipio"], "Belo Horizonte")
        self.assertEqual(recebido["caminho"], caminho)
        self.assertEqual(recebido["release"], "v0.5.0")


class TestLeituras(unittest.TestCase):
    """ler_nomes, ler_desvios e amostrar_enderecos sobre a base montada."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.caminho = C.caminho_base(self._tmp.name, "MG", "Belo Horizonte", "v0.4.1")

    def tearDown(self):
        self._tmp.cleanup()

    def test_ler_nomes_devolve_set_dos_distintos(self):
        logradouros = list(_LOGRADOUROS) + [
            ("RUA DRESDE", "CENTRO", -19.9300, -43.9350, 5.0, 1),
        ]
        _montar_base(self.caminho, logradouros=logradouros)
        nomes = C.ler_nomes(self.caminho)
        self.assertIsInstance(nomes, set)
        self.assertEqual(
            nomes,
            {"AVENIDA AMAZONAS", "RUA DRESDE", "PRACA DA LIBERDADE",
             "ALAMEDA DOS ANJOS"},
        )

    def test_ler_desvios_filtrados_na_ordem_da_tabela(self):
        enderecos = list(_ENDERECOS) + [
            ("RUA PONTA GROSSA", 7, "CENTRO", -19.9000, -43.9300, None, 1),
        ]
        _montar_base(self.caminho, enderecos=enderecos)
        self.assertEqual(C.ler_desvios(self.caminho), [6.0, 4.0, 8.0, 12.0])

    def test_amostrar_mesma_semente_devolve_mesma_lista(self):
        _montar_base(self.caminho)
        a1 = C.amostrar_enderecos(self.caminho, 2, 42)
        a2 = C.amostrar_enderecos(self.caminho, 2, 42)
        self.assertEqual(a1, a2)
        self.assertEqual(len(a1), 2)
        self.assertTrue(all(len(linha) == 3 for linha in a1))

    def test_amostrar_semente_diferente_devolve_lista_diferente(self):
        _montar_base(self.caminho)
        self.assertNotEqual(
            C.amostrar_enderecos(self.caminho, 2, 42),
            C.amostrar_enderecos(self.caminho, 2, 43),
        )

    def test_amostrar_n_maior_que_a_tabela_devolve_tudo(self):
        _montar_base(self.caminho)
        self.assertEqual(
            [tuple(linha) for linha in C.amostrar_enderecos(self.caminho, 10, 42)],
            [
                ("AVENIDA AMAZONAS", 1020, "CENTRO"),
                ("RUA DRESDE", 42, "SAVASSI"),
                ("PRACA DA LIBERDADE", 10, "FUNCIONARIOS"),
                ("ALAMEDA DOS ANJOS", 500, "PAMPULHA"),
            ],
        )

    def test_amostrar_n_zero_devolve_vazio(self):
        _montar_base(self.caminho)
        self.assertEqual(C.amostrar_enderecos(self.caminho, 0, 42), [])


class TestCriarParser(unittest.TestCase):
    """criar_parser: valores padrão da CLI."""

    def test_padroes(self):
        args = C.criar_parser().parse_args(
            ["--estado", "MG", "--municipio", "Belo Horizonte",
             "--release-b", "v0.5.0"]
        )
        self.assertEqual(args.release_a, DATA_RELEASE)
        self.assertEqual(args.release_b, "v0.5.0")
        self.assertEqual(args.pasta, ".")
        self.assertEqual(args.amostra, 2000)
        self.assertEqual(args.semente, 42)


class TestMain(unittest.TestCase):
    """main de ponta a ponta: 0 aprovado, 3 reprovado, 1 base inválida."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.argv = [
            "--estado", "MG",
            "--municipio", "Belo Horizonte",
            "--release-a", "v0.4.1",
            "--release-b", "v0.5.0",
            "--pasta", self._tmp.name,
            "--amostra", "10",
            "--semente", "42",
        ]

    def tearDown(self):
        CnefeGeocoder.esquecer()
        self._tmp.cleanup()

    def _montar(self, release, enderecos=_ENDERECOS, logradouros=_LOGRADOUROS):
        return _montar_base(
            C.caminho_base(self._tmp.name, "MG", "Belo Horizonte", release),
            enderecos=enderecos,
            logradouros=logradouros,
            release=release,
        )

    @staticmethod
    def _rodar(argv):
        saida, erro = io.StringIO(), io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erro):
            codigo = C.main(list(argv))
        return codigo, saida.getvalue(), erro.getvalue()

    def test_bases_iguais_devolve_zero(self):
        self._montar("v0.4.1")
        self._montar("v0.5.0")
        codigo, saida, erro = self._rodar(self.argv)
        self.assertEqual(codigo, 0)
        self.assertIn("APROVADO", saida)
        self.assertIn("v0.4.1", saida)
        self.assertIn("v0.5.0", saida)
        self.assertNotIn("REPROVADO:", erro)

    def test_base_b_sem_logradouro_devolve_tres(self):
        self._montar("v0.4.1")
        self._montar(
            "v0.5.0",
            enderecos=[e for e in _ENDERECOS if e[0] != "ALAMEDA DOS ANJOS"],
            logradouros=[l for l in _LOGRADOUROS if l[0] != "ALAMEDA DOS ANJOS"],
        )
        codigo, saida, erro = self._rodar(self.argv)
        self.assertEqual(codigo, 3)
        self.assertIn("REPROVADO:", erro)
        self.assertIn("REPROVADO", saida)
        self.assertIn("ALAMEDA DOS ANJOS", saida)

    def test_base_invalida_devolve_um(self):
        with open(C.caminho_base(self._tmp.name, "MG", "Belo Horizonte", "v0.4.1"),
                  "wb") as arquivo:
            arquivo.write(b"nao e sqlite")
        self._montar("v0.5.0")
        codigo, _, erro = self._rodar(self.argv)
        self.assertEqual(codigo, 1)
        self.assertTrue(erro.strip())


if __name__ == "__main__":
    unittest.main()
