"""Pruebas de la eliminación de evaluaciones y pacientes (python -m pytest -v)."""
from datetime import datetime

import pytest

from uyariy.datos.pacientes import BaseDatos
from tests.test_pacientes import paciente

HOY = datetime(2026, 12, 14, 10, 0)
CON_UMBRALES = {"umbrales": {"D": {"1000": 20}, "I": {"1000": -5}}, "veredicto": "REFERIR"}


@pytest.fixture
def bd(tmp_path):
    b = BaseDatos(str(tmp_path / "uyariy.db"))
    yield b
    b.cerrar()


def test_vacia():
    assert BaseDatos.esta_vacia(None)
    assert BaseDatos.esta_vacia('{"umbrales": {"D": {}, "I": {}}}')
    assert not BaseDatos.esta_vacia(CON_UMBRALES)


def test_eliminar_evaluacion_y_paciente(bd):
    _, c1 = bd.registrar(paciente(), HOY)
    _, c2 = bd.registrar(paciente(), HOY)
    assert bd.eliminar_evaluacion(c1) == (1, 0)          # le queda otra evaluación
    assert bd.total_pacientes() == 1
    assert bd.eliminar_evaluacion(c2) == (1, 1)          # sin evaluaciones: se borra el paciente
    assert bd.total_pacientes() == 0
    assert bd.eliminar_evaluacion("UY-2026-999999") == (0, 0)


def test_eliminar_vacias(bd):
    _, c1 = bd.registrar(paciente(), HOY)
    _, c2 = bd.registrar(paciente(), HOY)
    _, c3 = bd.registrar(paciente(ci="7777777", nombres="Ana"), HOY)
    bd.guardar_resultados(c2, CON_UMBRALES)
    assert set(bd.codigos_vacios()) == {c1, c3}
    assert bd.eliminar_vacias() == (2, 1)
    assert [f["codigo"] for f in bd.historial()] == [c2]
    assert bd.total_pacientes() == 1


def test_eliminar_vacias_respeta_excepcion(bd):
    _, c1 = bd.registrar(paciente(), HOY)
    assert bd.eliminar_vacias(excepto=[c1]) == (0, 0)


def test_codigo_no_se_repite_tras_eliminar(bd):
    codigos = [bd.registrar(paciente(), HOY)[1] for _ in range(3)]
    bd.eliminar_evaluacion(codigos[0])
    nuevo = bd.registrar(paciente(), HOY)[1]
    assert nuevo == "UY-2026-000004"
    assert nuevo not in codigos
