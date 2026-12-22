<a id="readme-top"></a>

[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![Python][python-shield]][python-url]

<br />
<div align="center">
  <a href="https://github.com/Nadizin/ZPL2PDF">
    <img src="assets/app_icon.png" alt="Logo ZPL2PDF" width="80" height="80">
  </a>

  <h3 align="center">ZPL2PDF</h3>

  <p align="center">
    Conversor e impressor direto de etiquetas ZPL/PDF (Shopee, Mercado Livre, Correios) para impressoras térmicas no Windows.
    <br />
    <a href="https://github.com/Nadizin/ZPL2PDF/releases/latest"><strong>Baixar v2.0 »</strong></a>
    <br />
    <br />
    <a href="https://github.com/Nadizin/ZPL2PDF/issues/new?labels=bug">Reportar Bug</a>
    &middot;
    <a href="https://github.com/Nadizin/ZPL2PDF/issues/new?labels=enhancement">Sugerir Melhoria</a>
  </p>
</div>

<details>
  <summary>Índice</summary>
  <ol>
    <li>
      <a href="#sobre-o-projeto">Sobre o Projeto</a>
      <ul>
        <li><a href="#feito-com">Feito Com</a></li>
      </ul>
    </li>
    <li>
      <a href="#comecando">Começando</a>
      <ul>
        <li><a href="#pre-requisitos">Pré-requisitos</a></li>
        <li><a href="#instalacao">Instalação</a></li>
      </ul>
    </li>
    <li><a href="#uso">Uso</a></li>
    <li><a href="#estrutura-do-projeto">Estrutura do Projeto</a></li>
    <li><a href="#licenca">Licença</a></li>
    <li><a href="#contato">Contato</a></li>
  </ol>
</details>

## Sobre o Projeto

[![ZPL2PDF Screenshot][product-screenshot]](https://github.com/Nadizin/ZPL2PDF)

O **ZPL2PDF** transforma arquivos ZPL (e PDFs/ZIPs de etiquetas de envio) em PDFs limpos ou envia direto para a impressora térmica no Windows, sem precisar abrir leitor de PDF ou configurar páginas manualmente a cada envio.

Recursos principais:
- **Drag & Drop e `Ctrl+V`**: solte arquivos `.txt`, `.zpl`, `.zip`, `.pdf` ou pastas inteiras na janela, ou cole o código `^XA...^XZ` direto com `Ctrl+V`.
- **Seleção e exclusão de páginas**: exclua etiquetas erradas com um clique na pré-visualização ou informe intervalos específicos (`1, 3-5`).
- **Nitidez para impressão térmica**: reforço automático de contraste para texto e código de barras, além de remoção opcional de páginas em branco.
- **Pré-visualização ao vivo com cache**: depois que a etiqueta aparece na prévia, imprimir ou salvar o PDF é imediato.
- **Monitorar pasta (Auto-Imprimir)**: vigia uma pasta e imprime novas etiquetas automaticamente conforme chegam.

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

### Feito Com

* [![Python][python-shield]][python-url]
* [![Windows][windows-shield]][windows-url]

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

## Começando

### Pré-requisitos

- Windows (para os executáveis prontos).
- Para rodar pelo código-fonte: **Python 3.10+**.

### Instalação

**Opção 1 — Baixar pronto (Windows):**
Acesse [Releases](https://github.com/Nadizin/ZPL2PDF/releases/latest) e baixe:
- **`ZPL2PDF_Setup_v2.0.exe`** — Instalador tradicional (atalhos e desinstalador).
- **`ZPL2PDF_Portatil_v2.0.exe`** — Versão portátil (basta baixar e abrir).

**Opção 2 — Rodar pelo código-fonte:**
```bash
git clone https://github.com/Nadizin/ZPL2PDF.git
cd ZPL2PDF
pip install -r requirements.txt
python main.py
```

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

## Uso

1. Arraste os arquivos `.zpl`, `.txt`, `.zip` ou `.pdf` para a janela (ou cole o ZPL com `Ctrl+V`).
2. Confira as etiquetas na pré-visualização ao vivo e remova páginas indesejadas se precisar.
3. Clique para salvar em PDF ou enviar direto para a impressora térmica configurada.

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

## Estrutura do Projeto

```text
├── core/               # Conversão ZPL/PDF, tratamento de imagem e impressão
├── assets/             # Ícones (app_icon.png, app_icon.ico) e captura de tela
├── installer/          # Scripts de geração do instalador Windows
├── main.py             # Ponto de entrada da interface gráfica
├── requirements.txt    # Dependências Python
└── build_windows.bat   # Script de build para executável Windows
```

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

## Licença

Projeto pessoal sem arquivo de licença definido no repositório. Consulte o autor antes de redistribuir.

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

## Contato

Nadizin - [GitHub](https://github.com/Nadizin)

Link do Projeto: [https://github.com/Nadizin/ZPL2PDF](https://github.com/Nadizin/ZPL2PDF)

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
[stars-shield]: https://img.shields.io/github/stars/Nadizin/ZPL2PDF.svg?style=for-the-badge
[stars-url]: https://github.com/Nadizin/ZPL2PDF/stargazers
[issues-shield]: https://img.shields.io/github/issues/Nadizin/ZPL2PDF.svg?style=for-the-badge
[issues-url]: https://github.com/Nadizin/ZPL2PDF/issues
[python-shield]: https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white
[python-url]: https://www.python.org/
[windows-shield]: https://img.shields.io/badge/Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white
[windows-url]: https://www.microsoft.com/windows
[product-screenshot]: assets/screenshot.png
