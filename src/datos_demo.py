"""Datos de demostración. Nombres, documentos y teléfonos son inventados."""

from __future__ import annotations
from datetime import datetime, time, timedelta
from src.fabrica import FabricaEntidades
from src.gestor import GestorClinico

# (nombre, documento, teléfono, sede, especialidad)
PROFESIONALES = [
    ("Salazar Ríos, Mariela", "40000001", "900000201", "Simbal", "Medicina General"),
    ("Cárdenas Vega, Julio", "40000002", "900000202", "Simbal", "Medicina General"),
    ("Paredes Luna, Rosa", "40000003", "900000203", "Simbal", "Obstetricia"),
    ("Medina Soto, Carla", "40000004", "900000204", "Simbal", "Enfermería"),
    ("Ibáñez Castro, Renato", "40000005", "900000205", "Simbal", "Odontología"),
    ("Núñez Prado, Lucía", "40000006", "900000206", "Simbal", "Psicología"),
]

# (nombre, documento, teléfono, caserío o sector, días desde su registro)
PACIENTES = [
    ("Alva Mendoza, Teresa", "70000001", "900000101", "Simbal Centro", 90),
    ("Benites Cruz, Marcos", "70000002", "900000102", "Cumbray", 85),
    ("Chávez Rojas, Elena", "70000003", "900000103", "Sector Norte", 80),
    ("Delgado Ruiz, Óscar", "70000004", "900000104", "Sector Sur", 72),
    ("Espino Gil, Valeria", "70000005", "900000105", "Simbal Centro", 66),
    ("Flores Aguirre, Hernán", "70000006", "900000106", "Cumbray", 60),
    ("Gamarra León, Patricia", "70000007", "900000107", "Sector Alto", 54),
    ("Horna Silva, Diego", "70000008", "900000108", "Simbal Centro", 45),
    ("Jara Campos, Milagros", "70000009", "900000109", "Sector Norte", 38),
    ("Lozano Peña, Víctor", "70000010", "900000110", "Sector Sur", 31),
    ("Mori Tello, Andrea", "70000011", "900000111", "Cumbray", 24),
    ("Neyra Ponce, Samuel", "70000012", "900000112", "Sector Alto", 18),
    ("Otiniano Vera, Gloria", "70000013", "900000113", "Simbal Centro", 12),
    ("Quispe Marín, Bruno", "70000014", "900000114", "Sector Norte", 7),
    ("Reyes Zavala, Camila", "70000015", "900000115", "Cumbray", 3),
]

# (n.º de paciente, n.º de profesional, días respecto a hoy, hora, motivo, estado final)
CITAS = [
    (1, 1, -40, "08:30", "Control de presión arterial", "ATENDIDA"),
    (2, 5, -35, "09:00", "Dolor dental", "ATENDIDA"),
    (3, 3, -28, "10:00", "Control prenatal", "ATENDIDA"),
    (4, 2, -21, "11:00", "Dolor de espalda", "CANCELADA"),
    (5, 4, -14, "08:00", "Vacunación", "ATENDIDA"),
    (6, 1, -10, "09:30", "Chequeo general", "ATENDIDA"),
    (7, 6, -7, "15:00", "Consejería psicológica", "ATENDIDA"),
    (8, 2, -4, "10:30", "Malestar estomacal", "CANCELADA"),
    (9, 3, -2, "11:30", "Control prenatal", "ATENDIDA"),
    (10, 1, 0, "09:00", "Resfrío y tos", "PROGRAMADA"),
    (11, 4, 0, "10:00", "Control de crecimiento", "PROGRAMADA"),
    (12, 5, 0, "16:00", "Limpieza dental", "PROGRAMADA"),
    (13, 2, 1, "08:30", "Control de diabetes", "PROGRAMADA"),
    (14, 6, 2, "15:30", "Consejería psicológica", "PROGRAMADA"),
    (15, 3, 3, "09:00", "Planificación familiar", "PROGRAMADA"),
    (1, 1, 5, "08:30", "Resultados de análisis", "PROGRAMADA"),
    (3, 3, 7, "10:00", "Control prenatal", "PROGRAMADA"),
    (5, 4, 9, "08:00", "Vacunación", "CANCELADA"),
    (2, 5, 12, "09:00", "Curación dental", "PROGRAMADA"),
    (6, 2, 15, "11:00", "Chequeo general", "PROGRAMADA"),
]


def cargar_datos_demo(gestor: GestorClinico) -> bool:
    """Llena un sistema vacío con datos inventados. No toca registros existentes."""
    if gestor.pacientes or gestor.profesionales or gestor.citas:
        return False

    hoy = gestor.ahora().date()

    for numero, (nombre, documento, telefono, sede, especialidad) in enumerate(PROFESIONALES, 1):
        profesional = FabricaEntidades.crear_profesional(
            f"PRO-{numero:03d}", nombre, documento, telefono, sede, especialidad
        )
        gestor.registrar_profesional(profesional, documento)

    for numero, (nombre, documento, telefono, caserio, dias) in enumerate(PACIENTES, 1):
        paciente = FabricaEntidades.crear_paciente(
            f"PAC-{numero:03d}",
            nombre,
            documento,
            telefono,
            caserio,
            fecha_registro=(hoy - timedelta(days=dias)).isoformat(),
        )
        gestor.registrar_paciente(paciente, documento)

    for numero, (n_pac, n_prof, dias, hora, motivo, estado) in enumerate(CITAS, 1):
        fecha = datetime.combine(hoy + timedelta(days=dias), time.fromisoformat(hora))
        codigo = f"CIT-{numero:03d}"
        # Se simula que la cita se programó una semana antes, para crear un historial
        with gestor.fecha_simulada(fecha - timedelta(days=7)):
            gestor.programar_cita(
                codigo, PACIENTES[n_pac - 1][1], f"PRO-{n_prof:03d}", fecha, motivo
            )
        if estado == "CANCELADA":
            gestor.cancelar_cita(codigo)
        elif estado == "ATENDIDA":
            with gestor.fecha_simulada(fecha):
                gestor.marcar_cita_atendida(codigo)
    return True
