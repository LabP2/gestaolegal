# Avisos de terceiros

O Gestão Legal é distribuído sob a AGPL-3.0 (`LICENSE`). Este arquivo lista
componentes de terceiros cuja licença pede aviso próprio na distribuição do
código e das imagens. Ele vai também na imagem da API (`/code`), junto com
`LICENSES/`.

## docxtpl

- Uso: preenchimento dos modelos DOCX de documento
  (`gestaolegal/services/documentos/`).
- Versão: 0.20.2 (travada em `uv.lock`).
- Autor: Eric Lapouyade.
- Licença: LGPL-2.1-only. Texto em `LICENSES/LGPL-2.1-only.txt` (também em
  <https://spdx.org/licenses/LGPL-2.1-only.html>).
- Fonte: <https://github.com/elapouya/python-docx-template> e
  <https://pypi.org/project/docxtpl/0.20.2/>.
- Usada como dependência Python separada, instalada do PyPI e sem
  modificação. Para trocá-la por outra versão ou por uma cópia modificada, basta
  alterar a dependência em `pyproject.toml`/`uv.lock` e reconstruir a imagem.
  A licença da biblioteca não se aplica aos documentos que ela gera.

## Montserrat

- Uso: fonte da interface (`web/static/fonts/`).
- Autores: The Montserrat Project Authors.
- Licença: SIL Open Font License 1.1 (<https://openfontlicense.org>).
- Fonte: <https://github.com/JulietaUla/Montserrat>.

## DejaVu

As fontes DejaVu não fazem parte do repositório nem das imagens publicadas
(conferido em 18/12/2026 no repositório e na imagem base `python:3.11-slim`).
Se passarem a ser incluídas, entram aqui com a licença delas (licença Bitstream
Vera com as adições DejaVu, domínio público nas partes próprias).
