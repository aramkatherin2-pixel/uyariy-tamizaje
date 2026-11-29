"""Pruebas de la calibración biológica de audífonos (Paso 10)."""
from uyariy.audio.calibracion import Calibracion
from uyariy.audio.calibracion_bio import FRECUENCIAS_CAL, MuestrasCalibracion, mediana
from uyariy.clinica.clasificacion import Umbral


def _umbrales(valor_d, valor_i=None, nr=()):
    valor_i = valor_d if valor_i is None else valor_i
    return {"D": {f: Umbral(db=valor_d, nr=("D", f) in nr) for f in FRECUENCIAS_CAL},
            "I": {f: Umbral(db=valor_i, nr=("I", f) in nr) for f in FRECUENCIAS_CAL}}


def test_mediana():
    assert mediana([5, 1, 3]) == 3
    assert mediana([0, 10]) == 5
    assert mediana([]) is None


def test_un_voluntario_con_umbral_10_corrige_10(tmp_path):
    cal = Calibracion()
    ref_antes = cal.referencia(1000, "D")
    m = MuestrasCalibracion(str(tmp_path / "v.json"))
    m.agregar("Rubén", 24, _umbrales(10), cal)
    corr = m.aplicar(cal)
    assert corr["D"][1000] == 10
    assert abs(cal.referencia(1000, "D") - (ref_antes + 10)) < 1e-9
    # con la calibración nueva, el voluntario queda en 0 dB HL
    assert m.umbral_hl(m.muestras[0], "D", 1000, cal) == 0


def test_se_usa_la_mediana_por_oido(tmp_path):
    cal = Calibracion()
    m = MuestrasCalibracion(str(tmp_path / "v.json"))
    for d, i in [(0, 20), (10, 25), (40, 30)]:        # el 40 es un caso raro: la mediana lo ignora
        m.agregar("v", 25, _umbrales(d, i), cal)
    corr = m.correcciones(cal)
    assert corr["D"][2000] == 10
    assert corr["I"][2000] == 25


def test_muestras_de_distintas_calibraciones_se_pueden_juntar(tmp_path):
    cal = Calibracion()
    m = MuestrasCalibracion(str(tmp_path / "v.json"))
    m.agregar("a", 20, _umbrales(10), cal)            # medido sin calibrar
    m.aplicar(cal)                                     # ahora la referencia subió 10 dB
    m.agregar("b", 22, _umbrales(0), cal)             # mismo oído real: ahora da 0 dB HL
    corr = m.correcciones(cal)
    assert corr["D"][1000] == 0                        # ambas muestras coinciden en dBFS absolutos


def test_sin_respuesta_no_se_usa(tmp_path):
    cal = Calibracion()
    m = MuestrasCalibracion(str(tmp_path / "v.json"))
    m.agregar("a", 20, _umbrales(5, nr={("D", 8000)}), cal)
    assert "8000" not in m.muestras[0]["dbfs"]["D"]
    assert 8000 not in m.correcciones(cal)["D"]


def test_frecuencias_no_medidas_se_interpolan(tmp_path):
    cal = Calibracion()
    ref125, ref750 = cal.referencia(125, "D"), cal.referencia(750, "D")
    m = MuestrasCalibracion(str(tmp_path / "v.json"))
    u = _umbrales(0)
    u["D"][500] = Umbral(db=10)
    u["D"][1000] = Umbral(db=20)
    u["D"][250] = Umbral(db=6)
    m.agregar("a", 20, u, cal)
    m.aplicar(cal)
    assert abs(cal.referencia(125, "D") - (ref125 + 6)) < 1e-9          # extremo: igual que 250 Hz
    assert 10 < cal.referencia(750, "D") - ref750 < 20                    # entre 500 y 1000 Hz


def test_se_guarda_y_se_borra(tmp_path):
    ruta = str(tmp_path / "v.json")
    cal = Calibracion()
    m = MuestrasCalibracion(ruta)
    mu = m.agregar("Rubén", 24, _umbrales(5), cal, confiable=False)
    otra = MuestrasCalibracion(ruta)
    assert len(otra.muestras) == 1 and otra.muestras[0]["confiable"] is False
    otra.eliminar(mu["id"])
    assert MuestrasCalibracion(ruta).muestras == []


def test_calibracion_aplicada_queda_marcada(tmp_path):
    cal = Calibracion()
    m = MuestrasCalibracion(str(tmp_path / "v.json"))
    m.agregar("a", 20, _umbrales(3), cal)
    m.aplicar(cal, fecha="2026-11-29 13:30")
    assert cal.metodo == "biologica"
    assert cal.nombre == "Calibración biológica (1 voluntario)"
    cal.guardar(str(tmp_path / "c.json"))
    assert Calibracion.cargar(str(tmp_path / "c.json")).metodo == "biologica"
