# Guía Didáctica de EmpleoBot

## Introducción

Esta guía explica detalladamente cómo funciona EmpleoBot, desde la arquitectura
del código hasta el flujo de trabajo completo. Está pensada para usuarios que
quieran entender cada paso, personalizar el bot o contribuir con mejoras.

### Estructura del paquete

```
empleobot/
├── __init__.py       ← Versión 2.0.0, __all__, import público
├── auth.py           ← Gestión de login y sesión
├── config.py         ← Carga, validación y guardado seguro
├── selectors.json    ← Selectores CSS configurables
├── selectors.py      ← Motor de búsqueda de selectores
├── portal.py         ← Navegación, búsqueda, ofertas, inscripción
├── runner.py         ← Orquestador de una sesión completa
├── cli.py            ← Interfaz de línea de comandos
├── __main__.py       ← Punto de entrada `python -m empleobot`
├── diagnostics.py    ← Modo diagnóstico (solo lectura)
├── models.py         ← Modelos de datos (Offer, ApplicationResult)
├── storage.py        ← Base de datos SQLite + idempotencia
├── logging_setup.py  ← Logger con redacción de secretos
├── paths.py          ← Rutas de datos (data/, auth.json, DB)
└── web.py            ← Servidor web Flask (panel local)
```

## Flujo completo de trabajo

### 1. Inicialización y configuración

Al iniciar (`python -m empleobot run` o desde el panel web):

1. **Carga de configuración** (`config.py`):
   - Se lee `config.json` (o se crea uno nuevo con valores de fábrica)
   - Se aplican valores por defecto y variables de entorno (`EMPLEOBOT_USUARIO`, etc.)
   - Se validan rangos y tipos; las claves desconocidas se conservan para futuras versiones
   - La contraseña se enmascara internamente pero se guarda en el archivo

2. **Configuración de logging** (`logging_setup.py`):
   - Se crea un logger `empleobot` con salida a consola y archivo rotativo
   - Se registran patrones de secretos para nunca aparecer en los logs (contraseña, NIF)
   - Fichero de log: `data/bot.log`, rotación cada 2 MB, máximo 3 copias

3. **Directorios y persistencia** (`paths.py`):
   - `data/` directorio de datos (DB, sesión, logs, diagnósticos)
   - `diagnostico/` instantáneas del portal cuando se ejecuta diagnóstico
   - Base de datos SQLite `data/empleate.db` para idempotencia
   - Sesión guardada `data/auth.json` (cookies + sessionStorage)

4. **Login y sesión** (`auth.py`):
   - La autenticación se verifica contra el endpoint real `/empleate/open/pueweb/islogged`
   - No se usa heurística de URL (fallo corregido en la v1)
   - Se guarda `storage_state` de Playwright **más** un snapshot de `sessionStorage`
   - La clave crítica es `pue.isAuthenticated` (JSON `1`) en sessionStorage
   - `context.add_init_script` inyecta el snapshot al reiniciar el navegador

### 2. Sesión de navegación

Una vez autenticado, el orquestador (`runner.py`) toma el control:

1. **Lanzar navegador** (Playwright Chromium, headless por defecto):
   - viewport 1366×900, locale `es-ES`, zona `Europe/Madrid`
   - Se restaura sessionStorage si hay sesión guardada

2. **Ir a la página de inicio** (`https://empleate.gob.es/empleo/`):
   - Se aceptan cookies/supervisores si aparecen
   - Si no hay sesión, se muestra el botón **ENTRAR**

3. **Login** (`auth.login()`):
   - Clic en botón ENTRAR → se abre modal con `#user-input` y `#password-input`
   - Se rellena el formulario `loginForm` (ng-submit) y se pulsa Enter
   - Se espera respuesta del servidor `/empleate/open/pueweb/islogged`
   - Si falla, reintento pulsando `#submit-form` (oculto)
   - Al éxito: se guarda `storage_state` + `sessionStorage` para futuras ejecuciones

4. **Búsqueda de ofertas** (`portal.go_to_search()`):
   - Se construye URL: `{base}/emblemato/#/trabajo?search={palabra}&pag={índice}&provincia={códigoINE}`
   - Se descartan overlays (cookies, modales, encuestas)
   - Se espera a que aparezcan los enlaces `a[href*='#/oferta/']`
   - Se inspecciona si hay "no results" y se detiene suavemente

5. **Recolección de ofertas** (`portal.collect_offers()`):
   - Se extraen ofertas únicas por ID numérico final de la URL (`/oferta/1234567890`)
   - Se deduplica por oferta ya considerada en la sesión actual

6. **Procesar cada oferta** (`runner._process_offer()`):
   - **Abrir oferta** (`open_offer()`): navegar a `#/oferta/{id}`
   - Verificar título, empresa, si ya está inscrita (`is_already_applied`)
   - Si hay botón **Inscribirse** (`#btn_inscribe`):
     - Clic → aparece modal `#modalDoInscribe`
     - **Cuestionario** (`_fill_questionnaire()`):
       - Preguntas `answer1`, `answer2`, `answer3` (select con plugin chosen)
       - Pregunta `answer4` (textarea libre)
       - Estrategia: `omitir` (omite ofertas con preguntas sin configurar) o `primer_opción`
     - **Perfil/CV** (`_select_profile()`): `#groupAccountFilter` (select de perfiles guardados)
     - **Carta de presentación** (`_fill_cover_letter()`): `#coverLetter` (textarea opcional)
     - **Adjuntar CV** (`_upload_cv()`): `#documentos` (input type=file)
     - Clic en **Siguiente** (step 1) → **Aceptar** (step 2)
     - Si `modo_simulacion`: hacer captura y cancelar
     - Si modo real: clic en **Aceptar** → esperar confirmación
   - **Verificar inscripción** (`_verify_after_submit()`): recargar oferta y comprobar
     - `is_already_applied` → éxito
     - Modal de error → fallo
     - Si no se confirma → captura de error

7. **Pausas humanas** (`human_pause()`):
   - Intervalo aleatorio entre `pausa_min_s` y `pausa_max_s` (por defecto 1.5-4.0 s)
   - Entre candidaturas: `pausa_candidatura_min_s` a `pausa_candidatura_max_s` (3-7 s)
   - Entre páginas: `pausa_min_s` a `pausa_max_s` (1.5-4.0 s)

8. **Páginación** (`portal._siguiente_pagina` en código anterior, `go_to_search` con pág):
   - Se itera `max_paginas` veces (por defecto 5)
   - Se detiene antes si se alcanzó el límite de candidaturas o el usuario lo para

9. **Finalización**:
   - Se guarda la sesión (`auth.save_session()`) con cookies + sessionStorage
   - Se registra en la base de datos cada candidatura (`storage.record()`)
   - Se actualiza `status.json` y `bot.log`
   - Se crea entrada en la tabla `runs` de SQLite con resumen

### 3. Diálogo diagnóstico (modo solo lectura)

Se ejecuta con `python -m empleobot diagnose`:

1. Navegador headless, se carga portal, se restaura sesión si existe
2. Se comprueba autenticación contra `/empleate/open/pueweb/islogged`
3. Se reporta qué selectores CSS coinciden y cuáles no (`diagnostics.py._selector_report`)
4. Se toman capturas de pantalla y HTML de las páginas clave
5. Se inspeccionan ofertas aleatorias (hasta el límite configurado)
6. Se guarda un informe JSON en `diagnostico/ultimo.json` y `diagnostico/diagnostico-YYYYMMDD-HHMMSS.json`
7. Se imprime un resumen legible en la terminal

### 4. Gestión de estado y persistencia

- **SQLite (`data/empleate.db`)**:
  - Tabla `applications`: `offer_id PK, title, company, url, status, note, applied_at`
  - Tabla `runs`: `id PK, started_at, finished_at, status, considered, applied, skipped, simulated, errors, message`
  - Idempotencia: `has_applied(offer_id)` evita reprocesar
  - Migración automática desde `candidaturas.json` (v1) la primera vez

- **Sesión (`data/auth.json`)**:
  - `version: 1`
  - `saved_at: ISO timestamp`
  - `user_hint`: usuario enmascarado (primeros y últimos caracteres)
  - `storage_state`: objeto completo de Playwright (cookies, localStorage, etc.)
  - `session_storage`: mapa `pue.isAuthenticated` y otras claves de sessionStorage

- **Estado (`data/status.json`)**:
  - `estado`: `idle`, `running`, `done`, `error`
  - `mensaje`: descripción humana
  - `timestamp`: cuándo se escribió
  - `aplicadas/total`: contador desde la primera instalación

- **Log (`data/bot.log`)**:
  - Rotativo (2 MB, 3 copias), redacción de secretos automática
  - Nivel configurable (`log_level` en config.json)

## Detalles técnicos importantes

### Endpoints del portal

| Endpoint | Descripción |
|----------|-------------|
| `https://empleate.gob.es/empleo/` | Página principal, botón ENTRAR |
| `https://empleate.gob.es/empleo/#/trabajo?search=&pag=&provincia=` | Resultados de búsqueda |
| `https://empleate.gob.es/empleo/#/oferta/{id}` | Página detalle de oferta |
| `https://empleate.gob.es/empleate/open/pueweb/islogged` | **Autoridad**: `{"status":"200","response":false}` = anónimo, `true` = logged |
| `https://empleate.gob.es/empleate/open/pueweb/appConfig` | Configuración de la SPA |

### Selectores clave (de `selectors.json`)

| Grupo | Selector | Propósito |
|-------|----------|-----------|
| `login.entry` | `button.btn-enter:visible` | Botón ENTRAR en la homepage |
| `login.user` | `#user-input` | Campo usuario en el modal |
| `login.password` | `#password-input` | Campo contraseña en el modal |
| `search.input` | `#searchbar` | Campo de texto búsqueda |
| `search.offer_links` | `a[href*='#/oferta/']` | Enlaces a ofertas en resultados |
| `offer.inscribe` | `#btn_inscribe` | Botón "Inscribirse" en la oferta |
| `offer.modal` | `#modalDoInscribe` | Modal de inscripción |
| `offer.step1` | `#paso1inscripcion` | Paso 1 del cuestionario |
| `offer.step2` | `#paso2inscripcion` | Paso 2 del cuestionario |
| `offer.accept` | `#paso2inscripcion button[data-ng-click='doInscribe();']` | Botón Aceptar paso 2 |
| `offer.cancel` | `#modalDoInscribe button[data-dismiss='modal']` | Botón Cancelar |
| `offer.unsubscribe` | `#btn_uninscribe` | Ya inscrito (oculto si no) |
| `offer.profile` | `#groupAccountFilter` | Perfil/CV para inscribirse |
| `offer.answer1..4` | `#answer1` … `#answer4` | Respuestas del cuestionario |

### Manejo de errores y casos edge

| Situación | Qué hace el bot |
|-----------|-----------------|
| Credenciales incorrectas | `AuthError` con mensaje del portal |
| Sesión caducada durante la ejecución | Re-login automático una vez, luego reintentar |
| Oferta sin botón inscribirse (externa/cerrada) | Status `external`, se pasa a la siguiente |
| Cuestionario sin responder (sin config) | Status `skipped`, se registra y se pasa a la siguiente |
| No hay más ofertas | Finaliza la sesión actual |
| Usuario pulsa "Detener" | `stop_event` levanta, sesión actual termina limpiamente |
| Error inesperado (excepción) | Captura, screenshot de error, status `failed`, continúa con la siguiente |

### Seguridad y buenas prácticas

1. **Nunca** compartir `config.json` ni `auth.json` en repos públicos o nubes
2. El bot escribe `config.json` con permisos `600` (solo dueño puede leer)
3. Las contraseñas se enmascaran en los logs (`logging_setup.RedactFilter`)
4. El servidor web escucha solo `127.0.0.1` por defecto
5. Se recomienda no exceder 20-30 candidaturas por sesión
6. Las pausas aleatorias imitan comportamiento humano y reducen riesgo de bloqueo

### Posibles mejoras futuras

- Modo API headless sin navegador gráfico (usando `playwright API` puro)
- Integración con ofertas de portales externos (Indeed, LinkedIn, etc.)
- Estadísticas avanzadas por palabra clave/provincia
- API pública con token de acceso para control remoto
- Filtrado por fecha de publicación de la oferta
- Soporte multihilo para múltiples sesiones concurrentes (bajo demanda)

## Flujo de trabajo resumido (para desarrolladores)

```
python -m empleobot run
   │
   ▼
config.py carga config.json + validación
   │
   ▼
logging_setup.py configura logger
   │
   ▼
paths.py asegura data/ y diagnostics/
   │
   ▼
auth.py verifica/islogged, restaura sesión si existe
   │
   ▼
Si no hay sesión → login manual o con credenciales guardadas
   │
   ▼
Navigador Chromium, goto /empleo/, accept cookies
   │
   ▼
Si no autenticado → fill login form, press Enter, wait islogged
   │
   ▼
Guardar sesión (storage_state + sessionStorage snapshot)
   │
   ▼
Bucle por páginas (max_paginas):
   │   │
   ├──▶ go_to_search(url) → wait results
   │   │
   ├──▶ collect_offers() → lista Offer únicas
   │   │
   ├──▶ for each offer:
   │   │   │
   │   ├──▶ open_offer() → verify detail loaded
   │   │   │
   │   ├──▶ is_already_applied() → si sí → ya_inscrita
   │   │   │
   │   ├──▶ inscribe → click #btn_inscribe
   │   │   │
   │   ├──▶ modal visible? → sì → fill questionnaire
   │   │   │       ├──▶ answers 1-3 (select)
   │   │   │       ├──▶ answer 4 (textarea)
   │   │   │       ├──▶ profile select
   │   │   │       ├──▶ cover letter fill
   │   │   │       └──▶ CV upload (opcional)
   │   │   │
   │   ├──▶ click Accept (step 2)
   │   │   │
   │   ├──▶ wait verification → recargar oferta
   │   │   │
   │   ├──▶ is_already_applied() → Applied / Failed / Skipped
   │   │   │
   │   └──▶ human_pause()
   │   │
   └──▶ human_pause() between pages
   │
▼
Guarda sesión, cierra navegador, actualiza status.json y log
```

---

## Resumen rápido para usuarios

| Acción | Comando | Observación |
|--------|---------|-------------|
| Primera instalación | `python3 setup.py` | Instala dep + descarga Chromium |
| Configurar y lanzar | `python3 server.py` → abrir http://localhost:5000 | Panel web |
| Login rápido (sesión guardada) | `python3 bot.py login` | Guarda auth.json |
| Ejecutar sesión | `python3 empleobot run` o botón ▶ en panel | Procesa ofertas |
| Modo simulación (sin enviar) | `python3 empleobot run --dry-run` | Rellena formularios |
| Diagnóstico visual | `python3 empleobot diagnose` | Capturas y reportes |
| Ver historial | Panel web → 📋 Historial o `candidaturas.json` | |
| Detener bot | Panel → ⏹ o `Ctrl+C` | Limpio |
| Desinstalar | `python3 uninstall.py` | Elimina entorno |
| Exportar CSV | `python3 empleobot export --output mihistorial.csv` | |
| Reiniciar config | `python3 bot.py --reset-config` | Fábrica |
| Reiniciar con credenciales | `python3 bot.py --reset-config --keep-credentials` | Conserva usuario/pass |

--- 

*Desarrollado con ❤️ usando [Playwright](https://playwright.dev/python/) y [Flask](https://flask.palletsprojects.com/).*