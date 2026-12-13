[English](README.md) · [Русский](README.ru.md) · **Español** · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [Українська](README.uk.md) · [O‘zbekcha](README.uz.md) · [简体中文](README.zh.md) · [日本語](README.ja.md)

# DiskLens

Muestra qué llena tu unidad, explica con palabras sencillas qué es cada cosa y te ayuda a liberar espacio. Para Windows 10/11 (x64), en 11 idiomas.

![DiskLens](docs/screenshot.en.png)

## Instalación

1. Descarga `DiskLens-Setup-<version>.exe` desde la página de [Releases](https://github.com/Fazilbek-dev/DiskLens/releases/latest) y ejecútalo.
2. Si Windows muestra «Windows protegió su PC», pulsa «Más información» y después «Ejecutar de todas formas». Ocurre porque el instalador no tiene firma digital.

No se necesitan permisos de administrador. Para desinstalar la aplicación: Configuración de Windows → «Aplicaciones» → «DiskLens».

## Qué puede hacer

- **Qué ocupa espacio**: una lista clara en lugar de un laberinto de carpetas: qué es cada elemento y si se puede eliminar.
- **Liberar espacio**: un plan que calcula cuánto espacio recuperarás. Las cachés seguras se pueden limpiar de una vez.
- **Mover**: mueve una carpeta a otra unidad y deja un vínculo en su lugar, para que los programas sigan funcionando. Un botón la devuelve a su sitio.
- **Novedades** e **Historial**: archivos nuevos de los últimos 7 y 30 días, y lo que ha crecido entre un análisis y otro.
- **Carpetas**, **Archivos grandes** y **Memoria (RAM)**.
- **Icono junto al reloj**: el botón Cerrar oculta ahí la ventana y el programa sigue funcionando. Pasa el ratón por encima para ver el espacio libre y haz clic para abrir la ventana. Para salir, haz clic derecho en el icono → «Salir». Si prefieres que el botón Cerrar cierre el programa, desmarca «El botón Cerrar minimiza al área de notificación».

Puedes analizar una unidad entera o una sola carpeta.

## Seguridad

- No se elimina nada sin tu confirmación, y siempre ves antes la lista completa.
- La aplicación se niega a eliminar o mover archivos de Windows, programas instalados, toda tu carpeta de usuario y claves de inicio de sesión.
- Si la Papelera de reciclaje está desactivada para una unidad, la aplicación lo avisa en lugar de prometer que los archivos se podrán restaurar.
- En las cachés solo se elimina el contenido. Los archivos en uso y los archivos temporales de menos de un día se conservan.
- Al mover, el original se elimina solo después de copiar todos los archivos y compararlos byte a byte. Si algo sale mal, todo vuelve a donde estaba.
- La aplicación solo se conecta a internet cuando pulsas «Buscar actualizaciones» o una vez al día si activas la búsqueda automática (desactivada de forma predeterminada), y solo a GitHub. Cada actualización se comprueba con una firma digital antes de instalarse. Los ajustes, el historial de análisis y el registro de movimientos se guardan en `%USERPROFILE%\.disklens`.

Las sugerencias proceden de una lista integrada de carpetas conocidas. Lee la explicación antes de eliminar nada: tú decides.

## Ejecutar desde el código fuente

Necesitas Python 3.12 o superior, sin más bibliotecas. Ejecuta `app.pyw`.

- Pruebas: `python -m unittest`
- Aplicación e instalador: `powershell -File build.ps1` (requiere PyInstaller e Inno Setup 6)

| Archivo | Qué contiene |
|---|---|
| `app.pyw` | la ventana |
| `core.py` | análisis, plan, historial, memoria |
| `rules.py` | la lista de carpetas conocidas: qué son y qué hacer con ellas |
| `remove.py` | eliminación, con protección contra errores |
| `relocate.py` | mover carpetas a otra unidad |
| `tray.py` | el icono junto al reloj, una sola copia en ejecución |
| `i18n.py`, `lang/` | idiomas |

Autor: Fazilbek (Fazilbek-dev).
