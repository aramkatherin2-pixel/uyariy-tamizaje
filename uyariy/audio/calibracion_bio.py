"""
Calibración biológica de los audífonos (Paso 10).

Idea: personas jóvenes (18-30 años) sin problemas de oído deberían tener su umbral
cerca de 0 dB HL en todas las frecuencias (ISO 389 / ISO 8253-1). Si con la
calibración actual la mediana de sus umbrales sale, por ejemplo, +8 dB HL, los tonos
eran 8 dB más débiles de lo debido y hay que corregir.

Cada muestra se guarda en dBFS ABSOLUTOS (nivel digital al que el voluntario oyó el
tono = referencia de la calibración usada + umbral en dB HL). Así las muestras de
distintos días se pueden juntar aunque entre medio la calibración haya cambiado:

    nueva referencia (0 dB HL) = mediana de los dBFS de umbral de los voluntarios

Las frecuencias que no se miden (125, 750, 1500 Hz) se corrigen interpolando la
corrección de sus vecinas en escala logarítmica.
"""
import json
import math
import os
import uuid
from datetime import datetime

from .calibracion import OIDOS, Calibracion
from .generador import FRECUENCIAS_ESTANDAR

FRECUENCIAS_CAL = [250, 500, 1000, 2000, 3000, 4000, 6000, 8000]   # protocolo completo
MINIMO_CAL = -40            # en calibración se busca más abajo de -10 dB HL (los audífonos pueden ser más fuertes)
MIN_RECOMENDADO = 5         # voluntarios mínimos recomendados
IDEAL = 10


def mediana(valores):
    v = sorted(valores)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


class MuestrasCalibracion:
    """Lista de voluntarios medidos, guardada en un archivo JSON."""

    def __init__(self, ruta):
        self.ruta = ruta
        self.muestras = []
        if os.path.exists(ruta):
            try:
                with open(ruta, encoding="utf-8") as fh:
                    self.muestras = json.load(fh).get("muestras", [])
            except (ValueError, OSError):
                self.muestras = []

    # ------------------------------------------------------------------ datos
    def guardar(self):
        os.makedirs(os.path.dirname(self.ruta) or ".", exist_ok=True)
        with open(self.ruta, "w", encoding="utf-8") as fh:
            json.dump({"muestras": self.muestras}, fh, indent=2, ensure_ascii=False)

    def agregar(self, nombre, edad, umbrales, calibracion, confiable=True, fecha=None):
        """
        umbrales = {"D": {f: Umbral}, "I": {...}} medidos con 'calibracion'.
        Se guardan en dBFS absolutos. Las frecuencias sin respuesta (nr) no se usan.
        """
        dbfs, en_minimo = {o: {} for o in OIDOS}, []
        for o in OIDOS:
            for f, u in umbrales.get(o, {}).items():
                if getattr(u, "nr", False):
                    continue
                f = int(f)
                dbfs[o][str(f)] = round(calibracion.referencia(f, o) + float(u.db), 2)
                if u.db <= MINIMO_CAL:
                    en_minimo.append(f"{o}{f}")
        muestra = {"id": uuid.uuid4().hex[:8], "nombre": nombre.strip() or "Voluntario", "edad": edad,
                   "fecha": fecha or datetime.now().strftime("%Y-%m-%d %H:%M"), "confiable": bool(confiable),
                   "dbfs": dbfs, "en_minimo": en_minimo}
        self.muestras.append(muestra)
        self.guardar()
        return muestra

    def eliminar(self, id_muestra):
        self.muestras = [m for m in self.muestras if m["id"] != id_muestra]
        self.guardar()

    # ------------------------------------------------------------------ cálculo
    @staticmethod
    def umbral_hl(muestra, oido, f, calibracion):
        """Umbral de la muestra en dB HL según la calibración indicada (None si no se midió)."""
        v = muestra["dbfs"].get(oido, {}).get(str(f))
        return None if v is None else round(v - calibracion.referencia(f, oido), 1)

    def medianas_dbfs(self):
        """{oído: {f: (mediana_dbfs, n)}} con todas las muestras."""
        res = {o: {} for o in OIDOS}
        for o in OIDOS:
            for f in FRECUENCIAS_CAL:
                vals = [m["dbfs"][o][str(f)] for m in self.muestras if str(f) in m["dbfs"].get(o, {})]
                if vals:
                    res[o][f] = (mediana(vals), len(vals))
        return res

    def correcciones(self, calibracion):
        """
        Corrección (dB) que se sumaría a la referencia actual en cada frecuencia medida:
        es la mediana de los umbrales de los voluntarios en dB HL con la calibración actual.
        """
        return {o: {f: round(md - calibracion.referencia(f, o), 1) for f, (md, _) in por_f.items()}
                for o, por_f in self.medianas_dbfs().items()}

    def aplicar(self, calibracion, fecha=None):
        """Cambia la calibración para que la mediana de los voluntarios quede en 0 dB HL."""
        corr = self.correcciones(calibracion)
        for o in OIDOS:
            if not corr[o]:
                continue
            for f in FRECUENCIAS_ESTANDAR:
                calibracion.ref_dbfs[o][f] += _interpolar(corr[o], f)
        calibracion.metodo = "biologica"
        calibracion.nombre = f"Calibración biológica ({len(self.muestras)} voluntario"\
                             f"{'' if len(self.muestras) == 1 else 's'})"
        calibracion.fecha = fecha or datetime.now().strftime("%Y-%m-%d %H:%M")
        return corr


def _interpolar(tabla, f):
    """Valor de 'tabla' {f: v} en la frecuencia f, interpolado en log(f); extremos constantes."""
    if f in tabla:
        return tabla[f]
    fs = sorted(tabla)
    if f <= fs[0]:
        return tabla[fs[0]]
    if f >= fs[-1]:
        return tabla[fs[-1]]
    for a, b in zip(fs, fs[1:]):
        if a <= f <= b:
            w = (math.log(f) - math.log(a)) / (math.log(b) - math.log(a))
            return tabla[a] + w * (tabla[b] - tabla[a])


def calibracion_inicial():
    """Valores de fábrica (sin calibrar)."""
    return Calibracion()
