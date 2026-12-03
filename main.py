"""Menú interactivo en terminal para SisSalud Simbal (datos de prueba/demostración)."""

from datetime import datetime, timedelta
from getpass import getpass
from pathlib import Path
from src.datos_demo import cargar_datos_demo
from src.fabrica import FabricaEntidades
from src.gestor import GestorClinico
from src.reportes import GeneradorReportes
from src.seguridad import verificar_credenciales

RUTA_DATOS = Path(__file__).resolve().parent / "datos_simbal.json"
INTENTOS_MAXIMOS = 3


def pedir_texto(mensaje: str) -> str:
    """Solicita un texto por terminal eliminando espacios extremos."""
    return input(mensaje).strip()


def pedir_codigo(gestor: GestorClinico, etiqueta: str, prefijo: str) -> str:
    """Pide un código; si se deja vacío usa el siguiente disponible."""
    sugerido = gestor.siguiente_codigo(prefijo)
    return pedir_texto(f"{etiqueta} (Enter = {sugerido}): ") or sugerido


def iniciar_sesion(ruta: Path = RUTA_DATOS) -> GestorClinico | None:
    """Pide usuario y contraseña antes de permitir el acceso a los datos."""
    print("(Por seguridad, la contraseña no se ve mientras se escribe.)")
    for restantes in range(INTENTOS_MAXIMOS - 1, -1, -1):
        usuario = pedir_texto("Usuario: ")
        clave = getpass("Contraseña: ")
        if verificar_credenciales(usuario, clave):
            return GestorClinico.abrir(ruta, clave)
        print(f"Usuario o contraseña incorrectos. Intentos restantes: {restantes}")
    return None


def registrar_paciente_interactivo(gestor: GestorClinico) -> None:
    """Permite ingresar los datos de un paciente desde la terminal."""
    print("\n--- Registrar Paciente ---")
    id_pac = pedir_codigo(gestor, "Código del paciente", "PAC")
    nombre = pedir_texto("Apellidos y nombres: ")
    documento = pedir_texto("Documento de identidad (8 o 9 dígitos): ")
    telefono = pedir_texto("Teléfono (9 dígitos): ")
    caserio = pedir_texto("Caserío o sector (ej. Simbal Centro, Cumbray): ")

    paciente = FabricaEntidades.crear_paciente(
        id_paciente=id_pac,
        nombre=nombre,
        documento=documento,
        telefono=telefono,
        caserio=caserio,
    )
    gestor.registrar_paciente(paciente, documento)
    gestor.guardar_local()
    print(f"Paciente registrado correctamente: {paciente.resumen()}")


def registrar_profesional_interactivo(gestor: GestorClinico) -> None:
    """Permite ingresar los datos de un profesional de salud desde la terminal."""
    print("\n--- Registrar Profesional de Salud ---")
    id_prof = pedir_codigo(gestor, "Código del profesional", "PRO")
    nombre = pedir_texto("Apellidos y nombres: ")
    documento = pedir_texto("Documento de identidad (8 o 9 dígitos): ")
    telefono = pedir_texto("Teléfono (9 dígitos): ")
    caserio = pedir_texto("Caserío o sede (ej. Simbal): ")
    especialidad = pedir_texto("Especialidad (ej. Medicina General, Obstetricia): ")

    profesional = FabricaEntidades.crear_profesional(
        id_profesional=id_prof,
        nombre=nombre,
        documento=documento,
        telefono=telefono,
        caserio=caserio,
        especialidad=especialidad,
    )
    gestor.registrar_profesional(profesional, documento)
    gestor.guardar_local()
    print(f"Profesional registrado correctamente: {profesional.resumen()}")


def buscar_paciente_interactivo(gestor: GestorClinico) -> None:
    """Busca un paciente por documento mostrando solo datos enmascarados."""
    print("\n--- Buscar Paciente ---")
    documento = pedir_texto("Ingrese el documento de identidad a buscar: ")
    paciente = gestor.buscar_paciente_por_doc(documento)
    if paciente is None:
        print("No se encontró ningún paciente con ese documento.")
    else:
        print("Resultado:", paciente.resumen())


def programar_cita_interactiva(gestor: GestorClinico) -> None:
    """Programa una cita futura validando la disponibilidad del profesional."""
    print("\n--- Programar Cita ---")
    id_cita = pedir_codigo(gestor, "Código de cita", "CIT")
    doc_pac = pedir_texto("Documento del paciente: ")
    for profesional in gestor.profesionales:
        print(f"  {profesional.id_profesional}: {profesional.nombre} ({profesional.especialidad})")
    id_prof = pedir_texto("Código del profesional: ")
    ejemplo = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d 09:30")
    fecha_str = pedir_texto(f"Fecha y hora (AAAA-MM-DD HH:MM, ej. {ejemplo}): ")
    try:
        fecha_hora = datetime.strptime(fecha_str, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError(f"Fecha no válida. Escríbala así: {ejemplo}") from None
    motivo = pedir_texto("Motivo de consulta: ")

    cita = gestor.programar_cita(
        id_cita=id_cita,
        documento_paciente=doc_pac,
        id_profesional=id_prof,
        fecha_hora=fecha_hora,
        motivo=motivo,
    )
    gestor.guardar_local()
    print(f"Cita programada: {cita.id_cita} | Estado: {cita.estado} | Fecha: {cita.fecha_hora}")


def atender_cita_interactiva(gestor: GestorClinico) -> None:
    """Marca una cita como atendida por su código."""
    print("\n--- Marcar Cita como Atendida ---")
    id_cita = pedir_texto("Ingrese el código de la cita atendida: ")
    gestor.marcar_cita_atendida(id_cita)
    gestor.guardar_local()
    print(f"Cita {id_cita.upper()} marcada como ATENDIDA.")


def cancelar_cita_interactiva(gestor: GestorClinico) -> None:
    """Cancela una cita por su código."""
    print("\n--- Cancelar Cita ---")
    id_cita = pedir_texto("Ingrese el código de la cita a cancelar: ")
    gestor.cancelar_cita(id_cita)
    gestor.guardar_local()
    print(f"Cita {id_cita.upper()} cancelada y horario liberado.")


def ver_citas_interactivo(gestor: GestorClinico) -> None:
    """Lista las citas ordenadas por fecha, con datos enmascarados."""
    print("\n--- Citas Registradas ---")
    if not gestor.citas:
        print("Todavía no hay citas registradas.")
    for cita in sorted(gestor.citas, key=lambda c: c.fecha_hora):
        print(
            f"{cita.id_cita} | {cita.fecha_hora:%Y-%m-%d %H:%M} | {cita.estado} | "
            f"{cita.paciente.nombre} ({cita.paciente.obtener_documento_enmascarado()}) | "
            f"{cita.profesional.especialidad}"
        )


def ver_pacientes_interactivo(gestor: GestorClinico) -> None:
    """Lista los pacientes con documento y teléfono enmascarados."""
    print("\n--- Pacientes Registrados ---")
    if not gestor.pacientes:
        print("Todavía no hay pacientes registrados.")
    for p in gestor.pacientes:
        print(
            f"{p.id_paciente} | {p.nombre} | {p.obtener_documento_enmascarado()} | "
            f"{p.obtener_telefono_enmascarado()} | {p.caserio}"
        )


def ver_profesionales_interactivo(gestor: GestorClinico) -> None:
    """Lista los profesionales de salud y su especialidad."""
    print("\n--- Profesionales de Salud ---")
    if not gestor.profesionales:
        print("Todavía no hay profesionales registrados.")
    for p in gestor.profesionales:
        print(f"{p.id_profesional} | {p.nombre} | {p.especialidad}")


def ver_reportes_interactivo(gestor: GestorClinico) -> None:
    """Muestra reportes por especialidad y por mes excluyendo citas canceladas."""
    print("\n--- Reportes (sin citas canceladas) ---")
    reportes = GeneradorReportes(gestor.citas)
    print("Por especialidad:", reportes.reporte_por_especialidad())
    print("Por mes:", reportes.reporte_por_mes())


OPCIONES = {
    "1": ("Registrar paciente", registrar_paciente_interactivo),
    "2": ("Registrar profesional de salud", registrar_profesional_interactivo),
    "3": ("Buscar paciente por documento", buscar_paciente_interactivo),
    "4": ("Programar cita", programar_cita_interactiva),
    "5": ("Marcar cita como atendida", atender_cita_interactiva),
    "6": ("Cancelar cita", cancelar_cita_interactiva),
    "7": ("Ver citas", ver_citas_interactivo),
    "8": ("Ver reportes por especialidad y mes", ver_reportes_interactivo),
    "9": ("Ver pacientes", ver_pacientes_interactivo),
    "10": ("Ver profesionales de salud", ver_profesionales_interactivo),
}


def menu_principal() -> None:
    """Pide las credenciales y ejecuta el bucle principal del menú en terminal."""
    print("\n=== SIS-SALUD SIMBAL ===")
    try:
        gestor = iniciar_sesion()
    except (ValueError, OSError) as error:
        print(f"[No se pudo abrir el sistema]: {error}")
        return
    if gestor is None:
        print("Acceso denegado.")
        return
    if cargar_datos_demo(gestor):
        gestor.guardar_local()
        print("Se cargaron datos de demostración (inventados).")

    while True:
        print("\n=== SIS-SALUD SIMBAL (MENÚ CONSOLA) ===")
        for numero, (titulo, _) in OPCIONES.items():
            print(f"{numero}. {titulo}")
        print("0. Salir")

        opcion = pedir_texto("Elige una opción: ")
        if opcion == "0":
            print("Datos guardados localmente. ¡Hasta luego!")
            break
        if opcion not in OPCIONES:
            print("Opción no válida. Intenta nuevamente.")
            continue

        try:
            OPCIONES[opcion][1](gestor)
        except (ValueError, LookupError, OSError) as error:
            print(f"[Error de validación/operación]: {error}")


if __name__ == "__main__":
    try:
        menu_principal()
    except (KeyboardInterrupt, EOFError):
        print("\nPrograma cerrado.")
