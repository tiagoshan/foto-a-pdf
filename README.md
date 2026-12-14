# fotoaPDF

Aplicación de escritorio ligera para escanear fotos de hojas de papel: recorta el documento automáticamente (detección de bordes + corrección de perspectiva), mejora la imagen y la exporta a **PDF** o a **SVG** vectorizado.

![Captura de fotoaPDF](docs/screenshot.png)

## Características

- Detección automática de bordes del documento y corrección de perspectiva
- Ajuste manual de las esquinas
- Mejora de imagen para documentos
- Exportación a PDF (`img2pdf`) o SVG vectorizado (`vtracer`) con presets
- Arrastrar y soltar archivos (`tkinterdnd2`)

## Requisitos

- Windows
- Python 3.10 o superior

## Instalación y uso

```bash
pip install -r requirements.txt
python main.py
```

En Windows también puedes ejecutar `fotoaPDF.bat`.

## Crear el ejecutable

```bash
pip install pyinstaller
build.bat
```

El resultado queda en `dist\fotoaPDF\fotoaPDF.exe`. Para usar un Python concreto: `set PYTHON=C:\ruta\a\python.exe` antes de ejecutar `build.bat`.

## Estructura

| Archivo | Descripción |
|---|---|
| `main.py` | Interfaz (CustomTkinter) |
| `processor.py` | Detección de bordes, transformación de perspectiva y mejora |
| `pdf_maker.py` | Exportación a PDF |
| `vectorizer.py` | Exportación a SVG |

## Licencia

[MIT](LICENSE)
