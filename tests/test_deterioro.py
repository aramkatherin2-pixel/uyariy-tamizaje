"""Pruebas de la prueba de deterioro tonal (python -m pytest -v)."""
from uyariy.clinica.deterioro import DURACION, DeterioroTonal, texto_resultado


def oir(prueba, segundos):
    for _ in range(segundos):
        prueba.avanzar(1, True)


def test_oido_normal_oye_60_segundos_al_primer_intento():
    p = DeterioroTonal(umbral=20)
    oir(p, DURACION)
    assert p.terminado and p.deterioro == 0 and p.interpretacion() == "Normal"


def test_cada_vez_que_deja_de_oir_sube_5_db_y_el_reloj_vuelve_a_cero():
    p = DeterioroTonal(umbral=20)
    oir(p, 20)
    p.avanzar(1, False)
    assert p.nivel == 25 and p.segundos == 0 and not p.terminado
    oir(p, 59)
    assert not p.terminado
    oir(p, 1)
    assert p.terminado and p.deterioro == 5


def test_se_detiene_a_30_db_sobre_el_umbral():
    p = DeterioroTonal(umbral=10)
    for _ in range(10):
        oir(p, 5)
        p.avanzar(1, False)
    assert p.terminado and p.deterioro == 30
    assert p.interpretacion().startswith("Marcado")


def test_respeta_el_limite_del_equipo():
    p = DeterioroTonal(umbral=60, nivel_maximo=70)
    for _ in range(5):
        p.avanzar(1, False)
    assert p.terminado and p.nivel == 70


def test_texto_para_el_informe():
    p = DeterioroTonal(umbral=20)
    for _ in range(3):
        oir(p, 10)
        p.avanzar(1, False)
    oir(p, DURACION)
    r = p.a_dict("D", 1000)
    assert texto_resultado(r) == "Deterioro tonal OD 1000 Hz: 15 dB (Leve)"


def test_el_informe_pdf_incluye_el_deterioro(tmp_path):
    import re
    import zlib
    from uyariy.clinica.clasificacion import Umbral
    from uyariy.informe.reporte import generar_informe
    umb = {"D": {f: Umbral(db=20) for f in (500, 1000, 2000, 4000)},
           "I": {f: Umbral(db=20) for f in (500, 1000, 2000, 4000)}}
    det = {"oido": "D", "frecuencia": 1000, "umbral": 20, "nivel_final": 35, "deterioro": 15,
           "interpretacion": "Leve", "completo": True, "historial": []}
    ruta, _ = generar_informe(str(tmp_path / "inf.pdf"), {"nombres": "A", "ci": "1"}, "UY-1", umb,
                              {"deterioro": [det]})
    datos = open(ruta, "rb").read()
    texto = b"".join(zlib.decompress(m) for m in re.findall(rb"stream\n(.*?)\nendstream", datos, re.S))
    # en el PDF los paréntesis van escapados: \( y \)
    assert "Deterioro tonal OD 1000 Hz: 15 dB \\(Leve\\)".encode("cp1252") in texto
