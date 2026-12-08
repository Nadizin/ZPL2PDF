# -*- coding: utf-8 -*-
"""Gera o ícone oficial do ZPL2PDF Pro (etiqueta saindo de impressora térmica)."""

from pathlib import Path
from PIL import Image, ImageDraw


ASSETS_DIR = Path(__file__).resolve().parent


def generate_icon() -> tuple[Path, Path]:
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Sombra suave abaixo da impressora
    draw.rounded_rectangle(
        [110, 825, 914, 930],
        radius=48,
        fill=(15, 23, 42, 95),
    )

    # Parte traseira / tampa superior escura da impressora (atrás da folha)
    draw.rounded_rectangle(
        [120, 410, 904, 650],
        radius=58,
        fill=(30, 41, 59, 255),
        outline=(71, 85, 105, 255),
        width=10,
    )

    # Degrau superior traseiro da impressora térmica
    draw.rounded_rectangle(
        [185, 365, 839, 495],
        radius=40,
        fill=(51, 65, 85, 255),
        outline=(71, 85, 105, 255),
        width=8,
    )

    # Fenda escura por onde a etiqueta sai
    draw.rounded_rectangle(
        [240, 410, 784, 466],
        radius=18,
        fill=(15, 23, 42, 255),
    )

    # Sombra da folha projetada sobre a frente da fenda
    draw.rounded_rectangle(
        [268, 438, 756, 488],
        radius=10,
        fill=(15, 23, 42, 130),
    )

    # Folha / Etiqueta térmica saindo para cima e curvando levemente sobre a fenda
    # Desenhada como etiqueta nítida e limpa
    paper_box = [278, 86, 746, 474]
    draw.rounded_rectangle(
        paper_box,
        radius=26,
        fill=(248, 250, 252, 255),
        outline=(203, 213, 225, 255),
        width=10,
    )

    # Faixa superior azul/esmeralda no topo da etiqueta (estilo etiqueta de envio)
    draw.rounded_rectangle(
        [308, 118, 716, 174],
        radius=14,
        fill=(16, 185, 129, 255),
    )
    # Pequeno bloco de destaque branco dentro da faixa
    draw.rounded_rectangle(
        [326, 134, 438, 158],
        radius=7,
        fill=(236, 253, 245, 255),
    )
    draw.rounded_rectangle(
        [618, 134, 696, 158],
        radius=7,
        fill=(6, 95, 70, 255),
    )

    # Linhas simulando texto do destinatário/remetente na folha
    draw.rounded_rectangle([316, 204, 650, 228], radius=9, fill=(30, 41, 59, 255))
    draw.rounded_rectangle([316, 246, 560, 266], radius=8, fill=(100, 116, 139, 255))
    draw.rounded_rectangle([316, 282, 608, 302], radius=8, fill=(100, 116, 139, 255))

    # Linha divisória sutil antes do código de barras
    draw.rectangle([316, 326, 708, 332], fill=(203, 213, 225, 255))

    # Código de barras nítido na base visível da etiqueta
    barcode_pattern = [14, 10, 22, 8, 14, 18, 8, 24, 10, 14, 8, 20, 12, 10, 22, 8, 16, 12, 18]
    x = 324
    y0, y1 = 350, 436
    for i, w in enumerate(barcode_pattern):
        if x + w > 700:
            break
        if i % 2 == 0:
            draw.rectangle([x, y0, x + w, y1], fill=(15, 23, 42, 255))
        x += w + 7

    # Corpo frontal da impressora térmica (sobrepõe a base da folha saindo da fenda)
    draw.rounded_rectangle(
        [104, 462, 920, 886],
        radius=66,
        fill=(30, 41, 59, 255),
        outline=(71, 85, 105, 255),
        width=12,
    )

    # Painel superior frontal chanfrado da impressora
    draw.rounded_rectangle(
        [142, 492, 882, 636],
        radius=38,
        fill=(51, 65, 85, 255),
    )

    # Lábio frontal da saída de papel (efeito de profundidade 3D)
    draw.rounded_rectangle(
        [236, 462, 788, 514],
        radius=16,
        fill=(15, 23, 42, 255),
    )
    draw.rounded_rectangle(
        [266, 462, 758, 478],
        radius=6,
        fill=(226, 232, 240, 255),
    )

    # Detalhe de grade/respiro frontal discreto no painel inferior
    draw.rounded_rectangle(
        [176, 686, 848, 830],
        radius=32,
        fill=(15, 23, 42, 255),
        outline=(51, 65, 85, 255),
        width=6,
    )

    # Barra de acento azul no painel inferior
    draw.rounded_rectangle(
        [224, 738, 634, 778],
        radius=18,
        fill=(59, 130, 246, 255),
    )

    # LED de status verde esmeralda com brilho suave
    draw.ellipse([758, 534, 834, 610], fill=(16, 185, 129, 75))
    draw.ellipse([774, 550, 818, 594], fill=(16, 185, 129, 255))
    draw.ellipse([785, 558, 799, 572], fill=(167, 243, 208, 255))

    # Botão físico de alimentação de papel (Feed)
    draw.rounded_rectangle(
        [670, 728, 798, 788],
        radius=22,
        fill=(51, 65, 85, 255),
        outline=(100, 116, 139, 255),
        width=6,
    )
    # Seta para cima no botão Feed
    draw.polygon([(734, 742), (716, 772), (752, 772)], fill=(226, 232, 240, 255))

    png_path = ASSETS_DIR / "app_icon.png"
    ico_path = ASSETS_DIR / "app_icon.ico"

    preview_256 = img.resize((256, 256), Image.Resampling.LANCZOS)
    preview_256.save(png_path, format="PNG")

    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(ico_path, format="ICO", sizes=ico_sizes)
    return png_path, ico_path


if __name__ == "__main__":
    png_out, ico_out = generate_icon()
    print(f"Icones gerados: {png_out} e {ico_out}")
