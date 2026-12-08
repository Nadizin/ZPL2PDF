# -*- coding: utf-8 -*-
import io, zipfile, traceback, os
from pathlib import Path
from tkinter import *
from tkinter import filedialog, messagebox
import threading, requests
from datetime import datetime
from pdf2image import convert_from_path
from PIL import Image, ImageFilter
import numpy as np

APP_TITLE = "Conversor Etiquetas (Shopee / Mercado Livre)"
DEFAULT_SIZE = "4x6"
DEFAULT_DPMM = "8"
LABELARY_URL = "http://api.labelary.com/v1/printers/{dpmm}dpmm/labels/{width}x{height}/"

files = []

# Caminho relativo para os binários do Poppler dentro do projeto
POPPLER_DIR = os.path.join(os.path.dirname(__file__), "poppler", "bin")

def zpl_to_pdf_bytes(zpl: str, w: float, h: float, dpmm: int) -> bytes:
    url = LABELARY_URL.format(dpmm=dpmm, width=w, height=h)
    headers = {"Accept": "application/pdf", "Content-Type": "application/x-www-form-urlencoded"}
    resp = requests.post(url, data=zpl.encode("utf-8"), headers=headers, timeout=60)
    resp.raise_for_status()
    content = resp.content
    if not content.startswith(b"%PDF"):
        raise ValueError("Labelary não retornou PDF válido.\nTrecho:\n" +
                         content[:200].decode(errors="ignore"))
    return content

def detect_platform_from_name(name: str) -> str:
    lower = name.lower()
    if "thermal_zpl_shipping_label" in lower:
        return "Shopee"
    elif "etiqueta de envio" in lower:
        return "MercadoLivre"
    return None

def fortalecer_pdf(path: Path):
    try:
        pages = convert_from_path(path, dpi=300, poppler_path=POPPLER_DIR)
        processed_images = []

        import cv2

        for page in pages:
            # Converter para escala de cinza
            gray = np.array(page.convert("L"))

            # Equalizar histograma para reforçar contraste
            equalized = cv2.equalizeHist(gray)

            pil_img = Image.fromarray(equalized).convert("RGB")

            # Aplicar nitidez
            pil_img = pil_img.filter(ImageFilter.UnsharpMask(radius=1, percent=150, threshold=2))

            processed_images.append(pil_img)

        # Salvar sobre o mesmo arquivo
        processed_images[0].save(path, save_all=True, append_images=processed_images[1:])
    except Exception as e:
        messagebox.showerror("Erro", f"Falha ao fortalecer PDF:\n{e}")

def main():
    root = Tk()
    root.title(APP_TITLE)

    size_var = StringVar(value=DEFAULT_SIZE)
    dpmm_var = StringVar(value=DEFAULT_DPMM)
    status_var = StringVar()
    strengthen_var = IntVar(value=1)  # por padrão aplica fortalecimento

    def add_files():
        paths = filedialog.askopenfilenames(filetypes=[("TXT/PDF/ZIP", "*.txt;*.pdf;*.zip")])
        for p in paths:
            files.append(Path(p))
            listbox.insert(END, p)

    def clear_list():
        files.clear()
        listbox.delete(0, END)

    def remove_selected():
        sel = listbox.curselection()
        for i in reversed(sel):
            files.pop(i)
            listbox.delete(i)

    def generate():
        try:
            if not files:
                messagebox.showwarning("Aviso", "Nenhum arquivo adicionado.")
                return

            w, h = map(float, size_var.get().lower().split("x"))
            dpmm = int(dpmm_var.get())
            today = datetime.now().strftime("%Y-%m-%d")

            platform = "Etiquetas"
            for f in files:
                if f.suffix.lower() == ".txt":
                    plat = detect_platform_from_name(f.name)
                    if plat:
                        platform = plat
                        break
                elif f.suffix.lower() == ".zip":
                    with zipfile.ZipFile(f, "r") as z:
                        for name in z.namelist():
                            if name.lower().endswith(".txt"):
                                plat = detect_platform_from_name(name)
                                if plat:
                                    platform = plat
                                    break
                if platform != "Etiquetas":
                    break

            default_name = f"{platform}_{today}.pdf"
            out = filedialog.asksaveasfilename(defaultextension=".pdf", initialfile=default_name)
            if not out:
                return

            threading.Thread(target=lambda: process(Path(out), w, h, dpmm), daemon=True).start()
        except Exception as e:
            messagebox.showerror("Erro", f"Parâmetros inválidos\n{e}")

    def process(out: Path, w: float, h: float, dpmm: int):
        status_var.set("Processando arquivos...")
        all_zpl = ""

        for path in files:
            try:
                if path.suffix.lower() == ".txt":
                    all_zpl += path.read_text(errors="ignore") + "\n"
                elif path.suffix.lower() == ".zip":
                    with zipfile.ZipFile(path, "r") as z:
                        for name in z.namelist():
                            if name.lower().endswith(".txt"):
                                all_zpl += z.read(name).decode(errors="ignore") + "\n"
                elif path.suffix.lower() == ".pdf":
                    # Copiar PDF existente para o output
                    out.write_bytes(path.read_bytes())
                    continue
            except Exception as e:
                traceback.print_exc()
                messagebox.showerror("Erro", f"Falha ao ler {path.name}: {e}")
                status_var.set("Erro")
                return

        if not all_zpl.strip() and not any(f.suffix.lower() == ".pdf" for f in files):
            messagebox.showwarning("Aviso", "Nenhum ZPL válido encontrado.")
            status_var.set("Erro")
            return

        try:
            if all_zpl.strip():
                pdf_bytes = zpl_to_pdf_bytes(all_zpl, w, h, dpmm)
                Path(out).write_bytes(pdf_bytes)

            # Aplicar fortalecimento de letras se marcado
            if strengthen_var.get():
                fortalecer_pdf(out)

            messagebox.showinfo("Concluído", f"PDF salvo: {out}")
            status_var.set("Pronto")
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Erro", f"Falha ao gerar PDF: {e}")
            status_var.set("Erro")

    # Layout
    top = Frame(root); top.pack(padx=10, pady=5, fill=X)
    Label(top, text="Tamanho").pack(side=LEFT)
    Entry(top, textvariable=size_var, width=6).pack(side=LEFT, padx=5)
    Label(top, text="DPMM").pack(side=LEFT)
    Entry(top, textvariable=dpmm_var, width=4).pack(side=LEFT, padx=5)
    Checkbutton(top, text="Fortalecer letras", variable=strengthen_var).pack(side=LEFT, padx=5)
    Button(top, text="Adicionar...", command=add_files).pack(side=LEFT, padx=5)
    Button(top, text="Remover Selecionado", command=remove_selected).pack(side=LEFT, padx=5)
    Button(top, text="Limpar Lista", command=clear_list).pack(side=LEFT, padx=5)

    listbox = Listbox(root, width=70, height=12); listbox.pack(padx=10, pady=10, fill=BOTH, expand=True)

    bottom = Frame(root); bottom.pack(pady=5)
    Button(bottom, text="Gerar PDF", command=generate, width=20).pack()

    Label(root, textvariable=status_var).pack(fill=X, padx=10, pady=5)

    root.geometry("800x450")
    root.mainloop()

if __name__=="__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        input("Erro. Pressione Enter para sair...")
