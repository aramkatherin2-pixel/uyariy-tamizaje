"""Pruebas de la medición de ruido ambiental (Paso 9)."""
import numpy as np
import pytest

from uyariy.audio import ruido as R


def seno(f, amp, seg=1.0, fs=R.FS_MIC):
    t = np.arange(int(seg * fs)) / fs
    return amp * np.sin(2 * np.pi * f * t)


def test_seno_escala_completa_es_0_dbfs():
    assert R.nivel_dbfs(seno(1000, 1.0)) == pytest.approx(0.0, abs=0.05)


def test_silencio_da_el_piso():
    assert R.nivel_dbfs(np.zeros(1000)) == R.PISO_DB


@pytest.mark.parametrize("f, esperado", [(1000, 0.0), (100, -19.1), (125, -16.1), (4000, 1.0), (8000, -1.1)])
def test_ponderacion_a_valores_de_la_norma(f, esperado):
    assert float(R.ponderacion_a(f)) == pytest.approx(esperado, abs=0.2)


def test_nivel_dba_a_1khz_no_cambia_el_nivel():
    x = seno(1000, 0.01)                       # -40 dBFS de pico = -40 dBFS en escala completa
    assert R.nivel_dba(x, correccion=0) == pytest.approx(-40.0, abs=0.2)
    assert R.nivel_dba(x, correccion=120) == pytest.approx(80.0, abs=0.2)


def test_graves_pesan_menos_en_dba():
    agudo = R.nivel_dba(seno(1000, 0.01), correccion=0)
    grave = R.nivel_dba(seno(100, 0.01), correccion=0)
    assert agudo - grave == pytest.approx(19.1, abs=0.3)


def test_resumen_leq_es_promedio_energetico():
    r = R.resumen([40, 60])
    assert r["leq"] == pytest.approx(57.0, abs=0.1)
    assert (r["lmax"], r["lmin"], r["bloques"]) == (60, 40, 2)
    assert R.resumen([])["leq"] is None


@pytest.mark.parametrize("leq, estado", [(42, "verde"), (50, "verde"), (55, "ambar"), (60, "ambar"),
                                         (65, "rojo"), (None, "sin_dato")])
def test_semaforo(leq, estado):
    assert R.evaluar(leq)["estado"] == estado


def test_ajuste_del_microfono(tmp_path):
    ruta = str(tmp_path / "microfono.json")
    assert R.cargar_ajuste(ruta) == (R.CORRECCION_MIC_DB, False)       # sin archivo: valor típico
    R.guardar_ajuste(ruta, 112.4)
    assert R.cargar_ajuste(ruta) == (112.4, True)


def test_nueva_correccion_con_sonometro():
    # la app marcó 72 dB(A) y el sonómetro 45 dB(A): la corrección baja 27 dB
    assert R.nueva_correccion(120.0, 72.0, 45.0) == 93.0


def test_texto_informe():
    amb = {"leq": 46.23, "lmax": 52.0, "estado": "verde", "calibrado": False}
    t = R.texto_informe(amb)
    assert "46.2 dB(A)" in t and "adecuado" in t and "sin calibrar" in t
    assert R.texto_informe(None) == "Ruido ambiental: no se midió."
