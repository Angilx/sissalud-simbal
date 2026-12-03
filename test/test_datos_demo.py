"""Pruebas de los datos de demostración."""

from datetime import datetime
from src.datos_demo import CITAS, PACIENTES, PROFESIONALES, cargar_datos_demo
from src.gestor import GestorClinico

AHORA = datetime(2026, 11, 10, 8, 0)
CLAVE = "clave-de-prueba"


def test_carga_listas_y_estados(tmp_path):
    gestor = GestorClinico(tmp_path / "datos.json", CLAVE, reloj=lambda: AHORA)
    assert cargar_datos_demo(gestor) is True
    assert len(gestor.pacientes) == len(PACIENTES)
    assert len(gestor.profesionales) == len(PROFESIONALES)
    assert len(gestor.citas) == len(CITAS)
    assert {c.estado for c in gestor.citas} == {"PROGRAMADA", "ATENDIDA", "CANCELADA"}
    assert gestor.ahora() == AHORA  # La fecha simulada no se queda activa


def test_no_duplica_ni_toca_datos_existentes(tmp_path):
    archivo = tmp_path / "datos.json"
    gestor = GestorClinico(archivo, CLAVE)
    cargar_datos_demo(gestor)
    gestor.guardar_local()
    recargado = GestorClinico.abrir(archivo, CLAVE)
    assert cargar_datos_demo(recargado) is False
    assert len(recargado.citas) == len(CITAS)
