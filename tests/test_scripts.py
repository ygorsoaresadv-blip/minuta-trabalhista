"""Testes dos scripts Python, com petições e timbrado fictícios criados na hora."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

RAIZ = Path(__file__).resolve().parent.parent


def carregar(nome, caminho):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gerar_docx = carregar("gerar_docx", "skills/documento/scripts/gerar_docx.py")
montar_base = carregar("montar_base", "skills/teses/scripts/montar_base.py")
buscar_teses = carregar("buscar_teses", "skills/teses/scripts/buscar_teses.py")
conferir = carregar("conferir", "skills/escrita/scripts/conferir.py")
transcrever = carregar("transcrever", "skills/transcrever/scripts/transcrever.py")


def titulo(doc, texto):
    doc.add_paragraph().add_run(texto).bold = True


def peticao_ficticia(caminho, nome="FULANA DE TESTE SOBRENOMEFICTICIO"):
    d = Document()
    d.add_paragraph("AO JUÍZO DA __ª VARA DO TRABALHO DE CIDADE – UF")
    d.add_paragraph(f"{nome}, brasileira, solteira, portadora do RG nº 00.000.000-0, inscrita no CPF sob o nº "
                    "000.000.000-00, residente na Rua das Flores Imaginárias, 123, CEP 01234-567, telefone (11) 90000-0000, "
                    "e-mail fulana@example.com, vem propor a presente:")
    titulo(d, "RECLAMAÇÃO TRABALHISTA")
    d.add_paragraph("em face de EMPRESA FICTÍCIA DE TESTE LTDA, inscrita no CNPJ sob o nº 00.000.000/0001-00, pelas razões:")
    titulo(d, "DAS HORAS EXTRAS E REFLEXOS")
    d.add_paragraph(f"A parte reclamante, {nome.title()}, trabalhava para a EMPRESA FICTÍCIA DE TESTE LTDA das 8h às 18h, "
                    "conforme processo 0000000-00.2024.5.02.0000, sem receber as horas extras devidas, nos termos do "
                    "art. 59 da CLT. A Sobrenomeficticio sempre cumpriu a jornada.")
    d.add_paragraph("Requer, portanto, a condenação da reclamada ao pagamento de horas extras e reflexos.")
    titulo(d, "DOS PEDIDOS")
    d.add_paragraph("Diante do exposto, requer a parte reclamante:")
    d.add_paragraph("a) o pagamento de horas extras excedentes à 8ª diária, com adicional de 50%;")
    d.add_paragraph("Termos em que,")
    d.add_paragraph("pede deferimento.")
    d.add_paragraph("Advogado Fictício")
    d.save(caminho)


class TestMontarBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        (self.pasta / "peticoes").mkdir()
        peticao_ficticia(self.pasta / "peticoes" / "2026.01.10 inicial.docx")
        self.home = self.pasta / "home"
        os.environ["MINUTA_HOME"] = str(self.home)

    def tearDown(self):
        os.environ.pop("MINUTA_HOME", None)
        self.tmp.cleanup()

    def montar(self):
        montar_base.main([str(self.pasta / "peticoes"), "--tipo", "inicial"])
        base = json.loads((self.home / "teses" / "inicial" / "base-teses.json").read_text(encoding="utf-8"))
        rel = (self.home / "teses" / "inicial" / "relatorio-anonimizacao.md").read_text(encoding="utf-8")
        return base, rel

    def test_anonimiza_dados_pessoais(self):
        base, rel = self.montar()
        bruto = json.dumps(base, ensure_ascii=False)
        for dado in ["FULANA", "Fulana", "Sobrenomeficticio", "000.000.000-00", "00.000.000/0001-00", "Flores",
                     "01234-567", "90000-0000", "fulana@", "0000000-00.2024", "EMPRESA FICTÍCIA"]:
            self.assertNotIn(dado, bruto, dado)
        self.assertIn("[RECLAMANTE]", bruto)
        self.assertIn("[1ª RECLAMADA]", bruto)
        self.assertIn("[PROCESSO]", bruto)
        self.assertIn("Trocados por marcador", rel)
        self.assertIn("contém os dados pessoais originais", rel)

    def test_guarda_a_tese_e_o_pedido(self):
        base, _ = self.montar()
        self.assertEqual([t["h"] for t in base["teses"]], ["DAS HORAS EXTRAS E REFLEXOS"])
        self.assertIn("art. 59 da CLT", base["teses"][0]["vars"][0]["ps"][0]["t"])
        self.assertEqual(base["teses"][0]["vars"][0]["arq"], "Petição de 10/01/2026")
        self.assertTrue(any("horas extras excedentes" in p["t"] for p in base["pedidos"]))
        self.assertFalse(any("Advogado" in p["t"] for p in base["pedidos"]))

    def test_termos_extras(self):
        self.home.mkdir(parents=True)
        (self.home / "anonimizar-extra.txt").write_text("das 8h às 18h\n", encoding="utf-8")
        base, _ = self.montar()
        self.assertIn("[ANONIMIZADO]", json.dumps(base, ensure_ascii=False))

    def test_recusa_gravar_dentro_de_repositorio(self):
        repo = self.pasta / "repo"
        (repo / ".git").mkdir(parents=True)
        with self.assertRaises(SystemExit):
            montar_base.main([str(self.pasta / "peticoes"), "--saida", str(repo / "base")])

    def test_busca(self):
        self.montar()
        self.assertEqual(buscar_teses.pontuar(buscar_teses.carregar("inicial")["teses"][0], ["horas"]) > 0, True)


class TestGerarDocx(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        os.environ["MINUTA_HOME"] = str(self.pasta / "home")

    def tearDown(self):
        os.environ.pop("MINUTA_HOME", None)
        self.tmp.cleanup()

    def test_usa_o_timbrado_e_apaga_o_corpo(self):
        timbrado = Document()
        timbrado.sections[0].header.paragraphs[0].text = "ESCRITÓRIO FICTÍCIO"
        timbrado.add_paragraph("texto antigo que deve sumir")
        timbrado.save(self.pasta / "timbrado.docx")
        saida = self.pasta / "peca.docx"
        gerar_docx.gerar(gerar_docx.PAGINA_DE_TESTE, saida, timbrado=self.pasta / "timbrado.docx")
        doc = Document(saida)
        self.assertEqual(doc.sections[0].header.paragraphs[0].text, "ESCRITÓRIO FICTÍCIO")
        textos = [p.text for p in doc.paragraphs]
        self.assertNotIn("texto antigo que deve sumir", textos)
        self.assertIn("RECLAMAÇÃO TRABALHISTA", textos)

    def test_sem_timbrado_usa_folha_em_branco_a4(self):
        self.assertIsNone(gerar_docx.gerar(gerar_docx.PAGINA_DE_TESTE, self.pasta / "a.docx"))
        s = Document(self.pasta / "a.docx").sections[0]
        self.assertAlmostEqual(s.page_width.cm, 21, places=1)
        self.assertAlmostEqual(s.page_height.cm, 29.7, places=1)

    def test_recusa_travessao_no_quadro_e_no_valor(self):
        with self.assertRaises(ValueError):
            gerar_docx.gerar([{"type": "tabela", "linhas": [["a — b"]]}], self.pasta / "e.docx")
        with self.assertRaises(ValueError):
            gerar_docx.gerar([{"type": "pedido", "text": "x;", "valor": "R$ 1,00 — teste"}], self.pasta / "f.docx")

    def test_formato_do_perfil(self):
        perfil = self.pasta / "perfil.md"
        perfil.write_text('---\nfonte: "Arial"\ntamanho: "11"\n---\n# Perfil\n', encoding="utf-8")
        saida = self.pasta / "b.docx"
        gerar_docx.gerar([{"type": "paragraph", "text": "Texto."}], saida, perfil=perfil)
        run = Document(saida).paragraphs[0].runs[0]
        self.assertEqual((run.font.name, run.font.size.pt), ("Arial", 11))

    def test_destaques_automaticos(self):
        so_partes, completo = gerar_docx.compilar(["Fulana de Tal"])
        segs = gerar_docx.segmentar("Fulana de Tal recebia R$ 1.000,00, in verbis, conforme a Súmula nº 338 do TST.",
                                    so_partes, completo)
        negritos = [t for t, b, i in segs if b]
        italicos = [t for t, b, i in segs if i]
        self.assertIn("FULANA DE TAL", negritos)
        self.assertIn("R$ 1.000,00", negritos)
        self.assertIn("Súmula nº 338 do TST.", negritos)
        self.assertEqual(italicos, ["in verbis"])

    def test_recusa_travessao_e_negrito_aberto(self):
        with self.assertRaises(ValueError):
            gerar_docx.gerar([{"type": "paragraph", "text": "a — b"}], self.pasta / "c.docx")
        with self.assertRaises(ValueError):
            gerar_docx.gerar([{"type": "paragraph", "text": "**aberto"}], self.pasta / "d.docx")


class TestRolETabela(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        os.environ["MINUTA_HOME"] = str(self.pasta / "home")

    def tearDown(self):
        os.environ.pop("MINUTA_HOME", None)
        self.tmp.cleanup()

    def test_letras(self):
        self.assertEqual([gerar_docx.letra_do_rol(n) for n in (1, 2, 26, 27)], ["a", "b", "z", "aa"])

    def test_rol_com_letras_reflexos_e_pontilhado(self):
        blocos = [
            {"type": "pedido", "text": "o pagamento de **horas extras**;", "valor": "R$ 100,00"},
            {"type": "pedido", "nivel": 2, "text": "reflexos em DSR;", "valor": "R$ 10,00"},
            {"type": "pedido", "nivel": 2, "text": "reflexos em férias + 1/3;", "valor": "A deferir"},
            {"type": "pedido", "text": "a justiça gratuita;"},
            {"type": "pedido", "nivel": 2, "text": "reflexo de teste;"},
        ]
        saida = self.pasta / "rol.docx"
        gerar_docx.gerar(blocos, saida)
        ps = Document(saida).paragraphs
        self.assertEqual([p.text.split(" ")[0] for p in ps], ["a)", "a.", "b.", "b)", "a."])
        self.assertTrue(ps[0].runs[0].bold)
        self.assertTrue(ps[0].text.endswith("	R$ 100,00"))
        self.assertTrue(ps[0].runs[-1].bold)
        tab = ps[0].paragraph_format.tab_stops[0]
        self.assertEqual(str(tab.leader), str(gerar_docx.WD_TAB_LEADER.DOTS))
        self.assertNotIn("	", ps[3].text)
        self.assertGreater(ps[1].paragraph_format.left_indent, 0)

    def test_quadro_de_verbas(self):
        blocos = [{"type": "tabela", "total": True, "linhas": [
            ["Verbas Rescisórias", "Proporção", "Valores"], ["Saldo de Salário", "29 dias", "R$"],
            ["Total a ser pago", "", "R$"]]}]
        saida = self.pasta / "quadro.docx"
        gerar_docx.gerar(blocos, saida)
        doc = Document(saida)
        tab = doc.tables[0]
        self.assertEqual(len(tab.rows), 3)
        cab = tab.cell(0, 0).paragraphs[0].runs[0]
        self.assertTrue(cab.bold)
        self.assertEqual(cab.font.name, "Arial")
        self.assertIn('w:fill="BFBFBF"', tab.cell(0, 0)._tc.xml)
        self.assertIn('w:fill="BFBFBF"', tab.cell(2, 0)._tc.xml)
        self.assertNotIn("BFBFBF", tab.cell(1, 0)._tc.xml)
        self.assertFalse(tab.cell(1, 0).paragraphs[0].runs[0].bold)


class TestConferir(unittest.TestCase):
    BOA = [
        {"type": "config", "partes": ["Fulana de Tal"]},
        {"type": "heading", "text": "RECLAMAÇÃO TRABALHISTA"},
        {"type": "heading", "text": "DAS HORAS EXTRAS E REFLEXOS", "align": "justify"},
        {"type": "paragraph", "text": "A reclamante trabalhava das 8h às 18h, nos termos do art. 59 da CLT."},
        {"type": "paragraph", "text": "Requer, portanto, o pagamento de **horas extras** e reflexos."},
        {"type": "heading", "text": "DOS PEDIDOS", "align": "justify"},
        {"type": "paragraph", "text": "a) o pagamento de **horas extras**;", "indent": False},
        {"type": "paragraph", "text": "[ADVOGADO]", "align": "center", "indent": False},
    ]

    def test_peca_boa_so_avisa_o_perfil(self):
        erros, avisos = conferir.conferir(self.BOA, "inicial")
        self.assertEqual(erros, [])
        self.assertEqual(len(avisos), 1)
        self.assertIn("[ADVOGADO]", avisos[0])

    def test_erros(self):
        ruim = [
            {"type": "heading", "text": "DO INTERVALO", "align": "justify"},
            {"type": "paragraph", "text": "Requeremos o intervalo — conforme Súm. 437 do TST, fls. 12."},
            {"type": "paragraph", "text": "[PENDENTE: data] e **aberto"},
        ]
        erros, avisos = conferir.conferir(ruim, "ro")
        texto = " ".join(erros)
        for trecho in ["travessão", "primeira pessoa", "Súm.", "folhas", "marcador no RO", "negrito aberto", "DOS PEDIDOS"]:
            if trecho == "DOS PEDIDOS":
                self.assertNotIn(trecho, texto)  # só a inicial exige rol
            else:
                self.assertIn(trecho, texto, trecho)

    def test_topico_sem_pedido_em_negrito(self):
        blocos = [{"type": "heading", "text": "DO DANO MORAL", "align": "justify"},
                  {"type": "paragraph", "text": "Requer a condenação ao pagamento de indenização."}]
        _, avisos = conferir.conferir(blocos, "contestacao")
        self.assertTrue(any("DO DANO MORAL" in a for a in avisos))

    def test_jurisprudencia_nao_e_conferida_como_texto_do_advogado(self):
        blocos = [{"type": "jurisprudencia", "text": "Entendemos que o Relator(a) decidiu às 7:30, fls. 3."}]
        self.assertEqual(conferir.conferir(blocos, "replica"), ([], []))


class TestTranscrever(unittest.TestCase):
    """Só a parte que junta palavras e falantes e o Word; Whisper e separador de vozes não rodam aqui."""

    TRECHOS = [{"inicio": 0.0, "fim": 3.0, "falante": 0}, {"inicio": 3.2, "fim": 6.0, "falante": 1}]
    PALAVRAS = [{"inicio": 0.1, "fim": 0.5, "texto": " Qual"}, {"inicio": 0.6, "fim": 1.0, "texto": " o"},
                {"inicio": 1.1, "fim": 1.6, "texto": " horário?"}, {"inicio": 3.4, "fim": 3.9, "texto": " Das"},
                {"inicio": 4.0, "fim": 4.4, "texto": " 8h"}, {"inicio": 4.5, "fim": 5.0, "texto": " às"},
                {"inicio": 5.1, "fim": 5.5, "texto": " 18h."}]

    def test_minutagem(self):
        self.assertEqual(transcrever.minutagem(0), "00:00:00")
        self.assertEqual(transcrever.minutagem(3725.9), "01:02:05")

    def test_separa_pergunta_e_resposta(self):
        falas = transcrever.montar_falas(self.PALAVRAS, self.TRECHOS)
        self.assertEqual([(f["falante"], f["texto"]) for f in falas],
                         [(0, "Qual o horário?"), (1, "Das 8h às 18h.")])
        self.assertAlmostEqual(falas[1]["inicio"], 3.4)

    def test_troca_de_falante_nao_corta_a_frase(self):
        # o separador de vozes erra a borda: "horário?" cai no trecho do outro falante
        trechos = [{"inicio": 0.0, "fim": 1.2, "falante": 0}, {"inicio": 1.2, "fim": 6.0, "falante": 1}]
        falas = transcrever.montar_falas(self.PALAVRAS, trechos)
        self.assertEqual([(f["falante"], f["texto"]) for f in falas],
                         [(0, "Qual o horário?"), (1, "Das 8h às 18h.")])

    def test_palavra_fora_de_trecho_vai_para_o_mais_proximo(self):
        self.assertEqual(transcrever.falante_da_palavra(6.3, 6.6, self.TRECHOS), 1)
        self.assertEqual(transcrever.falante_da_palavra(1.0, 2.0, []), 0)

    def test_fala_longa_ganha_nova_minutagem_no_fim_da_frase(self):
        # fala contínua de 100 s: a frase que passa de 60 s não é cortada no meio, a próxima ganha minutagem
        palavras = [{"inicio": float(i), "fim": i + 1.0, "texto": " fim." if i == 70 else " palavra"}
                    for i in range(100)]
        falas = transcrever.montar_falas(palavras, [{"inicio": 0, "fim": 200, "falante": 0}])
        self.assertEqual(len(falas), 2)
        self.assertTrue(falas[0]["texto"].endswith("fim."))
        self.assertEqual(falas[1]["inicio"], 71.0)

    def test_nomes_contam_de_um_e_juntam_vozes_da_mesma_pessoa(self):
        nomes = transcrever.ler_nomes(["1=juíza", "3=Juíza", "2=TESTEMUNHA"])
        self.assertEqual(nomes, {"0": "JUÍZA", "2": "JUÍZA", "1": "TESTEMUNHA"})
        falas = [{"inicio": 0, "fim": 2, "falante": 0, "texto": "Bom dia."},
                 {"inicio": 2.5, "fim": 4, "falante": 2, "texto": "Qual o horário?"},
                 {"inicio": 4.5, "fim": 6, "falante": 1, "texto": "Das 8h às 18h."},
                 {"inicio": 7, "fim": 8, "falante": 3, "texto": "Pela ordem."}]
        saida = transcrever.aplicar_nomes(falas, nomes)
        self.assertEqual([(f["nome"], f["texto"]) for f in saida],
                         [("JUÍZA", "Bom dia. Qual o horário?"), ("TESTEMUNHA", "Das 8h às 18h."),
                          ("FALANTE 4", "Pela ordem.")])

    def test_word_tem_minutagem_e_nome_em_negrito(self):
        dados = {"arquivo": "audiencia.mp4", "duracao": 6.0, "modelo": "teste", "transcrito_em": "2026-01-02",
                 "nomes": {"0": "JUÍZA"}, "falas": transcrever.montar_falas(self.PALAVRAS, self.TRECHOS)}
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "t.docx"
            transcrever.gerar_word(dados, destino)
            paragrafos = Document(destino).paragraphs
        textos = [p.text for p in paragrafos]
        self.assertIn("[00:00:00] JUÍZA: Qual o horário?", textos)
        self.assertIn("[00:00:03] FALANTE 2: Das 8h às 18h.", textos)
        fala = next(p for p in paragrafos if p.text.startswith("[00:00:03]"))
        self.assertTrue(fala.runs[0].bold)
        self.assertNotIn("—", "".join(textos))


if __name__ == "__main__":
    unittest.main()
