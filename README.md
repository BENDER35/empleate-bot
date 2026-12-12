# Mirror Status
- GitHub: https://github.com/BENDER35/scr_empl_cand_dir
- GitLab: https://gitlab.com/BENDER_5000/scr_empl_cand_dir

This project is mirrored between GitHub and GitLab for backup and accessibility.


> Herramienta personal de automatización que se inscribe automáticamente en ofertas de empleo del portal [empleate.gob.es](https://empleate.gob.es), con panel de control web incluido.

---

## 📋 Índice

1. [¿Qué hace este bot?](#-qué-hace-este-bot)
2. [Requisitos previos](#-requisitos-previos)
3. [Instalación](#-instalación)
4. [Cómo usarlo](#-cómo-usarlo)
5. [Configurador gráfico de config.json](#-configurador-gráfico-de-configjson)
6. [Desinstalación](#-desinstalación)
7. [Estructura del proyecto](#-estructura-del-proyecto)
8. [Referencia de configuración](#-referencia-de-configuración)
9. [Panel de control web](#-panel-de-control-web)
10. [Ajuste de selectores (primera vez)](#-ajuste-de-selectores-primera-vez)
11. [Preguntas frecuentes](#-preguntas-frecuentes)
12. [Limitaciones y advertencias](#-limitaciones-y-advertencias)

---

## 🎯 ¿Qué hace este bot?

EmpleoBot automatiza el proceso de búsqueda e inscripción en ofertas de empleo del portal **Empleate del SEPE**:

- ✅ **Login automático** con tu usuario y contraseña
- ✅ **Búsqueda filtrada** por palabras clave, provincia, jornada y tipo de contrato
- ✅ **Inscripción automática** en todas las ofertas que cumplan los filtros
- ✅ **Historial local** de candidaturas enviadas (no vuelve a aplicar a la misma oferta)
- ✅ **Comportamiento humano** (pausas aleatorias entre acciones para no ser detectado)
- ✅ **Panel web** para configurar, lanzar, monitorizar y revisar el historial
- ✅ **Log en tiempo real** accesible desde el propio panel

---

## 💻 Requisitos previos

| Requisito | Versión mínima | Notas |
|-----------|---------------|-------|
| Python    | 3.9+          | Comprueba con `python3 --version` |
| pip       | Cualquiera    | Viene con Python |
| Conexión a internet | — | Para acceder al portal y descargar Chromium |
| Cuenta en Empleate | — | Con **usuario + contraseña** (no Cl@ve PIN) |

> **Nota:** Este bot requiere que tu acceso a Empleate sea con **formulario de usuario y contraseña** directamente en el portal. No es compatible con autenticación por Cl@ve PIN (SMS) ni con DNIe.

---

## 🚀 Instalación

### Paso 1 — Clonar o descargar el proyecto

```bash
# Si tienes Git:
git clone <url-del-repo> empleobot
cd empleobot

# O simplemente descomprime el ZIP en una carpeta
cd scr_empl_cand_dir
```

### Paso 2 — Ejecutar el instalador automático

```bash
python3 setup.py
```

Este script:
1. Verifica que tienes Python 3.9+
2. Instala `playwright` y `flask`
3. Descarga el navegador **Chromium** (~130 MB, solo la primera vez)

> ⏳ La descarga de Chromium puede tardar 1-3 minutos según tu conexión.

### Paso 3 — ¡Listo!

```bash
python3 server.py
```

Abre **http://localhost:5000** en tu navegador.

---

## 🎮 Cómo usarlo

### 1. Configurar credenciales y filtros

1. Ve a la sección **⚙️ Configuración** en el panel web
2. Introduce tu **usuario** (NIF o email) y **contraseña** de Empleate
3. Rellena los **filtros de búsqueda**:
   - *Palabras clave*: puesto que buscas (ej: `administrativo`, `electricista`, `enfermero`)
   - *Provincia*: limita la búsqueda geográficamente
   - *Tipo de jornada*: completa, parcial o indiferente
   - *Tipo de contrato*: indefinido, temporal, prácticas
4. Configura el **máximo de candidaturas por sesión** (por defecto: 20)
5. Pulsa **💾 Guardar cambios**

> ¿Quieres empezar de cero? Pulsa **↺ Restaurar de fábrica** para borrar credenciales, filtros y opciones y volver a los valores por defecto (el historial no se borra). También puedes hacerlo desde la terminal:
> ```bash
> python3 bot.py --reset-config
> # Conservando usuario y contraseña:
> python3 bot.py --reset-config --keep-credentials
> ```

### 2. Lanzar el bot

1. Ve a la sección **📊 Panel**
2. Pulsa **▶ Iniciar bot**
3. El bot se lanza en segundo plano. Verás el estado actualizarse en tiempo real.

### 3. Monitorizar el progreso

- **Estado del bot**: indicador con animación en el Panel
- **Estadísticas**: candidaturas totales, enviadas hoy, sesión actual
- **Consola 🖥️**: log detallado de cada acción del bot

### 4. Detener el bot

- Pulsa **⏹ Detener** en el Panel
- El bot termina de procesar la oferta actual y para limpiamente

### 5. Revisar el historial

- Ve a **📋 Historial** para ver todas las candidaturas enviadas
- Puedes borrar el historial con el botón 🗑 (el bot volverá a aplicar a las mismas ofertas)

---

## 🖱️ Configurador gráfico de config.json

Si solo quieres editar la configuración sin abrir el panel completo, usa el
configurador independiente. Se abre en tu navegador habitual y **no necesita
Flask ni Playwright**, solo Python:

```bash
python3 configurador.py
```

Se abrirá automáticamente `http://127.0.0.1:5010` en tu navegador. Desde ahí
puedes cambiar credenciales, filtros, límite de candidaturas y modo headless,
ver una vista previa del JSON y guardar directamente en `config.json`.

```bash
# Cambiar el puerto local
python3 configurador.py --port 5020

# No abrir el navegador automáticamente
python3 configurador.py --no-browser
```

> 🔒 El configurador escucha **solo en 127.0.0.1** (tu propio equipo), comprueba
> el origen de las peticiones y no expone la configuración a la red local.

También puedes abrir `configurador.html` directamente con doble clic. En ese
caso el navegador no puede escribir el archivo del proyecto sin permiso, así que
el configurador te pedirá **abrir `config.json`** y guardará sobre ese mismo
archivo (o descargará una copia si el navegador no soporta escritura directa).
Para editar el archivo del proyecto sin pasos extra, usa `python3 configurador.py`.

---

## 🧹 Desinstalación

El script `uninstall.py` elimina el entorno instalado por `setup.py`:

```bash
python3 uninstall.py
```

De forma interactiva te permite decidir qué hacer. También acepta opciones:

| Opción | Efecto |
|--------|--------|
| `-y`, `--yes` | Sin preguntas. Conserva `config.json` e historial. |
| `--purge` | Elimina también `config.json` (credenciales) y `candidaturas.json` (historial). |
| `--keep-deps` | No desinstala los paquetes Python `playwright` y `flask`. |
| `--keep-browser` | No elimina los navegadores descargados por Playwright. |

El desinstalador:

1. Detiene el bot o el servidor si están en ejecución.
2. Elimina los navegadores de Playwright (`~/.cache/ms-playwright`).
3. Desinstala `playwright` y `flask` de Python.
4. Borra `__pycache__`, `bot.log` y `status.json`.
5. Opcionalmente borra `config.json` y `candidaturas.json`.

Ejemplos:

```bash
# Desinstalación limpia conservando configuración e historial
python3 uninstall.py -y

# Borrado completo, incluidas credenciales e historial
python3 uninstall.py -y --purge

# Solo limpiar navegadores y archivos temporales
python3 uninstall.py -y --keep-deps
```

> ℹ️ Los archivos fuente (`bot.py`, `server.py`, `index.html`, etc.) **no se
> eliminan**. Si ya no necesitas el proyecto, borra la carpeta manualmente.

---

## 📁 Estructura del proyecto

```
scr_empl_cand_dir/
│
├── bot.py              ← Automatizador principal (Playwright)
├── server.py           ← Servidor Flask (API + frontend)
├── index.html          ← Interfaz web (panel de control)
│
├── configurador.py     ← Lanzador local del configurador
├── configurador.html   ← Configurador gráfico de config.json
│
├── setup.py            ← Instalador de dependencias
├── uninstall.py        ← Desinstalador del entorno
│
├── config.json         ← Configuración (credenciales + filtros)
├── candidaturas.json   ← Historial de candidaturas enviadas [AUTO]
├── bot.log             ← Log detallado del bot [AUTO]
│
└── README.md           ← Este archivo
```

> Los archivos marcados con `[AUTO]` se crean automáticamente al ejecutar el bot por primera vez.

---

## 🔧 Referencia de configuración

El fichero `config.json` puede editarse manualmente o desde el panel web:

```json
{
  "credenciales": {
    "usuario": "12345678A",
    "contrasena": "tu_contraseña"
  },
  "filtros": {
    "palabra_clave": "administrativo",
    "provincia": "Madrid",
    "jornada": "completa",
    "tipo_contrato": "indefinido"
  },
  "max_candidaturas_por_sesion": 20,
  "headless": true
}
```

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `credenciales.usuario` | string | NIF, NIE o email de tu cuenta Empleate |
| `credenciales.contrasena` | string | Contraseña de tu cuenta Empleate |
| `filtros.palabra_clave` | string | Término de búsqueda (vacío = todas las ofertas) |
| `filtros.provincia` | string | Nombre de la provincia (vacío = toda España) |
| `filtros.jornada` | string | `completa`, `parcial`, `indiferente` o vacío |
| `filtros.tipo_contrato` | string | `indefinido`, `temporal`, `practicas` o vacío |
| `max_candidaturas_por_sesion` | int | Límite de inscripciones por sesión (recomendado: ≤ 30) |
| `headless` | bool | `true` = navegador invisible (recomendado); `false` = ves el navegador |

---

## 🖥️ Panel de control web

Accede desde **http://localhost:5000**

### Secciones

| Sección | Descripción |
|---------|-------------|
| 📊 **Panel** | Estado del bot, estadísticas y últimas candidaturas |
| ⚙️ **Configuración** | Credenciales, filtros y comportamiento |
| 📋 **Historial** | Tabla completa de todas las candidaturas enviadas |
| 🖥️ **Consola** | Log en tiempo real del bot |

### API REST (uso avanzado)

El servidor Flask expone los siguientes endpoints:

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET`  | `/api/status` | Estado actual del bot |
| `GET`  | `/api/config` | Configuración (contraseña oculta) |
| `POST` | `/api/config` | Guardar configuración |
| `POST` | `/api/config/reset` | Restaurar configuración de fábrica |
| `GET`  | `/api/candidaturas` | Historial completo en JSON |
| `DELETE` | `/api/candidaturas` | Borrar historial |
| `POST` | `/api/bot/start` | Iniciar el bot |
| `POST` | `/api/bot/stop` | Detener el bot |
| `GET`  | `/api/log` | Últimas 100 líneas del log |

---

## 🔍 Ajuste de selectores (primera vez)

El bot usa selectores CSS/HTML genéricos que intentan localizar los elementos del portal. **La primera vez que lo ejecutes**, si el portal tiene una estructura diferente a la esperada, el bot puede fallar en algún paso. Esto es normal y fácil de corregir.

### Cómo diagnosticar

1. Ejecuta el bot con **`"headless": false`** en `config.json` (verás el navegador)
2. Observa en qué paso falla (login, búsqueda, inscripción)
3. Consulta el error en la **Consola** del panel web o en `bot.log`

### Cómo usar el Playwright Inspector para obtener selectores

```bash
python3 -m playwright codegen https://empleate.gob.es
```

Esto abre el navegador en modo grabación: cada clic que hagas genera el selector exacto del elemento. Copia el selector al fichero `bot.py` en la función correspondiente.

### Funciones de `bot.py` que pueden necesitar ajuste

| Función | Qué hace | Qué ajustar |
|---------|----------|-------------|
| `run_bot()` bloque LOGIN | Hace login | Selectores del campo usuario, contraseña y botón |
| `_aplicar_filtros()` | Aplica filtros de búsqueda | Selectores de los campos y botón buscar |
| `_get_oferta_cards()` | Obtiene la lista de ofertas | Selector de las tarjetas de oferta |
| `_procesar_oferta()` | Se inscribe en una oferta | Selectores del botón inscribir y confirmación |
| `_siguiente_pagina()` | Paginación | Selector del botón "Siguiente" |

---

## ❓ Preguntas frecuentes

**¿Es seguro guardar mi contraseña en `config.json`?**
> El fichero se guarda **solo en tu ordenador**, nunca se envía a ningún servidor externo. Para mayor seguridad, asegúrate de que la carpeta del proyecto no esté en una ubicación compartida o sincronizada con la nube sin cifrado.

**¿El bot puede ser detectado por Empleate?**
> El bot usa pausas aleatorias y se hace pasar por un usuario real (User-Agent normal, sin flags de automatización). Aun así, un uso muy intensivo (más de 50 candidaturas seguidas) puede llamar la atención. Se recomienda no superar **20-30 candidaturas por sesión**.

**¿Puedo programarlo para que se ejecute automáticamente?**
> Sí. Puedes usar `cron` (Linux/Mac) o el Programador de tareas (Windows) para ejecutar `python3 server.py` al inicio, y luego llamar a la API con un simple script:
> ```bash
> # Ejemplo: iniciar el bot automáticamente a las 9:00 cada día laborable
> 0 9 * * 1-5 curl -s -X POST http://localhost:5000/api/bot/start
> ```

**El bot dice "No se encontró el formulario de login". ¿Qué hago?**
> El portal puede haber actualizado su HTML. Usa `playwright codegen https://empleate.gob.es` para inspeccionar los selectores actuales y actualiza las líneas correspondientes en `bot.py`.

**¿Cómo veo a qué ofertas me he inscrito?**
> En la sección **📋 Historial** del panel web, o abriendo directamente `candidaturas.json`.

**¿Puedo ejecutar el bot sin el panel web?**
> Sí, directamente desde la terminal:
> ```bash
> python3 bot.py
> ```
> Asegúrate de que `config.json` está correctamente rellenado antes.

**¿Funciona en Windows/Mac?**
> Sí, Playwright y Flask son multiplataforma. El proceso de instalación es idéntico.

---

## ⚠️ Limitaciones y advertencias

> **AVISO:** Este bot es una herramienta de **uso personal**. Úsalo con responsabilidad:
> - No apliques a ofertas en las que no estés genuinamente interesado.
> - No establezcas límites de candidaturas excesivamente altos.
> - El portal puede actualizar su HTML en cualquier momento, requiriendo ajustes en los selectores.

> **SEGURIDAD:**
> - **No compartas tu `config.json`**: contiene tu contraseña en texto plano.
> - El autoenvío masivo de candidaturas puede resultar en el **bloqueo de tu cuenta** si el portal detecta actividad anómala.
> - El autor no se responsabiliza del uso que se haga de esta herramienta.

---

## 📄 Licencia

Uso personal. No redistribuir sin permiso.

---

*Desarrollado con ❤️ usando [Playwright](https://playwright.dev/python/) y [Flask](https://flask.palletsprojects.com/).*

## Uso en Windows

- **WSL2 (recomendado):** `wsl --install`, después abre Ubuntu y ejecuta los scripts `.sh` como en Linux.
- **PowerShell nativo:** los scripts de espejo tienen versión `.ps1` en `scripts/`:

```powershell
$env:GITLAB_TOKEN = "tu-token-de-gitlab"
.\scripts\mirror-to-gitlab.ps1
$env:GH_TOKEN = "tu-token-de-github"
.\scripts\mirror-to-github.ps1
```

- Si el script principal solo existe en Bash, ejecútalo desde WSL o Git Bash.


## Uso en Android

- **Termux (recomendado):** instala Termux desde F-Droid y ejecuta `pkg update && pkg install git openssh`; después clona el repositorio con `git clone <url>`.
- **Scripts de espejo para Termux:** están en `scripts/` con el sufijo `.termux.sh`:

```bash
export GITLAB_TOKEN="tu-token-de-gitlab"
./scripts/mirror-to-gitlab.termux.sh
export GH_TOKEN="tu-token-de-github"
./scripts/mirror-to-github.termux.sh
```

- Los scripts `.sh` originales también funcionan en Termux. Si alguna herramienta requiere escritorio, usa `proot-distro install ubuntu`.


## Versión Windows (.NET)

El espejo también está implementado en C#/.NET 10 en `dotnet/MirrorNet`:

```powershell
cd dotnet\MirrorNet
dotnet publish -c Release -r win-x64 --self-contained false
$env:GITLAB_TOKEN = "tu-token-de-gitlab"
.\bin\Release\net10.0\win-x64\publish\MirrorNet.exe --to=gitlab
$env:GH_TOKEN = "tu-token-de-github"
.\bin\Release\net10.0\win-x64\publish\MirrorNet.exe --to=github
```

Los repositorios de destino ya vienen configurados en `mirror.json`; también puedes indicarlos con `--repo=owner/name.git`.

<!-- PLATAFORMAS:INICIO -->
## Plataformas: Windows · Android (APK) · Termux y espejo GitHub <-> GitLab

| Plataforma | Versión en este repo | Uso |
|---|---|---|
| Linux | Programa principal del repo (`bot.py`) | Ejecuta el programa como indica el README principal |
| Windows | `windows/empleate-bot.cmd` / `windows/empleate-bot.ps1` | `powershell -ExecutionPolicy Bypass -File windows\empleate-bot.ps1 --list` · `windows\empleate-bot.cmd` |
| Android (APK) | `android/empleate-bot.apk` (WebView + puente a Termux) | Instala el APK y pulsa «Ejecutar en Termux» (requiere Termux de F-Droid) |
| Termux | `termux/empleate-bot.sh` | `bash termux/empleate-bot.sh --install` · `bash termux/empleate-bot.sh --list` · `bash termux/empleate-bot.sh --run 1` |

- **Espejo bidireccional automático:** GitHub: https://github.com/BENDER35/empleate-bot · GitLab: https://gitlab.com/BENDER_5000/empleate-bot
- GitLab → GitHub: *push mirror* nativo de GitLab (Settings → Repository → Mirroring) + respaldo `mirror-pull-gitlab.yml`.
- GitHub → GitLab: workflow `mirror-to-gitlab.yml` + `scripts/mirror.sh --to gitlab` (sin `--force`; si diverge, avisa).
- Verificar sin escribir: `bash scripts/mirror.sh --to gitlab --verify` y `bash scripts/mirror.sh --to github --verify`.
- Detalle completo y comandos de compilación: [`PLATAFORMAS.md`](PLATAFORMAS.md).
<!-- PLATAFORMAS:FIN -->
