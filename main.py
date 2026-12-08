# -*- coding: utf-8 -*-
import io, zipfile, traceback
from pathlib import Path
from tkinter import *
from tkinter import filedialog, messagebox
import threading, requests
from datetime import datetime

APP_TITLE = "Conversor Etiquetas (Shopee / Mercado Livre)"
DEFAULT_SIZE = "4x6"
DEFAULT_DPMM = "8"
LABELARY_URL = "http://api.labelary.com/v1/printers/{dpmm}dpmm/labels/{width}x{height}/"

files = []

def is_pdf(path: Path) -> bool:
    try:
        return path.read_bytes()[:4] == b"%PDF"
    except:
        return False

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

def main():
    root = Tk()
    root.title(APP_TITLE)

    size_var = StringVar(value=DEFAULT_SIZE)
    dpmm_var = StringVar(value=DEFAULT_DPMM)
    status_var = StringVar()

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

            # Detectar plataforma pelo primeiro TXT real (mesmo dentro do ZIP)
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
                if is_pdf(path) or path.suffix.lower() == ".pdf":
                    # PDFs existentes podem ser apenas copiados
                    out.write_bytes(path.read_bytes())
                    continue
                elif path.suffix.lower() == ".txt":
                    all_zpl += path.read_text(errors="ignore") + "\n"
                elif path.suffix.lower() == ".zip":
                    with zipfile.ZipFile(path, "r") as z:
                        for name in z.namelist():
                            if name.lower().endswith(".txt"):
                                all_zpl += z.read(name).decode(errors="ignore") + "\n"
            except Exception as e:
                traceback.print_exc()
                messagebox.showerror("Erro", f"Falha ao ler {path.name}: {e}")
                status_var.set("Erro")
                return

        if not all_zpl.strip():
            messagebox.showwarning("Aviso", "Nenhum ZPL válido encontrado.")
            status_var.set("Erro")
            return

        try:
            pdf_bytes = zpl_to_pdf_bytes(all_zpl, w, h, dpmm)
            Path(out).write_bytes(pdf_bytes)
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
    Button(top, text="Adicionar...", command=add_files).pack(side=LEFT, padx=5)
    Button(top, text="Remover Selecionado", command=remove_selected).pack(side=LEFT, padx=5)
    Button(top, text="Limpar Lista", command=clear_list).pack(side=LEFT, padx=5)

    listbox = Listbox(root, width=70, height=12); listbox.pack(padx=10, pady=10, fill=BOTH, expand=True)

    bottom = Frame(root); bottom.pack(pady=5)
    Button(bottom, text="Gerar PDF", command=generate, width=20).pack()

    Label(root, textvariable=status_var).pack(fill=X, padx=10, pady=5)

    root.geometry("700x400")
    root.mainloop()

if __name__=="__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        input("Erro. Pressione Enter para sair...")
