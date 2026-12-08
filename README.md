# ZPL2PDF

Se você deu a sorte de encontrar este repositório, seja bem-vindo! 👋

O **ZPL2PDF** nasceu de uma ideia simples: **imprimir e converter etiquetas ZPL** (Shopee, Mercado Livre, Correios e impressoras térmicas em geral) **não deveria exigir assinatura cara nem depender de serviços pagos predatórios** para algo que deveria ser básico, aberto e gratuito.

Aqui você tem uma ferramenta **open source**, leve e direta ao ponto para visualizar, ajustar, converter em PDF e imprimir suas etiquetas direto na impressora — sem complicação e sem paywall.

---

## O que ele faz

- **Impressão Direta em Segundo Plano**: escolha a impressora e clique em **Imprimir Direto** (`Ctrl+P`). Ele envia direto para a impressora sem precisar ficar abrindo visualizador de PDF.
- **Arrastar e Soltar (Drag & Drop)**: jogue arquivos `.txt`, `.zpl`, `.zip`, `.pdf` ou pastas inteiras direto na janela.
- **Exclusão e Seleção de Páginas**: deu erro em uma etiqueta ou quer imprimir só uma específica? Na pré-visualização você exclui páginas indesejadas com um clique ou escolhe exatamente quais páginas imprimir (`1, 3-5`).
- **Texto e Código de Barras mais Nítidos**: reforço automático de contraste para impressão térmica sair legível, sem borrar e com opção de remover páginas em branco.
- **Pré-visualização ao Vivo + Cache**: confira cada página antes de gastar etiqueta; se já pré-visualizou, imprimir ou salvar é instantâneo.
- **Monitorar Pasta (Auto-Imprimir)**: opcionalmente vigia uma pasta e imprime novos arquivos de etiqueta assim que eles chegam.
- **Cole ZPL Direto (`Ctrl+V`)**: copiou um código `^XA...^XZ`? Só colar direto no programa.

---

## Como baixar e usar (Windows)

Vá até a página de [**Releases**](https://github.com/Nadizin/ZPL2PDF/releases/latest) e escolha a opção que preferir:

- **`ZPL2PDF_Setup_v2.0.exe`** — Instalador tradicional para Windows (cria atalho no Menu Iniciar / Área de Trabalho e tem desinstalador).
- **`ZPL2PDF_Portatil_v2.0.exe`** — Versão portátil: é só baixar e abrir, sem instalar nada.

---

## Rodar direto pelo código-fonte (Python)

Se quiser rodar pelo Python ou contribuir com o projeto:

1. Instale o **Python 3.10+**.
2. Instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```
3. Execute:
   ```bash
   python main.py
   ```

Para gerar o executável portátil por conta própria, rode `build_windows.bat` ou:
```bash
pyinstaller --clean -y ZPL2PDF.spec
```

---

## Transparência

- A conversão de ZPL para imagem/PDF usa a API pública do **Labelary** (requer conexão com a internet nessa etapa).
- Todo o código é aberto sob licença **MIT** — use, modifique, compartilhe e melhore à vontade.
