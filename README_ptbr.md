# ZPL → PDF (GUI)

Este projetinho cria um conversor de **múltiplos arquivos `.txt` contendo ZPL** para **um único PDF multi‑página**. 
Interface simples em **Tkinter** e conversão via **Labelary**.

> ⚠️ **Requer internet** (a renderização é feita pela API pública do Labelary).

## Como usar
1. Instale o Python 3.9+.
2. (Opcional, mas recomendado) Crie e ative um ambiente virtual.
3. Instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```
4. Rode o app:
   ```bash
   python main.py
   ```
5. Na interface, clique em **"Adicionar .txt (ZPL)"**, selecione vários arquivos, defina **Tamanho (polegadas)** (ex.: `4x6`) e **DPMM** (ex.: `8`), e clique em **"Gerar PDF único…"**.

### Dicas
- **Tamanho (polegadas)**: `4x6` é comum (equivale a ~100x150 mm). Se a escala não bater, ajuste.
- **DPMM**: `8` ≈ 203 dpi (impressoras térmicas populares). `12` ≈ 300 dpi.
- Se a API recusar algum ZPL, o erro do Labelary aparece na mensagem.

## Gerar .exe (Windows)
Com o ambiente instalado, rode:
```bash
pip install pyinstaller
pyinstaller --onefile --noconsole --name ZPL2PDF main.py
```
O executável ficará em `dist/ZPL2PDF.exe`.

> Se o seu ZPL usa acentos/caracteres especiais, garanta que seus `.txt` estejam em UTF‑8. O app tenta ler em `utf-8`, `cp1252` e `latin-1`.

## Limitações
- Conversão usa Labelary (online). Para uso **100% offline**, seria necessário um **emulador de ZPL local** ou bibliotecas de interpretação de comandos ZPL (não incluídas aqui).
- Imagens são geradas página a página e unidas em PDF via Pillow.

## Licença
MIT
