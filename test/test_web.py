"""Pruebas de la página web local: acceso, registro y validaciones."""

from datetime import datetime, timedelta
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import pytest
from src.gestor import GestorClinico
from web import Aplicacion, crear_servidor

USUARIO = "Ingeniero"
CLAVE = "123456789012"
PERSONA = {
    "nombre": "Registro Web",
    "documento": "70000001",
    "telefono": "900000001",
    "caserio": "Sector Uno",
}


@pytest.fixture
def cliente(tmp_path):
    """Levanta el servidor en un puerto libre y devuelve una función para consultarlo."""
    servidor = crear_servidor(Aplicacion(tmp_path / "datos.json", datos_demo=False), puerto=0)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{servidor.server_address[1]}"

    def pedir(ruta, datos=None, token="", cabeceras=None):
        peticion = Request(
            base + ruta,
            data=None if datos is None else json.dumps(datos).encode(),
            headers={"Content-Type": "application/json", "X-Token": token, **(cabeceras or {})},
        )
        try:
            with urlopen(peticion, timeout=10) as respuesta:
                cuerpo = respuesta.read().decode()
                estado = respuesta.status
        except HTTPError as error:
            cuerpo, estado = error.read().decode(), error.code
        return estado, cuerpo if ruta == "/" else json.loads(cuerpo)

    yield pedir
    servidor.shutdown()
    servidor.server_close()


def _entrar(pedir):
    return pedir("/api/entrar", {"usuario": USUARIO, "clave": CLAVE})[1]["token"]


def test_muestra_la_pagina(cliente):
    estado, pagina = cliente("/")
    assert estado == 200 and "SisSalud Simbal" in pagina


def test_exige_sesion(cliente):
    assert cliente("/api/datos")[0] == 401
    assert cliente("/api/pacientes", PERSONA)[0] == 401


def test_rechaza_otro_host(cliente):
    assert cliente("/api/datos", cabeceras={"Host": "sitio.ejemplo"})[0] == 403


def test_flujo_de_registro_y_citas(cliente):
    token = _entrar(cliente)
    assert cliente("/api/pacientes", PERSONA, token)[0] == 200
    estado, respuesta = cliente("/api/pacientes", PERSONA, token)
    assert estado == 400 and "documento" in respuesta["error"]

    profesional = {**PERSONA, "documento": "40000001", "especialidad": "Obstetricia"}
    assert cliente("/api/profesionales", profesional, token)[0] == 200

    cita = {"documento": "70000001", "id_profesional": "PRO-001", "motivo": "Control"}
    pasada = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    assert cliente("/api/citas", {**cita, "fecha_hora": pasada}, token)[0] == 400
    futura = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    assert cliente("/api/citas", {**cita, "fecha_hora": futura}, token)[0] == 200
    assert cliente("/api/citas/atender", {"id_cita": "CIT-001"}, token)[0] == 400
    assert cliente("/api/citas/cancelar", {"id_cita": "CIT-001"}, token)[0] == 200

    datos = cliente("/api/datos", token=token)[1]
    assert datos["pacientes"][0]["documento"] == "****0001"
    assert datos["citas"][0]["estado"] == "CANCELADA"
    assert "70000001" not in json.dumps(datos)


def test_cerrar_sesion_invalida_el_acceso(cliente):
    token = _entrar(cliente)
    assert cliente("/api/salir", {}, token)[0] == 200
    assert cliente("/api/datos", token=token)[0] == 401


def test_bloquea_tras_varios_intentos_fallidos(cliente):
    for _ in range(5):
        assert cliente("/api/entrar", {"usuario": USUARIO, "clave": "incorrecta"})[0] == 401
    estado, respuesta = cliente("/api/entrar", {"usuario": USUARIO, "clave": CLAVE})
    assert estado == 401 and "Espere" in respuesta["error"]


@pytest.mark.parametrize(
    "usuario, clave",
    [("Otro", CLAVE), (USUARIO, "123456789"), ("", ""), (USUARIO, "")],
)
def test_rechaza_credenciales_incorrectas(cliente, usuario, clave):
    estado, respuesta = cliente("/api/entrar", {"usuario": usuario, "clave": clave})
    assert estado == 401
    assert "token" not in respuesta


def test_avisa_si_el_archivo_tiene_otra_clave(cliente, tmp_path):
    GestorClinico.abrir(tmp_path / "datos.json", "clave-anterior-1")
    estado, respuesta = cliente("/api/entrar", {"usuario": USUARIO, "clave": CLAVE})
    assert estado == 401 and "otra contraseña" in respuesta["error"]
