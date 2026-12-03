"""Módulo de gestión clínica y persistencia local cifrada, sin conexión a internet."""

from __future__ import annotations
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
import json
import re
from pathlib import Path
from src.modelos import Cita, Paciente, ProfesionalSalud
from src.seguridad import CofreLocal, ErrorAcceso, estado_archivo


def _normalizar_codigo(codigo: str) -> str:
    """Iguala códigos escritos con espacios o en minúsculas."""
    return codigo.strip().upper()


class GestorClinico:
    """Administra pacientes, profesionales, citas sin cruce de horario y almacenamiento local."""

    def __init__(
        self,
        ruta_archivo: str | Path = "datos_simbal.json",
        clave: str | None = None,
        reloj: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._pacientes: dict[str, Paciente] = {}
        self._profesionales: dict[str, ProfesionalSalud] = {}
        self._citas: list[Cita] = []
        self._ruta_archivo = Path(ruta_archivo)
        self._cofre = CofreLocal(self._ruta_archivo, clave) if clave else None
        self._reloj = reloj  # Permite fijar la fecha actual en las pruebas

    @classmethod
    def abrir(cls, ruta_archivo: str | Path, clave: str) -> GestorClinico:
        """Abre el sistema con contraseña. Crea o cifra el archivo si hace falta."""
        if not clave:
            raise ErrorAcceso("Debe ingresar la contraseña.")
        estado = estado_archivo(ruta_archivo)
        gestor = cls(ruta_archivo, clave)
        try:
            gestor.cargar_local()
        except ErrorAcceso as error:
            raise ErrorAcceso(
                "No se pudo abrir el archivo de datos: se creó con otra contraseña "
                "o fue alterado."
            ) from error
        if estado != "cifrado":
            gestor.guardar_local()
        return gestor

    def ahora(self) -> datetime:
        """Devuelve la fecha y hora que usa el sistema."""
        return self._reloj()

    @contextmanager
    def fecha_simulada(self, momento: datetime) -> Iterator[None]:
        """Cambia temporalmente la fecha actual. Solo para datos de demostración."""
        reloj_original = self._reloj
        self._reloj = lambda: momento
        try:
            yield
        finally:
            self._reloj = reloj_original

    @property
    def pacientes(self) -> list[Paciente]:
        """Devuelve una copia de la lista de pacientes."""
        return list(self._pacientes.values())

    @property
    def profesionales(self) -> list[ProfesionalSalud]:
        """Devuelve una copia de la lista de profesionales."""
        return list(self._profesionales.values())

    @property
    def citas(self) -> list[Cita]:
        """Devuelve una copia de la lista de citas registradas."""
        return list(self._citas)

    def siguiente_codigo(self, prefijo: str) -> str:
        """Propone el siguiente código libre para PAC, PRO o CIT."""
        usados = [*self._pacientes, *self._profesionales, *(c.id_cita for c in self._citas)]
        numeros = [
            int(coincidencia.group(1))
            for codigo in usados
            if (coincidencia := re.fullmatch(rf"{prefijo}-(\d+)", codigo))
        ]
        return f"{prefijo}-{max(numeros, default=0) + 1:03d}"

    def registrar_paciente(self, paciente: Paciente, documento: str) -> None:
        """Registra un paciente sin repetir código ni documento de identidad."""
        if not paciente.coincide_documento(documento):
            raise ValueError("El documento no corresponde al paciente que se registra.")
        if paciente.id_paciente in self._pacientes:
            raise ValueError(f"Ya existe un paciente con el código {paciente.id_paciente}.")
        existente = self.buscar_paciente_por_doc(documento)
        if existente is not None:
            raise ValueError(
                f"Ya existe un paciente con ese documento (código {existente.id_paciente})."
            )
        self._pacientes[paciente.id_paciente] = paciente

    def registrar_profesional(self, profesional: ProfesionalSalud, documento: str) -> None:
        """Registra un profesional sin repetir código ni documento de identidad."""
        if not profesional.coincide_documento(documento):
            raise ValueError("El documento no corresponde al profesional que se registra.")
        if profesional.id_profesional in self._profesionales:
            raise ValueError(
                f"Ya existe un profesional con el código {profesional.id_profesional}."
            )
        if any(p.coincide_documento(documento) for p in self._profesionales.values()):
            raise ValueError("Ya existe un profesional con ese documento.")
        self._profesionales[profesional.id_profesional] = profesional

    def buscar_paciente_por_doc(self, documento: str) -> Paciente | None:
        """Busca un paciente comparando el hash de su documento de identidad."""
        for paciente in self._pacientes.values():
            if paciente.coincide_documento(documento):
                return paciente
        return None

    def programar_cita(
        self,
        id_cita: str,
        documento_paciente: str,
        id_profesional: str,
        fecha_hora: datetime,
        motivo: str,
    ) -> Cita:
        """Programa una cita futura, sin cruces de horario."""
        id_cita = _normalizar_codigo(id_cita)
        id_profesional = _normalizar_codigo(id_profesional)
        if not id_cita:
            raise ValueError("El código de la cita es obligatorio.")
        if any(c.id_cita == id_cita for c in self._citas):
            raise ValueError(f"Ya existe una cita registrada con el código {id_cita}.")
        if not motivo.strip():
            raise ValueError("El motivo de consulta es obligatorio.")
        if fecha_hora <= self._reloj():
            raise ValueError("No se pueden programar citas en una fecha u hora pasada.")

        paciente = self.buscar_paciente_por_doc(documento_paciente)
        if paciente is None:
            raise LookupError("No se encontró ningún paciente con ese documento.")

        profesional = self._profesionales.get(id_profesional)
        if profesional is None or not profesional.activo:
            raise LookupError("Profesional no encontrado o inactivo.")

        # Validación RF2: un profesional no puede tener dos citas activas a la misma hora
        cruce = any(
            cita.es_activa()
            and cita.profesional.id_profesional == id_profesional
            and cita.fecha_hora == fecha_hora
            for cita in self._citas
        )
        if cruce:
            raise ValueError(
                f"Cruce de horario: {profesional.nombre} ya tiene una cita activa "
                f"el {fecha_hora:%Y-%m-%d %H:%M}."
            )

        nueva_cita = Cita(
            id_cita=id_cita,
            paciente=paciente,
            profesional=profesional,
            fecha_hora=fecha_hora,
            motivo=motivo,
        )
        self._citas.append(nueva_cita)
        return nueva_cita

    def _obtener_cita(self, id_cita: str) -> Cita:
        """Busca una cita por su código."""
        id_cita = _normalizar_codigo(id_cita)
        for cita in self._citas:
            if cita.id_cita == id_cita:
                return cita
        raise LookupError(f"No se encontró la cita con código {id_cita}.")

    def cancelar_cita(self, id_cita: str) -> None:
        """Cancela una cita programada liberando el horario del profesional."""
        self._obtener_cita(id_cita).cancelar()

    def marcar_cita_atendida(self, id_cita: str) -> None:
        """Marca como atendida una cita de hoy o de un día anterior."""
        cita = self._obtener_cita(id_cita)
        if cita.fecha_hora.date() > self._reloj().date():
            raise ValueError("Aún no se puede marcar como atendida: la cita es de un día futuro.")
        cita.marcar_atendida()

    def guardar_local(self) -> None:
        """Guarda pacientes, profesionales y citas en un archivo local cifrado."""
        if self._cofre is None:
            raise ErrorAcceso("Se necesita la contraseña para guardar los datos.")
        self._cofre.escribir(
            {
                "pacientes": [p.a_diccionario() for p in self._pacientes.values()],
                "profesionales": [pr.a_diccionario() for pr in self._profesionales.values()],
                "citas": [c.a_diccionario() for c in self._citas],
            }
        )

    def cargar_local(self) -> None:
        """Carga los registros desde el archivo local, si existe."""
        estado = estado_archivo(self._ruta_archivo)
        if estado == "nuevo":
            return
        if estado == "cifrado":
            if self._cofre is None:
                raise ErrorAcceso("Se necesita la contraseña para leer los datos.")
            contenido = self._cofre.leer()
        else:
            # Archivo de la versión anterior (sin cifrar): se cifra al volver a guardar
            contenido = json.loads(self._ruta_archivo.read_text(encoding="utf-8"))

        pacientes = [Paciente.desde_diccionario(i) for i in contenido.get("pacientes", [])]
        profesionales = [
            ProfesionalSalud.desde_diccionario(i) for i in contenido.get("profesionales", [])
        ]
        self._pacientes = {p.id_paciente: p for p in pacientes}
        self._profesionales = {p.id_profesional: p for p in profesionales}
        self._citas = [
            Cita(
                id_cita=item["id_cita"],
                paciente=self._pacientes[_normalizar_codigo(item["id_paciente"])],
                profesional=self._profesionales[_normalizar_codigo(item["id_profesional"])],
                fecha_hora=datetime.fromisoformat(item["fecha_hora"]),
                motivo=item["motivo"],
                estado=item["estado"],
            )
            for item in contenido.get("citas", [])
        ]
