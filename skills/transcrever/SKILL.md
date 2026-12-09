---
name: transcrever
description: "Transcreve áudios e vídeos de uma pasta indicada pelo advogado (audiência, depoimento, oitiva de testemunha, reunião) em Word, com a minutagem e quem falou: [00:02:15] JUÍZA: pergunta / [00:02:19] TESTEMUNHA: resposta. Roda tudo no computador, sem enviar o áudio. Use SÓ quando o advogado pedir para transcrever ('transcreve os áudios da pasta X', 'passa esse depoimento para texto', 'degrava a audiência'). Não use ao redigir peça: áudio ou vídeo na pasta de um caso não é motivo para transcrever."
---

# Transcrever áudio e vídeo

Ferramenta avulsa: transcreve e entrega o texto, mais nada. Não redige, não resume, não leva a transcrição para
peça nenhuma. O advogado aponta a pasta onde estão os arquivos; nada é copiado para dentro do plugin.

Requisitos (uma vez): Python 3.9+ e `pip install faster-whisper sherpa-onnx python-docx`. Na primeira execução o
script baixa os modelos (cerca de 1,6 GB) para `~/.claude/minuta/modelos` (ou `MINUTA_HOME/modelos`). Depois disso
funciona sem internet. O áudio nunca sai do computador.

## Passos

1. Pergunte a pasta, se o advogado não disse. Use `--falantes` sempre que der para saber quantas pessoas falam:
   em audiência trabalhista costuma ser 4 (juízo, depoente e os dois advogados). Sem isso, o separador tende a juntar
   vozes parecidas; num teste real, a advogada da reclamada saiu como juíza até o número ser informado. Se o arquivo
   já foi transcrito e as vozes saíram misturadas, rode de novo com `--falantes N --refazer`.
2. Rode, em segundo plano, porque leva tempo (num notebook sem placa de vídeo, perto da duração do áudio):
   `python "<pasta da skill>/scripts/transcrever.py" "<pasta>" [--falantes N]`
   Para cada áudio ou vídeo da pasta, grava ao lado dele `<nome>.transcricao.json` e
   `Transcrição - <nome>.docx`. Arquivo já transcrito é pulado; `--refazer` transcreve de novo.
3. **Dê nome aos falantes.** O script só separa as vozes ("FALANTE 1", "FALANTE 2"). Leia o `.transcricao.json` e
   descubra quem é cada número pelo que diz: quem conduz e pergunta primeiro, compromissa, adverte e dita é o juízo;
   quem responde é a testemunha ou a parte; quem pergunta depois de "pela ordem" ou "dada a palavra" é advogado. Na
   dúvida, não chute: deixe `FALANTE N` e diga ao advogado. Se duas vozes forem a mesma pessoa, dê o mesmo nome às
   duas. Depois rode:
   `python "<pasta da skill>/scripts/transcrever.py" --word "<pasta>/<nome>.transcricao.json" --falante 1=JUÍZA --falante 2=TESTEMUNHA`
4. Entregue: onde está cada Word, a duração, quem você identificou e por quê, e os trechos de que desconfia
   (palavra sem sentido, nome próprio, fala atribuída à pessoa errada), com a minutagem.

## Nunca

- Corrigir, resumir ou "melhorar" o que foi dito. A transcrição é literal; erro do Whisper se aponta, não se reescreve.
- Copiar áudio, vídeo ou transcrição para dentro do plugin, de repositório ou da base de teses.
- Usar a transcrição para redigir peça sem o advogado pedir.
- Mandar o áudio para serviço on-line.
