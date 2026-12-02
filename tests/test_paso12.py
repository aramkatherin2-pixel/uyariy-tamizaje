"""
Pruebas del Paso 12 (python -m pytest -v):
  1. Una prueba poco confiable ya no puede salir como PASA o CONTROL: sale REPETIR.
  2. Un REFERIR se mantiene aunque la prueba sea poco confiable (es lo más seguro).
  3. El informe PDF muestra REPETIR y dice cuando el ruido ambiental no se midió.
"""
import re
import zlib

from uyariy.clinica import interpretacion as I
from uyariy.clinica.clasificacion import Umbral, evaluar
from uyariy.informe.reporte import generar_informe


def audiograma(*valores):
    """valores para 500, 1000, 2000, 4000 Hz."""
    return {f: Umbral(v) for f, v in zip((500, 1000, 2000, 4000), valores)}


NORMAL = audiograma(20, 20, 20, 10)          # como el caso de Alejandro (01/12/2026)
LEVE = audiograma(25, 30, 30, 25)
PERDIDA = audiograma(40, 45, 50, 60)
POCO_CONFIABLE = {"confiable": False, "mensajes": ["Tocó el botón 7 veces sin estímulo"]}
PACIENTE = {"nombres": "Prueba", "ap_paterno": "Paso", "ap_materno": "Doce", "ci": "1234567", "ci_ext": "LP",
            "edad": 18, "sexo": "M"}


def textos_pdf(ruta):
    datos = open(ruta, "rb").read()
    t = b""
    for bloque in re.findall(rb"stream\n(.*?)\nendstream", datos, re.S):
        try:
            t += zlib.decompress(bloque)
        except zlib.error:
            pass
    return t


def test_confiable_no_cambia_nada():
    assert evaluar(NORMAL, NORMAL, edad=18)["veredicto"] == "PASA"
    assert evaluar(NORMAL, NORMAL, edad=18, confiable=True)["veredicto"] == "PASA"


def test_pasa_poco_confiable_es_repetir():
    r = evaluar(NORMAL, NORMAL, edad=18, confiable=False)
    assert r["veredicto"] == "REPETIR"
    assert "poco confiables" in r["motivos"][0]


def test_control_poco_confiable_es_repetir():
    assert evaluar(LEVE, NORMAL, edad=40, confiable=False)["veredicto"] == "REPETIR"


def test_referir_se_mantiene_aunque_sea_poco_confiable():
    r = evaluar(PERDIDA, NORMAL, edad=40, confiable=False)
    assert r["veredicto"] == "REFERIR"
    assert "Respuestas poco confiables" in r["motivos"]


def test_es_confiable():
    assert I.es_confiable(None)                                   # modo manual: no hay fiabilidad
    assert I.es_confiable({"confiable": True, "mensajes": []})
    assert not I.es_confiable(POCO_CONFIABLE)


def test_recomendacion_de_repetir():
    r = I.interpretar(NORMAL, NORMAL, 18, (), confiable=False)
    assert r["evaluacion"]["veredicto"] == "REPETIR"
    assert any("repetirla" in x for x in r["recomendaciones"])


def test_informe_dice_repetir_y_ruido_no_medido(tmp_path):
    ruta, _ = generar_informe(str(tmp_path / "repetir.pdf"), PACIENTE, "UY-2026-000099",
                              {"D": NORMAL, "I": NORMAL}, {"fiabilidad": POCO_CONFIABLE})
    t = textos_pdf(ruta)
    assert b"RESULTADO: REPETIR" in t
    assert "Ruido ambiental: no se midió.".encode("cp1252") in t
