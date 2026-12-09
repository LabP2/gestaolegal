# Amostra de regressão OOXML

`EmbeddedDocument.docx` é a amostra da suíte Apache POI:
https://raw.githubusercontent.com/apache/poi/trunk/test-data/document/EmbeddedDocument.docx

Cópia sem alteração da amostra utilizada no reteste de 2026-12-09, sob Apache License 2.0 (LICENSE e NOTICE anexos).
SHA-256: `3cb521da0faab3b8a9e7c5d155961b4f5506fb2ceda8e69e0790d03ee01767f2`.

Contém relação OOXML `oleObject` e uma planilha OLE em `word/embeddings/`, com nome `.xls`. Serve exclusivamente para verificar recusa no upload e preservação do arquivo anterior na substituição. Os testes não executam nem extraem seu conteúdo em disco.
