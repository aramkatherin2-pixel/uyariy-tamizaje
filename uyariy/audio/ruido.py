"""
Medición del ruido ambiental con el micrófono (Paso 9).

Lógica pura (sin Kivy ni micrófono) para poder probarla con pytest:
  - nivel_dbfs():   nivel eficaz de un bloque de muestras, en dBFS.
  - ponderacion_a(): curva de ponderación A (IEC 61672-1).
  - nivel_dba():    nivel aproximado del ambiente en dB(A).
  - resumen():      Leq, máximo y mínimo de toda la medición.
  - evaluar():      semáforo verde / ámbar / rojo para el tamizaje.

La corrección del micrófono (dBFS -> dB SPL) es un valor típico de tabletas.
Mientras no se ajuste con un sonómetro (tarea de calibración), el nivel es
solo orientativo y la pantalla lo muestra como "sin calibrar".
"""
import json
import os

import numpy as np

FS_MIC = 44100
CORRECCION_MIC_DB = 120.0      # dB SPL que corresponden a 0 dBFS (valor típico, ajustar con sonómetro)
PISO_DB = -120.0               # nivel que se informa ante silencio digital

# Límites del semáforo en dB(A). Con audífonos de diadema cerrados y tamizaje a 20 dB HL,
# una sala de 40 a 50 dB(A) es aceptable (Capítulo III, cálculo con ANSI/ASA S3.1).
LIMITE_VERDE = 50.0
LIMITE_AMBAR = 60.0


def nivel_dbfs(muestras):
    """Nivel eficaz en dBFS. Un seno de amplitud 1.0 (escala completa) da 0 dBFS."""
    x = np.asarray(muestras, dtype=np.float64)
    if x.size == 0:
        return PISO_DB
    rms = np.sqrt(np.mean((x - x.mean()) ** 2))
    if rms <= 0:
        return PISO_DB
    return max(PISO_DB, 20 * np.log10(rms * np.sqrt(2)))


def ponderacion_a(f):
    """Ganancia de la ponderación A en dB para la(s) frecuencia(s) f en Hz."""
    f = np.asarray(f, dtype=np.float64)
    f2 = f ** 2
    ra = (12194.0 ** 2 * f2 ** 2) / (
        (f2 + 20.6 ** 2) * np.sqrt((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2)) * (f2 + 12194.0 ** 2))
    with np.errstate(divide="ignore"):
        return 20 * np.log10(ra) + 2.0


def nivel_dba(muestras, fs=FS_MIC, correccion=CORRECCION_MIC_DB):
    """Nivel del bloque en dB(A): filtra con la ponderación A y suma la corrección del micrófono."""
    x = np.asarray(muestras, dtype=np.float64)
    if x.size < 2:
        return PISO_DB + correccion
    x = x - x.mean()
    espectro = np.fft.rfft(x)
    f = np.fft.rfftfreq(x.size, 1.0 / fs)
    ganancia = np.zeros_like(f)
    validas = f >= 10
    ganancia[validas] = 10 ** (ponderacion_a(f[validas]) / 20)
    y = np.fft.irfft(espectro * ganancia, n=x.size)
    return round(float(nivel_dbfs(y) + correccion), 1)


def resumen(niveles):
    """Leq (promedio energético), máximo y mínimo de los niveles por bloque."""
    n = np.asarray([v for v in niveles if v is not None], dtype=np.float64)
    if n.size == 0:
        return {"leq": None, "lmax": None, "lmin": None, "bloques": 0}
    leq = 10 * np.log10(np.mean(10 ** (n / 10)))
    return {"leq": round(float(leq), 1), "lmax": round(float(n.max()), 1),
            "lmin": round(float(n.min()), 1), "bloques": int(n.size)}


def evaluar(leq):
    """Semáforo para decidir si la sala sirve para el tamizaje."""
    if leq is None:
        return {"estado": "sin_dato", "mensaje": "No se pudo medir el ruido."}
    if leq <= LIMITE_VERDE:
        return {"estado": "verde", "mensaje": "Ambiente adecuado para el tamizaje."}
    if leq <= LIMITE_AMBAR:
        return {"estado": "ambar",
                "mensaje": "Ambiente aceptable con cuidado: cierre puertas y ventanas y "
                           "repita la frecuencia si la respuesta es dudosa."}
    return {"estado": "rojo",
            "mensaje": "Demasiado ruido: busque un lugar más silencioso antes de la prueba."}


# ------------------------------------------------------------ ajuste del micrófono
def cargar_ajuste(ruta):
    """Lee la corrección del micrófono de este equipo (microfono.json). Si no existe, usa el valor típico."""
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
        return float(d["correccion"]), bool(d.get("calibrado", False))
    except (OSError, ValueError, KeyError, TypeError):
        return CORRECCION_MIC_DB, False


def guardar_ajuste(ruta, correccion, calibrado=True):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump({"correccion": round(float(correccion), 1), "calibrado": bool(calibrado)}, f)


def nueva_correccion(correccion_actual, leq_app, lectura_sonometro):
    """Si la app midió leq_app y el sonómetro, en el mismo lugar y momento, marcó lectura_sonometro,
    la corrección se desplaza en la diferencia."""
    return round(correccion_actual + (lectura_sonometro - leq_app), 1)


def texto_informe(amb):
    """Una línea para el informe PDF y la pantalla de resultados."""
    if not amb or amb.get("leq") is None:
        return "Ruido ambiental: no se midió."
    nombre = {"verde": "adecuado", "ambar": "aceptable con cuidado", "rojo": "ruidoso"}.get(amb.get("estado"), "")
    cal = "" if amb.get("calibrado") else " (micrófono sin calibrar, valor aproximado)"
    return (f"Ruido ambiental: Leq {amb['leq']:.1f} dB(A), máximo {amb['lmax']:.1f} dB(A) - {nombre}{cal}.")


__all__ = ["nivel_dbfs", "ponderacion_a", "nivel_dba", "resumen", "evaluar",
           "cargar_ajuste", "guardar_ajuste",
           "nueva_correccion", "texto_informe", "FS_MIC", "CORRECCION_MIC_DB", "LIMITE_VERDE", "LIMITE_AMBAR"]
