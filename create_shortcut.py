"""
Crea un acceso directo de fotoaPDF en el Escritorio del usuario.
"""
import os
import sys

def create_shortcut():
    try:
        import winshell
    except ImportError:
        # Instalar winshell si no está disponible
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "winshell", "pywin32"], check=True)
        import winshell

    import win32com.client

    desktop = winshell.desktop()
    shortcut_path = os.path.join(desktop, "fotoaPDF.lnk")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    target = os.path.join(script_dir, "dist", "fotoaPDF", "fotoaPDF.exe")

    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(shortcut_path)
    shortcut.TargetPath = target
    shortcut.WorkingDirectory = os.path.dirname(target)
    shortcut.Description = "fotoaPDF — Escanea hojas y convierte a PDF"
    shortcut.save()

    print(f"Acceso directo creado en: {shortcut_path}")

if __name__ == "__main__":
    create_shortcut()
