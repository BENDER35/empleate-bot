# Guía didáctica: 🤖 EmpleoBot — Automatizador de candidaturas para Empleate (SEPE)

[Español](README.md) · [English](README_EN.md) · [Bable/Asturianu](README_AST.md) · [Guía ES](GUIA_DIDACTICA.md) · [Guía EN](GUIA_DIDACTICA_EN.md) · [Guía AST](GUIA_DIDACTICA_AST.md)

## Objetivo

Aprender a usar `bot.py` paso a paso, entender qué hace cada opción y saber comprobar el resultado.

## Antes de empezar

Herramienta personal de automatización que se inscribe automáticamente en ofertas de empleo del portal empleate.gob.es, con panel de control web incluido.

## Paso 1. Preparar el entorno

```bash
git clone https://github.com/BENDER35/empleate-bo.git
cd empleate-bo
chmod +x bot.py
```

## Paso 2. Probar sin efectos

Ejecuta primero el modo de ayuda o simulación (si existe) y lee la salida:

```bash
./bot.py --help
```

## Paso 3. Ejecutar un caso real

```bash
git clone <url-del-repo> empleobot
cd empleobot
cd scr_empl_cand_dir
python3 setup.py
```

## Paso 4. Verificar

- Revisa los archivos generados y la salida por terminal.
- Comprueba que no se han modificado archivos inesperados con `git status`.
- Si algo falla, vuelve a ejecutar con `--help` y revisa los requisitos.

## Ejercicios propuestos

1. Ejecuta el script con cada opción principal y anota la diferencia.
2. Cambia un parámetro y explica cómo cambia el resultado.
3. Restaura el estado inicial con `git checkout -- .`.

## Solución de problemas

| Síntoma | Acción |
|---|---|
| `Permission denied` | `chmod +x bot.py` |
| Falta un módulo de Python | `python3 -m pip install <módulo>` |
| El espejo no sincroniza | Comprueba los secretos `GITLAB_TOKEN` / `GH_TOKEN` |

## Glosario

- **script**: archivo con instrucciones para automatizar una tarea.
- **espejo**: copia idéntica del repositorio en otra plataforma.
- **dry-run**: simulación que no modifica nada.

Para más contexto: Herramienta personal de automatización que se inscribe automáticamente en ofertas de empleo del portal empleate.gob.es, con panel de control web incluido..
