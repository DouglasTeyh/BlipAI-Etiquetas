# BlipAI-Etiquetas

Aplicativo desktop Windows em **Python + PySide6 (Qt 6)** para impressão térmica de etiquetas (**PPLB / RAW**, 3 colunas de 33×17 mm) integrado ao Webhook BlipAI / Casa do Bebê.

## Recursos Principais
- **Fila em tempo real:** busca e long-polling contínuo com o Webhook (`/api/etiquetas/produtos`), sem travar a interface.
- **Remoção de itens (etiquetas):** remova etiquetas individuais (botão `✕` na linha ou no painel lateral), em lote (`Remover` ou tecla `Delete`) ou zere a fila (`Limpar fila`), com opção padrão de confirmar no servidor para que itens indesejados não retornem ao recarregar.
- **Pré-visualização térmica fiel:** mostra exatamente as linhas de nome, cor/tamanho, preço, SKU e barras antes de imprimir.
- **Edição e impressão:** ajuste de cópias, duplicação, busca, ordenação, exportação CSV, seleção de impressora RAW (`win32print`) e calibração de offsets X/Y em `Configurações`.

## Execução Recomendada no Windows (sem bloqueio do SmartScreen / Defender)
Como o `.exe` gerado pelo PyInstaller não possui certificado pago de Code Signing, o Windows Defender / SmartScreen pode bloqueá-lo. Para rodar **sem nenhum bloqueio**, execute direto pelo Python oficial (assinado pela Python Software Foundation):

1. Instale o Python 3.12 oficial (uma única vez):
   ```powershell
   winget install -e --id Python.Python.3.12
   ```
   *(ou baixe em python.org marcando **"Add Python to PATH"**).*
2. Clone o repositório (sem marca de arquivo baixado da internet):
   ```powershell
   git clone https://github.com/DouglasTeyh/BlipAI-Etiquetas.git
   cd BlipAI-Etiquetas
   ```
3. Dê dois cliques em **`Abrir_BlipAI_Etiquetas.bat`**.
   - Na primeira vez ele cria `.venv` e instala `PySide6-Essentials` e `pywin32` automaticamente.
   - Nas próximas vezes abre instantaneamente sem janela preta (`pythonw.exe`).
4. *(Opcional)* Dê dois cliques em **`Criar_Atalho_Area_de_Trabalho.bat`** para criar o ícone **BlipAI Etiquetas** na Área de Trabalho.
5. Para atualizar no futuro: execute `git pull` na pasta.

## Build Automático (.exe)
Toda alteração enviada para o branch `main` executa o GitHub Actions (`windows-latest`), roda os testes automatizados (`pytest`) e gera `BlipAI-Etiquetas.exe` como Artifact e Release. Se optar por usar o `.exe`, adicione a pasta dele nas exclusões do Windows Defender ou use "Mais informações → Executar assim mesmo" no SmartScreen.

## Testes
```bash
pip install -r requirements.txt pytest
QT_QPA_PLATFORM=offscreen pytest -v
```
