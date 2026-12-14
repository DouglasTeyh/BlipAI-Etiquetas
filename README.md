# BlipAI-Etiquetas

Aplicativo desktop Windows leve em **Python 3.8.0 + PyQt5 (Qt 5)** para impressão térmica de etiquetas (**PPLB / RAW**, 3 colunas de 33×17 mm) integrado ao Webhook BlipAI / Casa do Bebê.

## Recursos Principais
- **Leve para PCs fracos:** desenvolvido exclusivamente para **Python 3.8.0** e **PyQt5** (sem dependências pesadas).
- **Fila em tempo real:** busca e long-polling contínuo com o Webhook (`/api/etiquetas/produtos`), sem travar a interface.
- **Remoção de itens (etiquetas):** remova etiquetas individuais (botão `✕` na linha ou no painel lateral), em lote (`Remover` ou tecla `Delete`) ou zere a fila (`Limpar fila`), com opção padrão de confirmar no servidor para que itens indesejados não retornem ao recarregar.
- **Pré-visualização térmica fiel:** mostra exatamente as linhas de nome, cor/tamanho, preço, SKU e barras antes de imprimir.
- **Edição e impressão:** ajuste de cópias, duplicação, busca, ordenação, exportação CSV, seleção de impressora RAW (`win32print`) e calibração de offsets X/Y em `Configurações`.

## Execução no Windows (Python 3.8.0 — clique duplo no `.py`)
1. Certifique-se de que o **Python 3.8.0** está instalado no Windows.
2. Clone ou baixe o repositório:
   ```powershell
   git clone https://github.com/DouglasTeyh/BlipAI-Etiquetas.git
   ```
3. Dê dois cliques diretamente em **`painel_automata.py`**.
   - Na primeira execução ele instala `PyQt5` e `pywin32` automaticamente caso faltem e abre o programa diretamente (ocultando o terminal após a janela abrir).
   - Para criar atalho na Área de Trabalho: clique com o botão direito em `painel_automata.py` → **Enviar para → Área de trabalho (criar atalho)**.
4. Para atualizar no futuro: execute `git pull` na pasta.

## Build Automático (.exe)
Toda alteração enviada para o branch `main` executa o GitHub Actions (`windows-latest` com Python 3.8), roda os testes automatizados (`pytest`) e gera `BlipAI-Etiquetas.exe` como Artifact e Release.

## Testes
```bash
pip install -r requirements.txt pytest
QT_QPA_PLATFORM=offscreen pytest -v
```
