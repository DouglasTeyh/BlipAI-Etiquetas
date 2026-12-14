# BlipAI-Etiquetas

Aplicativo desktop Windows em **Python + PySide6 (Qt 6)** para impressão térmica de etiquetas (**PPLB / RAW**, 3 colunas de 33×17 mm) integrado ao Webhook BlipAI / Casa do Bebê.

## Recursos Principais
- **Fila em tempo real:** busca e long-polling contínuo com o Webhook (`/api/etiquetas/produtos`), sem travar a interface.
- **Remoção de itens (etiquetas):** remova etiquetas individuais (botão `✕` na linha ou no painel lateral), em lote (`Remover` ou tecla `Delete`) ou zere a fila (`Limpar fila`), com opção padrão de confirmar no servidor para que itens indesejados não retornem ao recarregar.
- **Pré-visualização térmica fiel:** mostra exatamente as linhas de nome, cor/tamanho, preço, SKU e barras antes de imprimir.
- **Edição e impressão:** ajuste de cópias, duplicação, busca, ordenação, exportação CSV, seleção de impressora RAW (`win32print`) e calibração de offsets X/Y em `Configurações`.

## Build Automático (.exe)
Toda alteração enviada para o branch `main` executa o GitHub Actions (`windows-latest`), roda os testes automatizados (`pytest`) e gera `BlipAI-Etiquetas.exe` como Artifact e Release.

## Execução Local
Requer Python 3.10+:
```bash
pip install -r requirements.txt
python painel_automata.py
```

## Testes
```bash
pip install pytest
QT_QPA_PLATFORM=offscreen pytest -v
```
