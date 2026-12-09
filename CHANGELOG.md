# Changelog

## 1.1.0 (2026-12-09)

- `minuta:transcrever`: ferramenta avulsa que transcreve os áudios e vídeos de uma pasta indicada pelo advogado e gera
  um Word com minutagem e quem falou. Whisper (faster-whisper) e separação de vozes (sherpa-onnx) no próprio
  computador, sem conta em serviço externo. Só roda quando o advogado pede; o agente redator não a usa.

## 1.0.0 (2026-11-18)

Primeira versão pronta para uso, depois de dois testes de ponta a ponta (inicial e contestação, casos fictícios) e de
revisão jurídica e de código.

- Agente: regras explícitas de conflito de interesse, sigilo (acordo, testemunhas e estratégia fora da peça),
  precedente vinculante contrário (tese, eventualidade e risco no relatório) e credibilidade (não negar o que os
  documentos do próprio cliente provam).
- Word: folha A4 quando não há timbrado (antes saía em Carta); travessão também barrado no quadro e no valor do rol;
  largura segura para timbrado sem tamanho de página.
- Base de teses: o relatório de anonimização avisa que contém os dados originais e não deve ser compartilhado.
- Scripts imprimem acentos corretamente no terminal do Windows.
- README: permissões, tempo e custo medidos.

## 0.4.0 (2026-11-18)

- `minuta:documento` monta o rol de pedidos (bloco `pedido`: letra em negrito, reflexos recuados que recomeçam a cada
  pedido, pontilhado até o valor na margem direita) e o quadro das verbas rescisórias (bloco `tabela`: Arial 11,
  cabeçalho e total em cinza, colunas de 6,8 + 3,4 + 3,4 cm). Antes, os dois tinham de ser ajustados à mão no Word.
- O agente `minuta:redator` usa os blocos novos e, se não puder rodar os scripts, deixa o `conteudo.json` e os comandos
  exatos no relatório, em vez de parar.
- Testado de ponta a ponta num caso fictício: a minuta saiu sem erro na conferência e com as divergências e lacunas do
  caso apontadas no relatório.

## 0.3.0 (2026-11-18)

- Agente `redator`: redige a peça inteira de um caso a partir dos documentos (leitura, mapa, teses da base, redação,
  conferência, Word no timbrado e relatório de pendências na pasta do caso).
- `skills/escrita/scripts/conferir.py`: conferência mecânica do `conteudo.json` antes do Word, com erros (travessão,
  primeira pessoa, negrito aberto, "Súm.", folhas em réplica/CRRO/RO, marcador no RO, inicial sem rol) e avisos
  (pendências, tópico sem pedido em negrito, dados do perfil sem preencher, parágrafo longo, hora "7:30", "(a)").
- O lembrete do hook passa a indicar o agente para a peça inteira.

## 0.2.0 (2026-11-18)

- O plugin passa a se chamar `minuta` (antes `praxis`), e o repositório, `minuta-trabalhista`. Os comandos viram
  `/minuta:perfil`, `/minuta:lembrar` etc.
- A pasta pessoal passa a ser `~/.claude/minuta` e as variáveis, `MINUTA_HOME` e `MINUTA_STATE_DIR`. Quem já usava:
  renomeie `~/.claude/praxis` para `~/.claude/minuta`.

## 0.1.0 (2026-11-18)

Primeira versão.

- `minuta:escrita`: regras de escrita, formatação e estrutura de inicial, contestação, réplica, CRRO e RO.
- `minuta:documento`: gera o `.docx` sobre o timbrado do próprio escritório, com negrito e itálico automáticos.
- `minuta:teses`: monta a base de teses a partir das petições do advogado, anonimizada e só no computador dele, com
  relatório do que foi trocado e do que sobrou; busca e mostra a tese literal.
- `minuta:perfil` e `minuta:lembrar`: perfil do escritório e gosto pessoal, em `~/.claude/minuta`.
- Lembrete por hook quando o pedido é uma peça trabalhista.
- Testes de privacidade no CI: CPF, CNPJ, processo, OAB, telefone e e-mail só fictícios; nenhum documento ou base.
