# Roblox Server Scout

Aplicación de escritorio con interfaz gráfica, hecha en Python y Tkinter, para encontrar servidores públicos de Roblox. Tiene dos modos de búsqueda:

- **Servidor por ID:** localiza un servidor público dentro de un juego a partir de su ID, completo o corto (por ejemplo `bef9-4eb0`).
- **Persona:** localiza a un jugador por su nombre de usuario, comparando su foto de avatar con la de los jugadores de cada servidor público.

Al encontrar el servidor, la app muestra sus datos (jugadores, ping y rendimiento) y permite unirse con un clic o copiar su ID.

![Captura de la aplicación](capturas/app.png)

> Reemplaza esta imagen por una captura o GIF de la app en uso y guárdala en la carpeta `capturas/`.

---

## Características

- Interfaz oscura con pestañas para cada modo de búsqueda.
- Acepta el Place ID o el link completo del juego.
- Botón **COMPROBAR** para verificar que el juego existe antes de buscar.
- Búsqueda simultánea en ambos sentidos (de mayor a menor y de menor a mayor cantidad de jugadores) para encontrar el servidor más rápido.
- Vista previa del usuario (avatar, nombre visible e ID) antes de buscarlo.
- Manejo automático del límite de peticiones de Roblox (error 429), con reintentos y cuenta regresiva.
- Botón **Cancelar** para detener la búsqueda en cualquier momento.
- Acciones sobre el resultado: unirse al servidor y copiar su ID.

---

## Requisitos

- Python 3.8 o superior ([descargar](https://www.python.org/downloads/)). En Windows, marca la casilla "Add Python to PATH" durante la instalación.
- La librería `requests`.
- Tkinter, que viene incluido con Python en Windows y macOS. En algunas distribuciones de Linux se instala aparte: `sudo apt install python3-tk`.
- Para unirse a un servidor: Roblox instalado y la sesión iniciada.

No se necesitan cuentas de desarrollador, API keys ni cookies. La aplicación solo usa las APIs públicas de Roblox.

---

## Instalación

1. Clona el repositorio (o descarga el ZIP desde GitHub):

   ```bash
   git clone https://github.com/manusito12357/Buscador-de-Servers.git
   cd Buscador-de-Servers
   ```

2. Instala la dependencia:

   ```bash
   pip install requests
   ```

   Si el repositorio incluye un `requirements.txt`, también puedes usar:

   ```bash
   pip install -r requirements.txt
   ```

---

## Ejecución

Desde la carpeta del proyecto:

```bash
python roblox_buscador.py
```

Según tu sistema, el comando puede ser `py roblox_buscador.py` (Windows) o `python3 roblox_buscador.py` (macOS y Linux).

---

## Uso

### 1. Indicar el juego

En el campo **PLACE ID O LINK DEL JUEGO** escribe una de estas opciones:

- El Place ID (solo números), por ejemplo `920587237`.
- El link del juego, por ejemplo `https://www.roblox.com/games/920587237/Nombre-del-juego`.

Pulsa **COMPROBAR** para verificar que el juego existe. Si es válido, aparecerá su nombre en verde.

El Place ID se encuentra en la URL de la página del juego en roblox.com, justo después de `/games/`.

### 2. Elegir el modo de búsqueda

**Pestaña "Servidor por ID"**

1. Escribe el ID del servidor, completo o corto (por ejemplo `bef9-4eb0`). También puedes usar el botón "Pegar del portapapeles".
2. Pulsa **BUSCAR** o la tecla `Enter`.

Se aceptan formatos como `bef9-4eb0` o `ID: bef9-4eb0`. Solo se permiten letras de la a a la f, números y guiones.

**Pestaña "Persona"**

1. Escribe el nombre de usuario de Roblox (de 3 a 20 caracteres: letras, números y `_`).
2. Pulsa **COMPROBAR** para ver su avatar, nombre visible e ID y confirmar que es la persona correcta. El botón de flecha abre su perfil en el navegador.
3. Pulsa **BUSCAR**.

### 3. Resultado

Si se encuentra el servidor, aparece una tarjeta con:

- El UUID completo del servidor.
- Jugadores (actuales y máximo), ping y rendimiento en fps.
- Un aviso si el servidor está lleno, ya que Roblox puede ponerte en cola o impedir la unión directa.

Desde la tarjeta puedes pulsar **UNIRME A ESTE SERVIDOR** o **Copiar ID**.

---

## Limitaciones

- Solo busca en servidores públicos; no encuentra servidores privados ni VIP.
- Revisa hasta unos 60.000 servidores por sentido.
- El modo Persona compara fotos de avatar, por lo que puede fallar si el jugador cambió de servidor durante la búsqueda, si cambió su avatar hace muy poco o si no está jugando ese juego.
- Roblox limita las peticiones. En búsquedas largas la app puede esperar unos segundos o minutos antes de continuar; es un comportamiento normal.
- El botón de unirse usa el protocolo `roblox://`, por lo que requiere tener Roblox instalado.

---

## Crear un ejecutable (opcional)

Para compartir la aplicación sin que el usuario tenga que instalar Python:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed roblox_buscador.py
```

El archivo `.exe` se genera en la carpeta `dist/` y puede publicarse en la sección Releases de GitHub.

---

## Tecnologías

- Python 3
- Tkinter / ttk para la interfaz
- requests para consumir las APIs públicas de Roblox
- threading para buscar sin congelar la ventana

---

## Aviso legal

Este proyecto es educativo y no oficial. No está afiliado, respaldado ni patrocinado por Roblox Corporation. Debe usarse respetando los [Términos de Uso de Roblox](https://en.help.roblox.com/hc/en-us/articles/115004647846) y sin hacer un uso abusivo de sus APIs.

---

## Autor

Desarrollado por [manusito12357](https://github.com/manusito12357).
