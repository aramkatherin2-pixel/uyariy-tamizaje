"""Crea uyariy_apk.zip con rutas compatibles con Linux (para compilar el APK en Colab)."""
import os
import zipfile

INCLUIR = ["main.py", "buildozer.spec", "uyariy"]
IGNORAR = {"__pycache__", ".pytest_cache"}

with zipfile.ZipFile("uyariy_apk.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for item in INCLUIR:
        if os.path.isfile(item):
            z.write(item, item)
            print("  +", item)
            continue
        for carpeta, subcarpetas, archivos in os.walk(item):
            subcarpetas[:] = [s for s in subcarpetas if s not in IGNORAR]
            for a in archivos:
                if a.endswith(".pyc"):
                    continue
                ruta = os.path.join(carpeta, a)
                nombre = ruta.replace(os.sep, "/")      # barras "/" para Linux
                z.write(ruta, nombre)
                print("  +", nombre)
print("Listo: uyariy_apk.zip creado")