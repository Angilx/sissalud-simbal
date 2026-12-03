"""Pruebas unitarias automatizadas con pytest para SisSalud Simbal."""

from datetime import datetime
import json
import pytest
from src.fabrica import FabricaEntidades
from src.gestor import GestorClinico
from src.reportes import GeneradorReportes
from src.seguridad import ErrorAcceso, estado_archivo

AHORA = datetime(2026, 11, 10, 8, 0)  # Fecha fija para que las pruebas no caduquen
CLAVE = "clave-de-prueba"
DOC_1, TEL_1 = "70000001", "900000001"
DOC_2, TEL_2 = "70000002", "900000002"
DOC_PROF, TEL_PROF = "40000001", "900000003"
ID_PROF = "PRO-001"
FUTURA = datetime(2026, 11, 21, 10, 30)


def _crear_paciente(codigo="PAC-001", documento=DOC_1, telefono=TEL_1):
    return FabricaEntidades.crear_paciente(
        codigo, "Registro Prueba", documento, telefono, "Sector Uno"
    )


@pytest.fixture
def gestor(tmp_path) -> GestorClinico:
    """Gestor con dos pacientes y un profesional de prueba."""
    gestor = GestorClinico(tmp_path / "datos.json", CLAVE, reloj=lambda: AHORA)
    gestor.registrar_paciente(_crear_paciente(), DOC_1)
    gestor.registrar_paciente(_crear_paciente("PAC-002", DOC_2, TEL_2), DOC_2)
    profesional = FabricaEntidades.crear_profesional(
        ID_PROF, "Profesional Prueba", DOC_PROF, TEL_PROF, "Sede Local", "Especialidad A"
    )
    gestor.registrar_profesional(profesional, DOC_PROF)
    return gestor


def _programar(gestor, codigo="CIT-001", documento=DOC_1, fecha=FUTURA):
    return gestor.programar_cita(codigo, documento, ID_PROF, fecha, "Motivo reservado")


# --- RF1: pacientes ---

def test_registro_y_busqueda_con_datos_enmascarados(gestor):
    encontrado = gestor.buscar_paciente_por_doc(DOC_1)
    assert encontrado is not None
    assert encontrado.obtener_documento_enmascarado() == "****0001"
    assert encontrado.obtener_telefono_enmascarado() == "*****0001"


def test_rechaza_documento_duplicado_con_otro_codigo(gestor):
    with pytest.raises(ValueError, match="documento"):
        gestor.registrar_paciente(_crear_paciente("PAC-009"), f" {DOC_1} ")
    assert len(gestor.pacientes) == 2


def test_rechaza_codigo_duplicado(gestor):
    nuevo = _crear_paciente("pac-001", "70000009")
    with pytest.raises(ValueError, match="código"):
        gestor.registrar_paciente(nuevo, "70000009")


def test_rechaza_documento_que_no_corresponde(gestor):
    with pytest.raises(ValueError):
        gestor.registrar_paciente(_crear_paciente("PAC-009", "70000009"), "70000008")


def test_rechaza_profesional_duplicado_por_documento(gestor):
    repetido = FabricaEntidades.crear_profesional(
        "PRO-009", "Otro Nombre", DOC_PROF, TEL_PROF, "Sede", "Especialidad B"
    )
    with pytest.raises(ValueError, match="documento"):
        gestor.registrar_profesional(repetido, DOC_PROF)


@pytest.mark.parametrize(
    "nombre, documento, telefono, caserio",
    [
        ("AB", DOC_1, TEL_1, "Sector"),
        ("Nombre Valido", "1234567", TEL_1, "Sector"),
        ("Nombre Valido", "7000000A", TEL_1, "Sector"),
        ("Nombre Valido", DOC_1, "12345", "Sector"),
        ("Nombre Valido", DOC_1, TEL_1, "   "),
    ],
)
def test_fabrica_rechaza_datos_invalidos(nombre, documento, telefono, caserio):
    with pytest.raises(ValueError):
        FabricaEntidades.crear_paciente("PAC-001", nombre, documento, telefono, caserio)


def test_siguiente_codigo(gestor):
    assert gestor.siguiente_codigo("PAC") == "PAC-003"
    assert gestor.siguiente_codigo("CIT") == "CIT-001"


# --- RF2: citas ---

def test_evita_cruce_de_horario_y_libera_al_cancelar(gestor):
    _programar(gestor)
    with pytest.raises(ValueError, match="Cruce"):
        _programar(gestor, "CIT-002", DOC_2)
    gestor.cancelar_cita("CIT-001")
    assert _programar(gestor, "CIT-003", DOC_2).id_cita == "CIT-003"


@pytest.mark.parametrize("fecha", [datetime(2026, 11, 9, 10, 0), AHORA])
def test_rechaza_citas_pasadas(gestor, fecha):
    with pytest.raises(ValueError, match="pasada"):
        _programar(gestor, fecha=fecha)
    assert gestor.citas == []


def test_rechaza_codigo_de_cita_repetido(gestor):
    _programar(gestor)
    with pytest.raises(ValueError):
        _programar(gestor, " cit-001 ", DOC_2, datetime(2026, 11, 22, 9, 0))


def test_marca_atendida_una_cita_del_dia(gestor):
    cita = _programar(gestor, fecha=datetime(2026, 11, 10, 15, 0))
    gestor.marcar_cita_atendida("cit-001")
    assert cita.estado == "ATENDIDA"
    with pytest.raises(ValueError):
        gestor.cancelar_cita("CIT-001")
    with pytest.raises(ValueError):
        gestor.marcar_cita_atendida("CIT-001")


def test_no_atiende_citas_de_dias_futuros(gestor):
    cita = _programar(gestor)
    with pytest.raises(ValueError, match="futuro"):
        gestor.marcar_cita_atendida("CIT-001")
    assert cita.estado == "PROGRAMADA"


def test_no_atiende_citas_canceladas_ni_inexistentes(gestor):
    _programar(gestor, fecha=datetime(2026, 11, 10, 15, 0))
    gestor.cancelar_cita("CIT-001")
    with pytest.raises(ValueError):
        gestor.marcar_cita_atendida("CIT-001")
    with pytest.raises(LookupError):
        gestor.marcar_cita_atendida("CIT-999")


# --- RF3: reportes ---

def test_reportes_excluyen_canceladas(gestor):
    _programar(gestor)
    _programar(gestor, "CIT-002", DOC_2, datetime(2026, 11, 22, 9, 0))
    gestor.cancelar_cita("CIT-002")
    reportes = GeneradorReportes(gestor.citas)
    assert reportes.reporte_por_especialidad() == {"Especialidad A": 1}
    assert reportes.reporte_por_mes("2026-11") == {"2026-11": 1}


# --- RNF1 y RNF2: seguridad y almacenamiento local ---

def test_archivo_cifrado_no_expone_datos(gestor, tmp_path):
    _programar(gestor)
    gestor.guardar_local()
    contenido = (tmp_path / "datos.json").read_text(encoding="utf-8")
    for dato in (DOC_1, TEL_1, "Registro Prueba", "Sector Uno", "Motivo reservado", "PAC-001"):
        assert dato not in contenido


def test_recarga_con_la_clave_correcta(gestor, tmp_path):
    _programar(gestor, fecha=datetime(2026, 11, 10, 15, 0))
    gestor.marcar_cita_atendida("CIT-001")
    gestor.guardar_local()
    recargado = GestorClinico.abrir(tmp_path / "datos.json", CLAVE)
    assert recargado.buscar_paciente_por_doc(DOC_1) is not None
    assert recargado.citas[0].estado == "ATENDIDA"


def test_clave_incorrecta_no_abre_ni_sobrescribe(gestor, tmp_path):
    archivo = tmp_path / "datos.json"
    gestor.guardar_local()
    original = archivo.read_bytes()
    with pytest.raises(ErrorAcceso):
        GestorClinico.abrir(archivo, "otra-clave-123")
    with pytest.raises(ErrorAcceso):
        GestorClinico(archivo, "otra-clave-123").guardar_local()
    assert archivo.read_bytes() == original


def test_sin_clave_no_se_lee_ni_guarda(gestor, tmp_path):
    gestor.guardar_local()
    sin_clave = GestorClinico(tmp_path / "datos.json")
    with pytest.raises(ErrorAcceso):
        sin_clave.cargar_local()
    with pytest.raises(ErrorAcceso):
        sin_clave.guardar_local()


def test_rechaza_clave_corta(tmp_path):
    with pytest.raises(ValueError):
        GestorClinico.abrir(tmp_path / "datos.json", "1234")
    assert not (tmp_path / "datos.json").exists()


def test_detecta_archivo_alterado(gestor, tmp_path):
    archivo = tmp_path / "datos.json"
    gestor.guardar_local()
    envoltura = json.loads(archivo.read_text(encoding="utf-8"))
    texto = envoltura["datos"]
    medio = len(texto) // 2
    cambio = "A" if texto[medio] != "A" else "B"
    envoltura["datos"] = texto[:medio] + cambio + texto[medio + 1:]
    archivo.write_text(json.dumps(envoltura), encoding="utf-8")
    with pytest.raises(ErrorAcceso):
        GestorClinico.abrir(archivo, CLAVE)


def test_cifra_archivo_de_la_version_anterior(gestor, tmp_path):
    antiguo = tmp_path / "antiguo.json"
    paciente = gestor.buscar_paciente_por_doc(DOC_1)
    antiguo.write_text(
        json.dumps({"pacientes": [paciente.a_diccionario()], "profesionales": [], "citas": []}),
        encoding="utf-8",
    )
    migrado = GestorClinico.abrir(antiguo, CLAVE)
    assert estado_archivo(antiguo) == "cifrado"
    assert migrado.buscar_paciente_por_doc(DOC_1) is not None
    assert "Registro Prueba" not in antiguo.read_text(encoding="utf-8")
