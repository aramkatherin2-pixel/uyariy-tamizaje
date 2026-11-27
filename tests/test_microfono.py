"""Pruebas del micrófono con una fuente simulada (no necesita micrófono real)."""
import time

import numpy as np
import pytest

from uyariy.audio import microfono as M
from uyariy.audio import ruido as R


def tono_1khz(amp):
    def gen(n):
        t = np.arange(n) / R.FS_MIC
        return amp * np.sin(2 * np.pi * 1000 * t)
    return gen


def esperar(mic, seg=3.0):
    limite = time.time() + seg
    while mic.activo and time.time() < limite:
        time.sleep(0.02)


def test_mide_el_nivel_de_un_tono_simulado():
    mic = M.Microfono(M._FuenteSimulada(tono_1khz(0.01)), correccion=120)   # -40 dBFS + 120 = 80 dB(A)
    assert mic.iniciar(duracion=0.3)
    esperar(mic)
    assert len(mic.niveles) >= 2
    r = mic.resultado()
    assert r["leq"] == pytest.approx(80.0, abs=0.3)
    assert r["estado"] == "rojo"
    assert r["calibrado"] is False and r["fuente"] == "simulada"


def test_sala_silenciosa_da_verde():
    mic = M.Microfono(M._FuenteSimulada(tono_1khz(0.0001)), correccion=120)  # 40 dB(A)
    mic.iniciar(duracion=0.2)
    esperar(mic)
    assert mic.resultado()["estado"] == "verde"


def test_detener_corta_la_medicion():
    mic = M.Microfono(M._FuenteSimulada(tono_1khz(0.01)))
    mic.iniciar()                     # sin duración: mide hasta que se detenga
    time.sleep(0.1)
    mic.detener()
    assert not mic.activo


def test_si_no_hay_microfono_informa_el_error():
    class Rota:
        nombre = "rota"

        def abrir(self, fs, n):
            raise OSError("no hay dispositivo de entrada")

    mic = M.Microfono(Rota())
    assert mic.iniciar() is False
    assert "no hay dispositivo" in mic.error
    assert mic.resultado()["estado"] == "sin_dato"
