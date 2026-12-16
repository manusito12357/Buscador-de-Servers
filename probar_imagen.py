import io
import tkinter as tk
from tkinter import ttk
import urllib.request
import urllib.error

from PIL import Image, ImageTk

MAX_ANCHO = 600
MAX_ALTO = 400
TIMEOUT = 10  # segundos


class Probador(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Probador de URL de imagen")
        self.geometry("680x640")
        self.minsize(520, 480)
        self._foto = None  # evita que Tkinter descarte la imagen

        marco = ttk.Frame(self, padding=12)
        marco.pack(fill="both", expand=True)

        ttk.Label(marco, text="URL de la imagen:").pack(anchor="w")
        self.url = tk.StringVar()
        entrada = ttk.Entry(marco, textvariable=self.url)
        entrada.pack(fill="x", pady=(2, 8))
        entrada.focus()
        entrada.bind("<Return>", lambda _e: self.probar())

        ttk.Label(
            marco,
            text="Referer (la página desde donde se usará; déjalo así para pruebas locales):",
        ).pack(anchor="w")
        self.referer = tk.StringVar(value="http://localhost:5000/")
        ttk.Entry(marco, textvariable=self.referer).pack(fill="x", pady=(2, 8))

        ttk.Button(marco, text="Probar", command=self.probar).pack(anchor="w")

        self.estado = tk.Label(marco, text="", anchor="w", justify="left", wraplength=620)
        self.estado.pack(fill="x", pady=8)

        self.visor = ttk.Label(marco, anchor="center")
        self.visor.pack(fill="both", expand=True)

    def mostrar_error(self, mensaje):
        self.visor.configure(image="")
        self._foto = None
        self.estado.configure(text="ERROR: " + mensaje, fg="#b00020")

    def mostrar_ok(self, mensaje):
        self.estado.configure(text="OK: " + mensaje, fg="#1b7f3b")

    def probar(self):
        url = self.url.get().strip()
        if not url:
            self.mostrar_error("escribe o pega una URL.")
            return
        if not url.lower().startswith(("http://", "https://")):
            self.mostrar_error("la URL debe empezar con http:// o https://")
            return

        self.estado.configure(text="Descargando...", fg="#555555")
        self.update_idletasks()

        cabeceras = {
            # Parecido a un navegador, porque algunas webs bloquean a los scripts.
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
            ),
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        }
        ref = self.referer.get().strip()
        if ref:
            cabeceras["Referer"] = ref

        try:
            peticion = urllib.request.Request(url, headers=cabeceras)
            with urllib.request.urlopen(peticion, timeout=TIMEOUT) as respuesta:
                tipo = respuesta.headers.get("Content-Type", "").split(";")[0].strip()
                datos = respuesta.read()
        except urllib.error.HTTPError as e:
            self.mostrar_error(f"el servidor respondió {e.code} ({e.reason}). "
                               "Puede que la web bloquee usar su imagen en otras páginas.")
            return
        except urllib.error.URLError as e:
            self.mostrar_error(f"no se pudo conectar ({e.reason}).")
            return
        except TimeoutError:
            self.mostrar_error("tardó demasiado en responder.")
            return
        except Exception as e:  # noqa: BLE001
            self.mostrar_error(f"{type(e).__name__}: {e}")
            return

        if not tipo.startswith("image/"):
            self.mostrar_error(
                f"la URL no devuelve una imagen (devuelve '{tipo or 'desconocido'}'). "
                "Seguramente es el enlace de una página; usa 'Copiar dirección de imagen'."
            )
            return

        try:
            imagen = Image.open(io.BytesIO(datos))
            imagen.load()
        except Exception:  # noqa: BLE001
            self.mostrar_error("se descargó, pero el archivo no se pudo leer como imagen.")
            return

        ancho, alto = imagen.size
        imagen.thumbnail((MAX_ANCHO, MAX_ALTO))
        self._foto = ImageTk.PhotoImage(imagen)
        self.visor.configure(image=self._foto)
        self.mostrar_ok(f"{tipo}, {ancho}x{alto} px, {len(datos) / 1024:.0f} KB. "
                        "Esta URL sirve para el campo Imagen.")


if __name__ == "__main__":
    Probador().mainloop()