"""Transcreve áudios e vídeos de uma pasta, com minutagem e separação de quem fala.

Uso:
    python transcrever.py "<pasta ou arquivo>" [--falantes N] [--modelo large-v3-turbo] [--refazer]
    python transcrever.py --word "<arquivo>.transcricao.json" --falante 1=JUÍZA --falante 2=TESTEMUNHA

Tudo roda no computador: o áudio não sai da máquina. Os modelos são baixados uma vez para
~/.claude/minuta/modelos (ou MINUTA_HOME/modelos). Para cada arquivo de mídia, grava ao lado dele:
    <nome>.transcricao.json      falas com início, fim e número do falante
    Transcrição - <nome>.docx    o texto com [hh:mm:ss] FALANTE: fala

O segundo uso (--word) troca "FALANTE 1" pelos nomes e refaz o Word. Dois números podem receber o mesmo nome
(1=JUÍZA 3=JUÍZA) quando o separador de vozes dividiu uma pessoa em duas.

Requisitos: pip install faster-whisper sherpa-onnx python-docx
"""
import argparse
import json
import os
import re
import sys
import tarfile
import time
import urllib.request
from datetime import date
from pathlib import Path

EXTENSOES = {".mp4", ".mkv", ".mov", ".avi", ".wmv", ".webm", ".m4v",
             ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wma", ".amr"}

URL_SEGMENTACAO = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/"
                   "sherpa-onnx-pyannote-segmentation-3-0.tar.bz2")
URL_VOZES = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
             "wespeaker_en_voxceleb_resnet34_LM.onnx")

CONTEXTO = ("Audiência na Justiça do Trabalho. Depoimento pessoal e oitiva de testemunhas perante o juízo, "
            "com perguntas da juíza e dos advogados do reclamante e da reclamada.")

TURNO_MAXIMO = 60.0  # segundos: fala mais longa ganha nova minutagem no fim de uma frase
PAUSA_FRASE = 0.8    # segundos de silêncio que encerram uma frase sem pontuação
# Semelhança mínima para duas falas serem da mesma voz. Medido em depoimentos reais (vídeo de audiência
# trabalhista): 0,5 dividia 4 pessoas em 33 vozes; 1,0 achou as 4.
LIMITE_VOZES = 1.0


def minuta_home():
    return Path(os.environ.get("MINUTA_HOME") or Path.home() / ".claude" / "minuta")


def pasta_modelos():
    p = minuta_home() / "modelos"
    p.mkdir(parents=True, exist_ok=True)
    return p


def minutagem(segundos):
    s = int(segundos)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


# ---------- juntar palavras e falantes (sem dependências, testado) ----------

def falante_da_palavra(inicio, fim, trechos):
    """Número do falante cujo trecho mais cobre a palavra; sem cobertura, o trecho mais próximo."""
    if not trechos:
        return 0
    melhor, cobertura = None, 0.0
    for t in trechos:
        c = min(fim, t["fim"]) - max(inicio, t["inicio"])
        if c > cobertura:
            melhor, cobertura = t["falante"], c
    if melhor is not None:
        return melhor
    meio = (inicio + fim) / 2
    return min(trechos, key=lambda t: min(abs(meio - t["inicio"]), abs(meio - t["fim"])))["falante"]


def dividir_frases(palavras, pausa=PAUSA_FRASE):
    """Corta as palavras em frases: no ponto final, interrogação ou exclamação, ou numa pausa longa."""
    frases, atual = [], []
    for i, p in enumerate(palavras):
        if not p["texto"].strip():
            continue
        atual.append(p)
        prox = palavras[i + 1]["inicio"] if i + 1 < len(palavras) else None
        if re.search(r"[.?!…]$", p["texto"].strip()) or prox is None or prox - p["fim"] > pausa:
            frases.append(atual)
            atual = []
    if atual:
        frases.append(atual)
    return frases


def falante_da_frase(frase, trechos):
    """A frase inteira fica com quem mais fala nela, para a troca de falante não cair no meio de uma frase."""
    if not trechos:
        return 0
    tempo = {}
    for p in frase:
        for t in trechos:
            c = min(p["fim"], t["fim"]) - max(p["inicio"], t["inicio"])
            if c > 0:
                tempo[t["falante"]] = tempo.get(t["falante"], 0) + c
    if tempo:
        return max(tempo, key=tempo.get)
    return falante_da_palavra(frase[0]["inicio"], frase[-1]["fim"], trechos)


def montar_falas(palavras, trechos, turno_maximo=TURNO_MAXIMO):
    """Junta frases seguidas do mesmo falante em falas. Fala longa ganha nova minutagem a cada turno_maximo."""
    falas = []
    for frase in dividir_frases(palavras):
        f = falante_da_frase(frase, trechos)
        texto = "".join(p["texto"] if p["texto"].startswith(" ") else " " + p["texto"] for p in frase)
        atual = falas[-1] if falas else None
        if atual is None or atual["falante"] != f or atual["fim"] - atual["inicio"] > turno_maximo:
            falas.append({"inicio": frase[0]["inicio"], "fim": frase[-1]["fim"], "falante": f, "texto": texto})
        else:
            atual["texto"] += texto
            atual["fim"] = frase[-1]["fim"]
    for f in falas:
        f["texto"] = re.sub(r"\s+", " ", f["texto"]).strip()
    return falas


def aplicar_nomes(falas, nomes):
    """Troca o número pelo nome e junta falas seguidas que ficaram com o mesmo nome."""
    saida = []
    for f in falas:
        nome = nomes.get(str(f["falante"]), f"FALANTE {f['falante'] + 1}")
        if saida and saida[-1]["nome"] == nome and f["inicio"] - saida[-1]["fim"] < 2.0 \
                and saida[-1]["fim"] - saida[-1]["inicio"] < TURNO_MAXIMO:
            saida[-1]["texto"] += " " + f["texto"]
            saida[-1]["fim"] = f["fim"]
        else:
            saida.append({**f, "nome": nome})
    return saida


def ler_nomes(pares):
    """['1=JUÍZA', '2=TESTEMUNHA'] -> {'0': 'JUÍZA', '1': 'TESTEMUNHA'} (o usuário conta a partir de 1)."""
    nomes = {}
    for par in pares or []:
        if "=" not in par:
            raise SystemExit(f"--falante deve ser NUMERO=NOME, recebi: {par}")
        n, nome = par.split("=", 1)
        nomes[str(int(n) - 1)] = nome.strip().upper()
    return nomes


# ---------- modelos ----------

def baixar(url, destino):
    if destino.exists():
        return destino
    print(f"Baixando {destino.name} (só na primeira vez)...", flush=True)
    tmp = destino.with_suffix(destino.suffix + ".parcial")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(destino)
    return destino


def modelos_de_voz():
    pasta = pasta_modelos()
    seg = pasta / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx"
    if not seg.exists():
        pacote = baixar(URL_SEGMENTACAO, pasta / "segmentacao.tar.bz2")
        with tarfile.open(pacote) as tar:
            tar.extractall(pasta, filter="data")
        pacote.unlink()
    vozes = baixar(URL_VOZES, pasta / URL_VOZES.rsplit("/", 1)[1])
    return seg, vozes


# ---------- transcrição ----------

def separar_vozes(audio, falantes):
    import sherpa_onnx
    seg, vozes = modelos_de_voz()
    config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(seg)),
            num_threads=os.cpu_count() or 4),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(vozes), num_threads=os.cpu_count() or 4),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=falantes or -1, threshold=LIMITE_VOZES),
        min_duration_on=0.3,
        min_duration_off=0.5,
    )
    if not config.validate():
        raise SystemExit("Configuração do separador de vozes inválida.")
    sd = sherpa_onnx.OfflineSpeakerDiarization(config)
    resultado = sd.process(audio).sort_by_start_time()
    return [{"inicio": r.start, "fim": r.end, "falante": r.speaker} for r in resultado]


def transcrever_audio(audio, duracao, modelo):
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("HF_HUB_VERBOSITY", "error")
    import warnings
    warnings.filterwarnings("ignore", module="huggingface_hub")
    from faster_whisper import WhisperModel
    m = WhisperModel(modelo, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4,
                     download_root=str(pasta_modelos() / "whisper"))
    segmentos, _ = m.transcribe(audio, language="pt", word_timestamps=True, vad_filter=True,
                                initial_prompt=CONTEXTO, beam_size=5, condition_on_previous_text=False)
    palavras, ultimo = [], -10
    for s in segmentos:
        for w in s.words or []:
            palavras.append({"inicio": w.start, "fim": w.end, "texto": w.word})
        pct = int(100 * s.end / duracao) if duracao else 0
        if pct >= ultimo + 10:
            print(f"  transcrição: {pct}%", flush=True)
            ultimo = pct
    return palavras


def ler_audio(arquivo):
    """Som do arquivo em 16 kHz mono, float32 entre -1 e 1 (o que Whisper e separador de vozes esperam)."""
    import av
    import numpy as np
    partes = []
    with av.open(str(arquivo)) as c:
        if not c.streams.audio:
            raise SystemExit(f"{arquivo.name} não tem som.")
        rs = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
        for quadro in c.decode(audio=0):
            partes += [f.to_ndarray().reshape(-1) for f in rs.resample(quadro)]
        partes += [f.to_ndarray().reshape(-1) for f in rs.resample(None)]
    return np.concatenate(partes).astype(np.float32) / 32768.0


def transcrever_arquivo(arquivo, modelo, falantes):
    print(f"\n{arquivo.name}", flush=True)
    inicio = time.time()
    audio = ler_audio(arquivo)
    duracao = len(audio) / 16000
    print(f"  duração: {minutagem(duracao)}. Separando as vozes...", flush=True)
    trechos = separar_vozes(audio, falantes)
    print(f"  {len({t['falante'] for t in trechos})} vozes encontradas. Transcrevendo...", flush=True)
    palavras = transcrever_audio(audio, duracao, modelo)
    falas = montar_falas(palavras, trechos)
    dados = {
        "arquivo": arquivo.name,
        "duracao": round(duracao, 2),
        "modelo": modelo,
        "transcrito_em": date.today().isoformat(),
        "nomes": {},
        "falas": [{**f, "inicio": round(f["inicio"], 2), "fim": round(f["fim"], 2)} for f in falas],
    }
    print(f"  pronto em {int(time.time() - inicio)} s.", flush=True)
    return dados


# ---------- Word ----------

def gerar_word(dados, destino):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt

    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(3.0)
    sec.top_margin = sec.bottom_margin = Cm(2.5)
    estilo = doc.styles["Normal"]
    estilo.font.name = "Times New Roman"
    estilo.font.size = Pt(12)
    estilo.paragraph_format.space_after = Pt(6)
    estilo.paragraph_format.line_spacing = 1.2

    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.add_run("TRANSCRIÇÃO DE DEPOIMENTO").bold = True

    for rotulo, valor in (("Arquivo", dados["arquivo"]), ("Duração", minutagem(dados["duracao"])),
                          ("Transcrito em", date.fromisoformat(dados["transcrito_em"]).strftime("%d/%m/%Y"))):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.add_run(f"{rotulo}: ").bold = True
        p.add_run(valor)

    aviso = doc.add_paragraph()
    aviso.paragraph_format.space_before = Pt(6)
    r = aviso.add_run("Transcrição automática. Antes de citar um trecho, confira na gravação pela minutagem.")
    r.font.size = Pt(10)

    for f in aplicar_nomes(dados["falas"], dados.get("nomes") or {}):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.add_run(f"[{minutagem(f['inicio'])}] {f['nome']}: ").bold = True
        p.add_run(f["texto"])

    try:
        doc.save(destino)
    except PermissionError:
        raise SystemExit(f"Não consegui gravar {destino.name}: feche o arquivo no Word e rode de novo.")
    return destino


def caminhos(arquivo):
    return (arquivo.with_name(arquivo.stem + ".transcricao.json"),
            arquivo.with_name(f"Transcrição - {arquivo.stem}.docx"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("alvo", nargs="?", help="pasta com os áudios/vídeos, ou um arquivo")
    ap.add_argument("--modelo", default="large-v3-turbo", help="modelo do Whisper (padrão: large-v3-turbo)")
    ap.add_argument("--falantes", type=int, help="quantas pessoas falam, se souber (melhora a separação)")
    ap.add_argument("--refazer", action="store_true", help="transcreve de novo mesmo se já houver transcrição")
    ap.add_argument("--word", metavar="JSON", help="refaz o Word de uma transcrição, com os nomes de --falante")
    ap.add_argument("--falante", action="append", metavar="N=NOME", help="ex.: --falante 1=JUÍZA (repetível)")
    a = ap.parse_args()

    if a.word:
        js = Path(a.word)
        dados = json.loads(js.read_text(encoding="utf-8"))
        dados["nomes"] = {**dados.get("nomes", {}), **ler_nomes(a.falante)}
        js.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
        destino = js.with_name(f"Transcrição - {js.name.removesuffix('.transcricao.json')}.docx")
        print(f"Word: {gerar_word(dados, destino)}")
        return

    if not a.alvo:
        ap.error("informe a pasta ou o arquivo")
    alvo = Path(a.alvo)
    if alvo.is_dir():
        arquivos = sorted(p for p in alvo.iterdir() if p.is_file() and p.suffix.lower() in EXTENSOES)
    elif alvo.is_file():
        arquivos = [alvo]
    else:
        raise SystemExit(f"Não encontrei: {alvo}")
    if not arquivos:
        raise SystemExit(f"Nenhum áudio ou vídeo em {alvo}")

    for arq in arquivos:
        js, docx = caminhos(arq)
        if js.exists() and not a.refazer:
            print(f"\n{arq.name}: já transcrito ({js.name}). Use --refazer para transcrever de novo.")
            continue
        dados = transcrever_arquivo(arq, a.modelo, a.falantes)
        js.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
        gerar_word(dados, docx)
        print(f"  {js.name}\n  {docx.name}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
