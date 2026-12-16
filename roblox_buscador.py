"""
Roblox Server Scout
-------------------
Dos modos (pestañas):
1) Servidor por ID: busca un servidor público por su ID (completo o corto,
    ej: bef9-4eb0) dentro de un juego (Place ID).
2) Persona: busca a un jugador por su nombre de usuario comparando su foto
    de avatar con la de los jugadores de cada servidor público.

En ambos casos te deja unirte al servidor si lo encuentra.

Requisitos:  pip install requests
Uso:         python roblox_buscador.py
"""

import base64
import os
import re
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

import requests

API_SERVIDORES = "https://games.roblox.com/v1/games/{place_id}/servers/Public"
API_USUARIOS = "https://users.roblox.com/v1/usernames/users"
API_BATCH = "https://thumbnails.roblox.com/v1/batch"
API_UNIVERSO = "https://apis.roblox.com/universes/v1/places/{place_id}/universe"
API_JUEGOS = "https://games.roblox.com/v1/games"

MAX_PAGINAS = 600          # por sentido: hasta 60.000 servidores desde cada lado
MAX_REINTENTOS_429 = 40    # reintentos cuando Roblox limita las peticiones
PAUSA_ENTRE_PAGINAS = 1.2  # segundos entre página y página (evita el error 429)
PAUSA_ENTRE_LOTES = 0.3    # segundos entre lotes de avatares

# ----------------------------- Estilo ----------------------------- #
BG = "#090e13"
PANEL = "#111a23"
PANEL2 = "#0c131a"
PANEL3 = "#1b2733"
BORDE = "#202e3b"
TEXTO = "#e6edf3"
GRIS = "#7d8a99"
CIAN = "#4dd8f5"
CIAN_HOVER = "#8ae9fb"
CIAN_OSC = "#0f3b47"
VERDE = "#2ecc8f"
VERDE_OSC = "#0f3a2b"
AMBAR = "#f5a524"
AMBAR_OSC = "#3a2a0b"
ROJO = "#ff6b6b"

FUENTE = "Segoe UI"
MONO = "Consolas"


# ----------------------------- Excepciones ----------------------------- #
class Cancelado(Exception):
    """El usuario canceló o la otra búsqueda ya terminó."""


class ErrorBusqueda(Exception):
    """Error con mensaje listo para mostrar al usuario."""


# ----------------------------- Lógica ----------------------------- #
def extraer_place_id(texto: str):
    """Acepta el número o un link tipo roblox.com/games/123456/Nombre."""
    texto = texto.strip()
    if texto.isdigit():
        return texto
    m = re.search(r"/games/(\d+)", texto)
    return m.group(1) if m else None


def normalizar_server_id(texto: str):
    """Limpia 'ID: bef9-4eb0' -> 'bef9-4eb0'. Devuelve None si no es válido."""
    t = texto.strip().lower()
    t = re.sub(r"^(id|server id|job id)\s*:\s*", "", t)
    t = t.replace(" ", "")
    if re.fullmatch(r"[0-9a-f]{3,}(-[0-9a-f]+)*", t):
        return t
    return None


def usuario_valido(texto: str) -> bool:
    """Los nombres de Roblox tienen 3-20 caracteres: letras, números y _."""
    return re.fullmatch(r"[A-Za-z0-9_]{3,20}", texto) is not None


def coincide(job_id: str, consulta: str) -> bool:
    """
    El ID corto (bef9-4eb0) son fragmentos del ID completo (GUID).
    Cada fragmento debe aparecer en el GUID, en el mismo orden.
    """
    job = job_id.lower()
    pos = 0
    for parte in consulta.split("-"):
        idx = job.find(parte, pos)
        if idx == -1:
            return False
        pos = idx + len(parte)
    return True


def unirse(place_id: str, job_id: str):
    url = f"roblox://experiences/start?placeId={place_id}&gameInstanceId={job_id}"
    try:
        if sys.platform.startswith("win"):
            os.startfile(url)
        else:
            webbrowser.open(url)
    except Exception:
        # Plan B: página web del juego (abre el lanzador de Roblox)
        webbrowser.open(f"https://www.roblox.com/games/start?placeId={place_id}&gameInstanceId={job_id}")


def pedir(sesion, metodo, url, detener, avisar, **kwargs):
    """Hace una petición y reintenta automáticamente si Roblox responde 429."""
    for intento in range(MAX_REINTENTOS_429):
        if detener():
            raise Cancelado()
        try:
            resp = sesion.request(metodo, url, timeout=15, **kwargs)
        except requests.exceptions.ConnectionError:
            raise ErrorBusqueda("⚠ Sin conexión a internet.")
        except requests.exceptions.Timeout:
            raise ErrorBusqueda("⚠ Roblox tardó demasiado en responder. Intenta de nuevo.")

        if resp.status_code != 429:
            return resp

        try:
            espera = int(resp.headers.get("Retry-After", 0))
        except ValueError:
            espera = 0
        espera = max(espera, min(60, 8 + intento * 4))
        for restante in range(espera, 0, -1):
            if detener():
                raise Cancelado()
            avisar(f"⚠ Roblox limitó las peticiones. Reintentando en {restante}s... "
                f"(intento {intento + 1}/{MAX_REINTENTOS_429})")
            time.sleep(1)

    raise ErrorBusqueda("⚠ Roblox bloqueó temporalmente las peticiones. Espera un minuto e intenta de nuevo.")


def paginas_servidores(sesion, place_id, orden, detener, avisar):
    """Genera las páginas de servidores públicos (100 por página) en un sentido."""
    cursor = None
    for _ in range(MAX_PAGINAS):
        if detener():
            raise Cancelado()

        params = {"limit": 100, "sortOrder": orden, "excludeFullGames": "false"}
        if cursor:
            params["cursor"] = cursor

        resp = pedir(sesion, "GET", API_SERVIDORES.format(place_id=place_id),
                    detener, avisar, params=params)
        if resp.status_code in (400, 404):
            raise ErrorBusqueda("⚠ No existe un juego con ese Place ID. Revísalo.")
        if resp.status_code != 200:
            raise ErrorBusqueda(f"⚠ Error de Roblox (código {resp.status_code}). Intenta más tarde.")

        data = resp.json()
        yield data.get("data", [])

        cursor = data.get("nextPageCursor")
        if not cursor:
            return
        time.sleep(PAUSA_ENTRE_PAGINAS)


def obtener_nombre_juego(sesion, place_id, detener, avisar):
    """Place ID -> nombre del juego (para comprobar que existe)."""
    resp = pedir(sesion, "GET", API_UNIVERSO.format(place_id=place_id), detener, avisar)
    if resp.status_code in (400, 404):
        raise ErrorBusqueda("⚠ No existe un juego con ese Place ID. Revísalo.")
    if resp.status_code != 200:
        raise ErrorBusqueda(f"⚠ No se pudo comprobar el juego (código {resp.status_code}).")
    universo = resp.json().get("universeId")
    if not universo:
        raise ErrorBusqueda("⚠ No existe un juego con ese Place ID. Revísalo.")

    resp = pedir(sesion, "GET", API_JUEGOS, detener, avisar, params={"universeIds": universo})
    if resp.status_code != 200:
        raise ErrorBusqueda(f"⚠ No se pudo comprobar el juego (código {resp.status_code}).")
    datos = resp.json().get("data", [])
    if not datos:
        raise ErrorBusqueda("⚠ Ese juego no está disponible públicamente.")
    return datos[0].get("name", "Juego")


def obtener_avatar_objetivo(sesion, nombre, detener, avisar):
    """Usuario -> dict con id, nombre, nombre visible y URL de su foto de avatar."""
    resp = pedir(sesion, "POST", API_USUARIOS, detener, avisar,
                json={"usernames": [nombre], "excludeBannedUsers": True})
    if resp.status_code != 200:
        raise ErrorBusqueda(f"⚠ No se pudo consultar al usuario (código {resp.status_code}).")
    datos = resp.json().get("data", [])
    if not datos:
        raise ErrorBusqueda(f"⚠ No existe ningún usuario llamado «{nombre}».")
    usuario = datos[0]

    cuerpo = [{"requestId": "objetivo", "type": "AvatarHeadshot",
            "targetId": usuario["id"], "size": "150x150", "format": "png"}]
    for _ in range(6):  # a veces la imagen aún está "Pending"
        resp = pedir(sesion, "POST", API_BATCH, detener, avisar, json=cuerpo)
        if resp.status_code == 200:
            items = resp.json().get("data", [])
            if items and items[0].get("state") == "Completed" and items[0].get("imageUrl"):
                return {
                    "id": usuario["id"],
                    "name": usuario["name"],
                    "display": usuario.get("displayName") or usuario["name"],
                    "imagen": items[0]["imageUrl"],
                }
        time.sleep(1.5)
    raise ErrorBusqueda("⚠ No se pudo obtener la foto de avatar del usuario. Intenta de nuevo.")


def descargar_imagen(sesion, url):
    """Descarga la imagen (bytes PNG) para mostrar la vista previa."""
    try:
        resp = sesion.get(url, timeout=15)
    except requests.exceptions.RequestException:
        raise ErrorBusqueda("⚠ No se pudo descargar la foto de avatar.")
    if resp.status_code != 200:
        raise ErrorBusqueda(f"⚠ No se pudo descargar la foto de avatar (código {resp.status_code}).")
    return resp.content


def buscar_persona_en_pagina(sesion, servidores, imagen_objetivo, detener, avisar):
    """
    Cada servidor trae 'playerTokens' (no nombres). Se pide la foto de cada
    token y se compara con la del usuario buscado. Devuelve el servidor o None.
    """
    por_token = {}
    for s in servidores:
        for t in s.get("playerTokens") or []:
            por_token[t] = s
    tokens = list(por_token)

    for i in range(0, len(tokens), 100):  # la API acepta hasta 100 por petición
        if detener():
            raise Cancelado()
        cuerpo = [{"requestId": t, "type": "AvatarHeadshot", "targetId": 0,
                "token": t, "size": "150x150", "format": "png"} for t in tokens[i:i + 100]]
        resp = pedir(sesion, "POST", API_BATCH, detener, avisar, json=cuerpo)
        if resp.status_code != 200:
            raise ErrorBusqueda(f"⚠ Error al consultar avatares (código {resp.status_code}).")
        for item in resp.json().get("data", []):
            if item.get("imageUrl") == imagen_objetivo:
                return por_token.get(item.get("requestId"))
        time.sleep(PAUSA_ENTRE_LOTES)
    return None


# ----------------------------- Componentes ----------------------------- #
class Boton(tk.Label):
    """Botón plano con colores propios (los botones nativos no dejan cambiarlos)."""

    ESTILOS = {
        # estilo: (fondo, texto, fondo al pasar el mouse)
        "primario": (CIAN, "#04222b", CIAN_HOVER),
        "secundario": (PANEL3, TEXTO, "#263646"),
        "verde": (VERDE, "#04241a", "#5fe0ae"),
        "suave": (CIAN_OSC, CIAN, "#15505f"),
        "fantasma": (PANEL2, GRIS, PANEL3),
    }

    def __init__(self, parent, texto, comando, estilo="secundario",
                fuente=(FUENTE, 10, "bold"), padx=14, pady=8):
        self.estilo = estilo
        self.comando = comando
        self.activo = True
        bg, fg, _ = self.ESTILOS[estilo]
        super().__init__(parent, text=texto, bg=bg, fg=fg, font=fuente,
                        padx=padx, pady=pady, cursor="hand2")
        self.bind("<Enter>", self._entrar)
        self.bind("<Leave>", self._salir)
        self.bind("<ButtonRelease-1>", self._soltar)

    def _entrar(self, _):
        if self.activo:
            self.config(bg=self.ESTILOS[self.estilo][2])

    def _salir(self, _):
        if self.activo:
            self.config(bg=self.ESTILOS[self.estilo][0])

    def _soltar(self, e):
        if self.activo and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.comando()

    def poner_activo(self, activo):
        self.activo = activo
        if activo:
            bg, fg, _ = self.ESTILOS[self.estilo]
            self.config(bg=bg, fg=fg, cursor="hand2")
        else:
            self.config(bg="#161f28", fg="#44505d", cursor="arrow")


def etiqueta(parent, texto, **kw):
    kw.setdefault("bg", BG)
    kw.setdefault("fg", GRIS)
    kw.setdefault("font", (FUENTE, 8, "bold"))
    return tk.Label(parent, text=texto, anchor="w", **kw)


def campo(parent, variable=None, fuente=(MONO, 13)):
    return tk.Entry(parent, textvariable=variable, font=fuente, bg=PANEL2, fg=TEXTO,
                    insertbackground=CIAN, relief="flat", highlightthickness=1,
                    highlightbackground=BORDE, highlightcolor=CIAN,
                    selectbackground=CIAN_OSC, selectforeground=TEXTO)


# ----------------------------- Interfaz ----------------------------- #
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Roblox Server Scout")
        self.configure(bg=BG)
        self.resizable(False, False)

        self.cancelar = threading.Event()
        self.servidor_encontrado = None
        self.place_actual = None
        self.modo = 0  # 0 = servidor por ID, 1 = persona
        self.avatar_img = None
        self.usuario_comprobado = None

        estilo = ttk.Style(self)
        estilo.theme_use("clam")
        estilo.configure("Scout.Horizontal.TProgressbar", troughcolor=PANEL2, background=CIAN,
                        bordercolor=PANEL2, lightcolor=CIAN, darkcolor=CIAN, thickness=6)

        raiz = tk.Frame(self, bg=BG)
        raiz.pack(fill="both", expand=True, padx=18, pady=(16, 8))
        raiz.columnconfigure(0, weight=1)

        self._crear_cabecera(raiz)
        self._crear_place(raiz)
        self._crear_pestanas(raiz)
        self._crear_botones_busqueda(raiz)
        self._crear_estado(raiz)

        self.zona_resultado = tk.Frame(raiz, bg=BG)
        self.zona_resultado.pack(fill="x")
        self._crear_resultado()

        tk.Frame(raiz, bg=BORDE, height=1).pack(fill="x", pady=(14, 6))
        pie = tk.Frame(raiz, bg=BG)
        pie.pack(fill="x")
        tk.Label(pie, text="●", fg=VERDE, bg=BG, font=(FUENTE, 8)).pack(side="left")
        etiqueta(pie, " ENGINE: ONLINE", font=(FUENTE, 7, "bold")).pack(side="left")
        etiqueta(pie, "HUD PROTOCOL READY", font=(FUENTE, 7, "bold")).pack(side="right")

        self.seleccionar_pestana(0)
        self.bind("<Return>", lambda e: self.iniciar_busqueda())
        self.update_idletasks()
        self.minsize(520, self.winfo_reqheight())

    # --- construcción ---
    def _crear_cabecera(self, padre):
        marco = tk.Frame(padre, bg=PANEL, padx=14, pady=12)
        marco.pack(fill="x")
        izq = tk.Frame(marco, bg=PANEL)
        izq.pack(side="left")
        fila = tk.Frame(izq, bg=PANEL)
        fila.pack(anchor="w")
        tk.Label(fila, text="Instancias de Juego", bg=PANEL, fg=TEXTO,
                font=(FUENTE, 17, "bold")).pack(side="left")
        tk.Label(fila, text=" ONLINE ", bg=VERDE_OSC, fg=VERDE,
                font=(FUENTE, 7, "bold")).pack(side="left", padx=8)
        tk.Label(izq, text="Encuentra un servidor o a una persona", bg=PANEL, fg=GRIS,
                font=(FUENTE, 9)).pack(anchor="w")
        tk.Label(marco, text="ROBLOX\nSERVER SCOUT", bg=PANEL, fg=GRIS, justify="right",
                font=(FUENTE, 7, "bold")).pack(side="right")

    def _crear_place(self, padre):
        etiqueta(padre, "PLACE ID O LINK DEL JUEGO").pack(fill="x", pady=(14, 4))
        fila = tk.Frame(padre, bg=BG)
        fila.pack(fill="x")
        self.var_place = tk.StringVar()
        self.entry_place = campo(fila, self.var_place)
        self.entry_place.pack(side="left", fill="x", expand=True, ipady=7)
        self.btn_comprobar_juego = Boton(fila, "COMPROBAR", self.comprobar_juego, "suave",
                                        fuente=(FUENTE, 9, "bold"), pady=8)
        self.btn_comprobar_juego.pack(side="left", padx=(8, 0))
        self.lbl_juego = tk.Label(padre, text="", bg=BG, fg=GRIS, anchor="w", font=(FUENTE, 9))
        self.lbl_juego.pack(fill="x", pady=(4, 0))
        self.var_place.trace_add("write", lambda *a: self.lbl_juego.config(text=""))

    def _crear_pestanas(self, padre):
        barra = tk.Frame(padre, bg=PANEL2)
        barra.pack(fill="x", pady=(10, 0))
        barra.columnconfigure((0, 1), weight=1, uniform="tab")
        self.tab_widgets = []
        for i, texto in enumerate(("#  Servidor por ID", "👤  Persona")):
            marco = tk.Frame(barra, bg=PANEL2, cursor="hand2")
            marco.grid(row=0, column=i, sticky="ew")
            lbl = tk.Label(marco, text=texto, bg=PANEL2, fg=GRIS, font=(FUENTE, 10, "bold"),
                        pady=10, cursor="hand2")
            lbl.pack(fill="x")
            linea = tk.Frame(marco, bg=BORDE, height=2)
            linea.pack(fill="x")
            for w in (marco, lbl):
                w.bind("<Button-1>", lambda e, n=i: self.seleccionar_pestana(n))
            self.tab_widgets.append((marco, lbl, linea))

        self.contenedor = tk.Frame(padre, bg=PANEL, padx=14, pady=12)
        self.contenedor.pack(fill="x")

        # --- pestaña 0: servidor por ID ---
        self.frame_servidor = tk.Frame(self.contenedor, bg=PANEL)
        fila = tk.Frame(self.frame_servidor, bg=PANEL)
        fila.pack(fill="x")
        etiqueta(fila, "ID DEL SERVIDOR (COMPLETO O CORTO)", bg=PANEL).pack(side="left")
        etiqueta(fila, "HEX / UUID", bg=PANEL, font=(FUENTE, 7, "bold")).pack(side="right")
        fila = tk.Frame(self.frame_servidor, bg=PANEL)
        fila.pack(fill="x", pady=(4, 6))
        self.entry_server = campo(fila, fuente=(MONO, 16, "bold"))
        self.entry_server.config(fg=CIAN)
        self.entry_server.pack(side="left", fill="x", expand=True, ipady=8)
        self.entry_server.insert(0, "bef9-4eb0")
        Boton(fila, "✕ LIMPIAR", lambda: self.entry_server.delete(0, "end"), "fantasma",
            fuente=(FUENTE, 8, "bold"), pady=10).pack(side="left", padx=(8, 0))
        fila = tk.Frame(self.frame_servidor, bg=PANEL)
        fila.pack(fill="x")
        Boton(fila, "📋 Pegar del portapapeles", self.pegar_server, "secundario",
            fuente=(FUENTE, 8), padx=10, pady=4).pack(side="left")
        tk.Label(fila, text="  Ej: bef9-4eb0", bg=PANEL, fg=GRIS, font=(FUENTE, 8)).pack(side="left")

        # --- pestaña 1: persona ---
        self.frame_persona = tk.Frame(self.contenedor, bg=PANEL)
        fila = tk.Frame(self.frame_persona, bg=PANEL)
        fila.pack(fill="x")
        etiqueta(fila, "NOMBRE DE USUARIO DE ROBLOX", bg=PANEL).pack(side="left")
        etiqueta(fila, "AVATAR TELEMETRY MATCH", bg=PANEL, font=(FUENTE, 7, "bold")).pack(side="right")
        fila = tk.Frame(self.frame_persona, bg=PANEL)
        fila.pack(fill="x", pady=(4, 6))
        self.var_user = tk.StringVar()
        self.entry_user = campo(fila, self.var_user, fuente=(MONO, 14, "bold"))
        self.entry_user.pack(side="left", fill="x", expand=True, ipady=7)
        self.btn_comprobar = Boton(fila, "COMPROBAR", self.comprobar_usuario, "verde",
                                fuente=(FUENTE, 9, "bold"), pady=9)
        self.btn_comprobar.pack(side="left", padx=(8, 0))
        self.btn_perfil = Boton(fila, "↗", self.abrir_perfil, "secundario",
                                fuente=(FUENTE, 11, "bold"), padx=10, pady=7)
        self.btn_perfil.pack(side="left", padx=(6, 0))
        self.btn_perfil.poner_activo(False)
        tk.Label(self.frame_persona, text="Compara la foto de avatar con la de cada jugador "
                "de los servidores públicos.", bg=PANEL, fg=GRIS, font=(FUENTE, 8),
                anchor="w", wraplength=440, justify="left").pack(fill="x")

        tarjeta = tk.Frame(self.frame_persona, bg=PANEL2, padx=12, pady=12)
        tarjeta.pack(fill="x", pady=(10, 0))
        self.lbl_avatar = tk.Label(tarjeta, bg=PANEL3, fg=GRIS, font=(FUENTE, 8), width=13, height=6)
        self.lbl_avatar.pack(side="left")
        info = tk.Frame(tarjeta, bg=PANEL2)
        info.pack(side="left", fill="x", padx=14)
        self.lbl_nombre = tk.Label(info, text="", bg=PANEL2, fg=TEXTO, font=(FUENTE, 14, "bold"), anchor="w")
        self.lbl_nombre.pack(anchor="w")
        self.lbl_info = tk.Label(info, text="", bg=PANEL2, fg=GRIS, font=(FUENTE, 9), anchor="w", justify="left")
        self.lbl_info.pack(anchor="w", pady=(2, 6))
        self.lbl_chip = tk.Label(info, text="", bg=PANEL2, fg=VERDE, font=(FUENTE, 7, "bold"))
        self.lbl_chip.pack(anchor="w")
        self.limpiar_preview()
        # Si cambias el nombre, la vista previa anterior deja de valer
        self.var_user.trace_add("write", lambda *a: self.limpiar_preview())

    def _crear_botones_busqueda(self, padre):
        fila = tk.Frame(padre, bg=BG)
        fila.pack(fill="x", pady=(14, 0))
        self.btn_buscar = Boton(fila, "🔍  BUSCAR", self.iniciar_busqueda, "primario",
                                fuente=(FUENTE, 13, "bold"), pady=12)
        self.btn_buscar.pack(side="left", fill="x", expand=True)
        self.btn_cancelar = Boton(fila, "Cancelar", self.cancelar.set, "secundario",
                                fuente=(FUENTE, 11, "bold"), padx=22, pady=12)
        self.btn_cancelar.pack(side="left", padx=(10, 0))
        self.btn_cancelar.poner_activo(False)

    def _crear_estado(self, padre):
        self.progreso = ttk.Progressbar(padre, mode="indeterminate",
                                        style="Scout.Horizontal.TProgressbar")
        self.progreso.config(mode="determinate", value=0)  # vacía mientras no se busca
        self.progreso.pack(fill="x", pady=(14, 0))
        self.lbl_estado = tk.Label(padre, text="Listo para buscar.", bg=BG, fg=GRIS, anchor="w",
                                justify="left", wraplength=480, font=(FUENTE, 9))
        self.lbl_estado.pack(fill="x", pady=(6, 0))

    def _crear_resultado(self):
        self.tarjeta_res = tk.Frame(self.zona_resultado, bg=PANEL, padx=14, pady=12)
        cab = tk.Frame(self.tarjeta_res, bg=PANEL)
        cab.pack(fill="x")
        self.lbl_res_estado = tk.Label(cab, text="● ESTADO: ENCONTRADO", bg=PANEL, fg=VERDE,
                                    font=(FUENTE, 8, "bold"))
        self.lbl_res_estado.pack(side="left")

        fila = tk.Frame(self.tarjeta_res, bg=PANEL2, padx=10, pady=8)
        fila.pack(fill="x", pady=(8, 8))
        self.lbl_uuid = tk.Label(fila, text="", bg=PANEL2, fg=TEXTO, font=(MONO, 9), anchor="w")
        self.lbl_uuid.pack(side="left")
        Boton(fila, "⧉", self.copiar_click, "fantasma", fuente=(FUENTE, 10),
            padx=6, pady=0).pack(side="right")

        tiles = tk.Frame(self.tarjeta_res, bg=PANEL)
        tiles.pack(fill="x")
        tiles.columnconfigure((0, 1, 2), weight=1, uniform="t")
        self.val_jugadores = self._tile(tiles, 0, "JUGADORES")
        self.val_ping = self._tile(tiles, 1, "PING")
        self.val_fps = self._tile(tiles, 2, "RENDIMIENTO")

        self.aviso = tk.Label(self.tarjeta_res, text="", bg=AMBAR_OSC, fg=AMBAR, anchor="w",
                            justify="left", wraplength=450, padx=10, pady=8, font=(FUENTE, 9))

        acciones = tk.Frame(self.tarjeta_res, bg=PANEL)
        acciones.pack(fill="x", pady=(12, 0))
        self.btn_unirse = Boton(acciones, "▶  UNIRME A ESTE SERVIDOR", self.unirse_click, "verde",
                                fuente=(FUENTE, 10, "bold"), pady=10)
        self.btn_unirse.pack(side="left", fill="x", expand=True)
        Boton(acciones, "Copiar ID", self.copiar_click, "secundario",
            fuente=(FUENTE, 10, "bold"), padx=16, pady=10).pack(side="left", padx=(8, 0))

    def _tile(self, padre, col, titulo):
        marco = tk.Frame(padre, bg=PANEL2, padx=10, pady=8)
        marco.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
        tk.Label(marco, text=titulo, bg=PANEL2, fg=GRIS, font=(FUENTE, 7, "bold"), anchor="w").pack(anchor="w")
        valor = tk.Label(marco, text="-", bg=PANEL2, fg=TEXTO, font=(FUENTE, 18, "bold"), anchor="w")
        valor.pack(anchor="w")
        return valor

    # --- utilidades de UI (seguras entre hilos) ---
    def estado(self, texto):
        def f():
            color = VERDE if texto.startswith("✅") else ROJO if texto.startswith(("❌", "⚠")) else GRIS
            self.lbl_estado.config(text=texto, fg=color)
        self.after(0, f)

    def fin_busqueda(self):
        def f():
            self.progreso.stop()
            self.progreso.config(mode="determinate", value=0)
            self.btn_buscar.poner_activo(True)
            self.btn_cancelar.poner_activo(False)
        self.after(0, f)

    def seleccionar_pestana(self, n):
        self.modo = n
        for i, (marco, lbl, linea) in enumerate(self.tab_widgets):
            activa = i == n
            marco.config(bg=PANEL if activa else PANEL2)
            lbl.config(bg=PANEL if activa else PANEL2, fg=CIAN if activa else GRIS)
            linea.config(bg=CIAN if activa else BORDE)
        self.frame_servidor.pack_forget()
        self.frame_persona.pack_forget()
        (self.frame_servidor if n == 0 else self.frame_persona).pack(fill="x")

    def pegar_server(self):
        try:
            texto = self.clipboard_get().strip()
        except tk.TclError:
            return
        self.entry_server.delete(0, "end")
        self.entry_server.insert(0, texto)

    # --- comprobar juego (Place ID) ---
    def comprobar_juego(self):
        place_id = extraer_place_id(self.entry_place.get())
        if not place_id:
            self.estado("⚠ Escribe un Place ID válido (solo números) o el link del juego.")
            return
        self.btn_comprobar_juego.poner_activo(False)
        self.lbl_juego.config(text="Comprobando...", fg=GRIS)
        threading.Thread(target=self._comprobar_juego_hilo, args=(place_id,), daemon=True).start()

    def _comprobar_juego_hilo(self, place_id):
        sesion = requests.Session()
        sesion.headers["User-Agent"] = "Mozilla/5.0 RobloxServerFinder"
        try:
            nombre = obtener_nombre_juego(sesion, place_id, lambda: False, self.estado)
            self.after(0, lambda: self.lbl_juego.config(text=f"✓ Verificado: {nombre}", fg=VERDE))
        except ErrorBusqueda as e:
            msg = str(e)
            self.after(0, lambda: self.lbl_juego.config(text=msg, fg=ROJO))
        except Exception as e:
            msg = f"⚠ Error inesperado: {e}"
            self.after(0, lambda: self.lbl_juego.config(text=msg, fg=ROJO))
        finally:
            self.after(0, lambda: self.btn_comprobar_juego.poner_activo(True))

    # --- comprobar usuario / vista previa ---
    def limpiar_preview(self):
        self.avatar_img = None
        self.usuario_comprobado = None
        self.lbl_avatar.config(image="", text="SIN\nVISTA\nPREVIA", width=13, height=6)
        self.lbl_nombre.config(text="")
        self.lbl_info.config(text="Escribe un usuario y pulsa Comprobar")
        self.lbl_chip.config(text="")
        if hasattr(self, "btn_perfil"):
            self.btn_perfil.poner_activo(False)

    def comprobar_usuario(self):
        nombre = self.entry_user.get().strip()
        if not usuario_valido(nombre):
            self.estado("⚠ Escribe un nombre de usuario válido (3-20 caracteres: letras, números y _).")
            return
        self.btn_comprobar.poner_activo(False)
        self.btn_perfil.poner_activo(False)
        self.estado(f"Comprobando a «{nombre}»...")
        threading.Thread(target=self._comprobar_hilo, args=(nombre,), daemon=True).start()

    def _comprobar_hilo(self, nombre):
        sesion = requests.Session()
        sesion.headers["User-Agent"] = "Mozilla/5.0 RobloxServerFinder"
        try:
            info = obtener_avatar_objetivo(sesion, nombre, lambda: False, self.estado)
            datos = descargar_imagen(sesion, info["imagen"])
            self.after(0, lambda: self.mostrar_preview(info, datos))
        except ErrorBusqueda as e:
            msg = str(e)
            self.after(0, lambda: self.preview_error(msg))
        except Exception as e:
            msg = f"⚠ Error inesperado: {e}"
            self.after(0, lambda: self.preview_error(msg))

    def mostrar_preview(self, info, datos):
        self.usuario_comprobado = info
        try:
            img = tk.PhotoImage(data=base64.b64encode(datos)).zoom(2).subsample(3)  # ~100 px
            self.avatar_img = img  # referencia para que Tk no la borre
            self.lbl_avatar.config(image=img, text="", width=img.width(), height=img.height())
        except tk.TclError:
            self.lbl_avatar.config(image="", text="(sin\nimagen)", width=13, height=6)
        self.lbl_nombre.config(text=info["name"])
        self.lbl_info.config(text=f"Nombre visible: {info['display']}\nID: {info['id']}")
        self.lbl_chip.config(text="● PERFIL CARGADO")
        self.btn_perfil.poner_activo(True)
        self.btn_comprobar.poner_activo(True)
        self.estado(f"✅ El usuario «{info['name']}» existe. Si esa es su foto, pulsa Buscar.")

    def preview_error(self, msg):
        self.limpiar_preview()
        self.btn_comprobar.poner_activo(True)
        self.estado(msg)

    def abrir_perfil(self):
        if self.usuario_comprobado:
            webbrowser.open(f"https://www.roblox.com/users/{self.usuario_comprobado['id']}/profile")

    # --- búsqueda ---
    def iniciar_busqueda(self):
        if not self.btn_buscar.activo:
            return

        modo = self.modo
        place_id = extraer_place_id(self.entry_place.get())

        if not place_id:
            self.estado("⚠ Escribe un Place ID válido (solo números) o el link del juego.")
            return

        if modo == 0:
            consulta = normalizar_server_id(self.entry_server.get())
            if not consulta:
                self.estado("⚠ El ID del servidor no es válido. Usa letras a-f, números y guiones. Ej: bef9-4eb0")
                return
        else:
            consulta = self.entry_user.get().strip()
            if not usuario_valido(consulta):
                self.estado("⚠ Escribe un nombre de usuario válido (3-20 caracteres: letras, números y _).")
                return

        self.servidor_encontrado = None
        self.place_actual = place_id
        self.cancelar.clear()
        self.tarjeta_res.pack_forget()
        self.btn_buscar.poner_activo(False)
        self.btn_cancelar.poner_activo(True)
        self.progreso.config(mode="indeterminate")
        self.progreso.start(12)
        self.estado("Buscando...")

        threading.Thread(target=self.buscar, args=(modo, place_id, consulta), daemon=True).start()

    def buscar(self, modo, place_id, consulta):
        """Lanza dos búsquedas a la vez: de mayor a menor y de menor a mayor jugadores."""
        est = {
            "vistos": set(),
            "errores": [],
            "encontrado": None,
            "nombre": consulta,
            "lock": threading.Lock(),
            "fin": threading.Event(),  # se activa al encontrar o al fallar
        }

        def detener():
            return self.cancelar.is_set() or est["fin"].is_set()

        try:
            if modo == 0:
                def revisar(sesion, servidores):
                    return next((s for s in servidores if coincide(s["id"], consulta)), None)
            else:
                self.estado(f"Buscando al usuario «{consulta}»...")
                sesion0 = requests.Session()
                sesion0.headers["User-Agent"] = "Mozilla/5.0 RobloxServerFinder"
                info = obtener_avatar_objetivo(sesion0, consulta, detener, self.estado)
                est["nombre"] = info["name"]
                imagen = info["imagen"]

                def revisar(sesion, servidores):
                    return buscar_persona_en_pagina(sesion, servidores, imagen, detener, self.estado)

            hilos = [
                threading.Thread(target=self._trabajador,
                                args=(place_id, orden, revisar, est, detener), daemon=True)
                for orden in ("Desc", "Asc")
            ]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join()

            if est["encontrado"]:
                self.servidor_encontrado = est["encontrado"]
                s = est["encontrado"]
                self.after(0, lambda: self.mostrar_encontrado(modo, est["nombre"], s))
            elif self.cancelar.is_set():
                self.estado("Búsqueda cancelada.")
            elif est["errores"]:
                self.estado(est["errores"][0])
            else:
                total = len(est["vistos"])
                if modo == 0:
                    self.estado(
                        f"❌ No se encontró el servidor «{consulta}» entre {total} servidores públicos.\n"
                        "Puede que ya se haya cerrado, sea un servidor privado, o el Place ID sea de otro juego."
                    )
                else:
                    self.estado(
                        f"❌ No se encontró a «{est['nombre']}» entre {total} servidores públicos.\n"
                        "Puede que no esté jugando este juego, esté en un servidor privado, "
                        "tenga el perfil oculto o haya cambiado de servidor mientras buscábamos."
                    )
        except Cancelado:
            self.estado("Búsqueda cancelada.")
        except ErrorBusqueda as e:
            self.estado(str(e))
        except Exception as e:
            self.estado(f"⚠ Error inesperado: {e}")
        finally:
            self.fin_busqueda()

    def _trabajador(self, place_id, orden, revisar, est, detener):
        """Recorre las páginas en un sentido hasta encontrar, fallar o cruzarse con el otro."""
        sesion = requests.Session()
        sesion.headers["User-Agent"] = "Mozilla/5.0 RobloxServerFinder"

        def fallo(msg):
            with est["lock"]:
                est["errores"].append(msg)
            est["fin"].set()

        try:
            for pagina in paginas_servidores(sesion, place_id, orden, detener, self.estado):
                with est["lock"]:
                    nuevos = [s for s in pagina if s["id"] not in est["vistos"]]
                    est["vistos"].update(s["id"] for s in pagina)
                    total = len(est["vistos"])

                # Si toda la página ya la había visto el otro sentido, las dos búsquedas se cruzaron
                if pagina and not nuevos:
                    return

                hallado = revisar(sesion, nuevos)
                if hallado:
                    with est["lock"]:
                        est["encontrado"] = hallado
                    est["fin"].set()
                    return

                self.estado(f"Buscando en ambos sentidos... servidores revisados: {total}")
        except Cancelado:
            return
        except ErrorBusqueda as e:
            fallo(str(e))
        except Exception as e:
            fallo(f"⚠ Error inesperado: {e}")

    # --- resultado ---
    def mostrar_encontrado(self, modo, nombre, s):
        self.estado("✅ ¡Servidor encontrado!" if modo == 0 else f"✅ ¡{nombre} está en este servidor!")

        jugando = s.get("playing", 0)
        maximo = s.get("maxPlayers", 0)
        lleno = bool(maximo) and jugando >= maximo
        ping = s.get("ping")
        fps = s.get("fps")

        self.lbl_res_estado.config(
            text="● ESTADO: SERVIDOR LLENO" if lleno else "● ESTADO: ENCONTRADO",
            fg=AMBAR if lleno else VERDE)
        self.lbl_uuid.config(text=f"UUID: {s['id']}")
        self.val_jugadores.config(text=f"{jugando} / {maximo}", fg=AMBAR if lleno else VERDE)
        self.val_ping.config(text=f"{ping} ms" if ping is not None else "N/D", fg=TEXTO)
        self.val_fps.config(text=f"{round(fps, 1)} fps" if fps else "N/D", fg=TEXTO)

        if lleno:
            self.aviso.config(text=f"⚠ AVISO: el servidor está lleno ({jugando}/{maximo}). "
                                "Roblox puede ponerte en cola o impedir la unión directa.")
            self.aviso.pack(fill="x", pady=(8, 0), before=self.tarjeta_res.winfo_children()[-1])
        else:
            self.aviso.pack_forget()

        self.tarjeta_res.pack(fill="x", pady=(12, 0))

    def unirse_click(self):
        if self.servidor_encontrado:
            unirse(self.place_actual, self.servidor_encontrado["id"])
            self.estado("Abriendo Roblox... (debes tener la sesión iniciada en Roblox)")

    def copiar_click(self):
        if self.servidor_encontrado:
            self.clipboard_clear()
            self.clipboard_append(self.servidor_encontrado["id"])
            self.estado("📋 ID del servidor copiado al portapapeles.")


if __name__ == "__main__":
    App().mainloop()

#python roblox_buscador.py