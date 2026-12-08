# ZPL2PDF (GUI)

Conversor e impressor direto de etiquetas térmicas (**Shopee, Mercado Livre, Correios e ZPL genérico**) com interface moderna e impressão silenciosa em segundo plano no Windows.

## Recursos principais
- **Impressão Direta em Segundo Plano**: escolha a impressora e clique em **Imprimir Direto** (`Ctrl+P`) para enviar as etiquetas diretamente ao spooler do Windows, sem precisar abrir visualizador de PDF.
- **Ícone Próprio e Visual Moderno**: tema escuro organizado com fila de arquivos, configurações rápidas, log da sessão e **pré-visualização ao vivo** página a página.
- **Mais Rápido e Mais Leve**: usa **PyMuPDF** em memória (sem Poppler externo), processamento por LUT de alto contraste (mantendo fundo branco limpo e código de barras nítido) e **cache em memória** para não reprocessar ao pré-visualizar e imprimir.
- **Suporte a Grandes Lotes**: divide automaticamente arquivos com muitas etiquetas em lotes compatíveis com a API do Labelary e preserva a ordem de mistura com PDFs e ZIPs.
- **Monitorar Pasta (Auto-Imprimir)**: opcionalmente monitora uma pasta e imprime automaticamente novos arquivos `.txt`, `.zpl`, `.zip` ou `.pdf` assim que chegam.
- **Entrada Flexível**: selecione arquivos, pastas inteiras ou cole código ZPL diretamente (`Ctrl+V`).

## Como executar em Python
1. Instale Python 3.10+.
2. Instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```
3. Execute:
   ```bash
   python main.py
   ```

## Gerar executável `.exe` (Windows)
Rode `build_windows.bat` ou execute na pasta do projeto:
```bash
pyinstaller --clean -y ZPL2PDF.spec
```
O executável com ícone próprio será gerado em `dist/ZPL2PDF.exe`.
