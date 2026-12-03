"""Servidor web local de SisSalud Simbal (solo accesible desde esta computadora).

Uso: python web.py   y abrir http://127.0.0.1:8000
"""

from __future__ import annotations
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading
import time
import webbrowser
from src.datos_demo import cargar_datos_demo
from src.fabrica import FabricaEntidades
from src.gestor import GestorClinico
from src.reportes import GeneradorReportes
from src.seguridad import ErrorAcceso, verificar_credenciales

CARPETA = Path(__file__).resolve().parent
RUTA_DATOS = CARPETA / "datos_simbal.json"
RUTA_PAGINA = CARPETA / "interfaz" / "index.html"
PUERTO = 8000
MINUTOS_INACTIVIDAD = 15
INTENTOS_MAXIMOS = 5
SEGUNDOS_BLOQUEO = 60
TAMANO_MAXIMO = 16_384


def _campo(datos: dict, nombre: str) -> str:
    """Lee un campo de texto enviado por la página."""
    valor = datos.get(nombre, "")
    if not isinstance(valor, str):
        raise ValueError(f"El campo {nombre} no es válido.")
    return valor.strip()


class Aplicacion:
    """Une la página web con la lógica del sistema y controla la sesión."""

    def __init__(self, ruta_datos: Path = RUTA_DATOS, datos_demo: bool = True) -> None:
        self.ruta_datos = ruta_datos
        self.datos_demo = datos_demo
        self.candado = threading.Lock()
        self._gestor: GestorClinico | None = None
        self._token: str | None = None
        self._ultimo_uso = 0.0
        self._fallos = 0
        self._bloqueado_hasta = 0.0

    def entrar(self, datos: dict) -> dict:
        """Valida usuario y contraseña y abre una sesión."""
        if time.monotonic() < self._bloqueado_hasta:
            raise ErrorAcceso("Demasiados intentos fallidos. Espere un minuto.")
        usuario = _campo(datos, "usuario")
        clave = datos.get("clave", "")
        if not isinstance(clave, str):
            raise ValueError("La contraseña no es válida.")
        if not verificar_credenciales(usuario, clave):
            self._fallos += 1
            if self._fallos >= INTENTOS_MAXIMOS:
                self._fallos = 0
                self._bloqueado_hasta = time.monotonic() + SEGUNDOS_BLOQUEO
            raise ErrorAcceso("Usuario o contraseña incorrectos.")
        gestor = GestorClinico.abrir(self.ruta_datos, clave)
        if self.datos_demo and cargar_datos_demo(gestor):
            gestor.guardar_local()
        self._fallos = 0
        self._gestor = gestor
        self._token = secrets.token_urlsafe(32)
        self._ultimo_uso = time.monotonic()
        return {"token": self._token}

    def salir(self) -> None:
        """Cierra la sesión y descarta los datos descifrados."""
        self._gestor = None
        self._token = None

    def exigir_sesion(self, token: str) -> GestorClinico:
        """Devuelve el gestor solo si el token es válido y no ha expirado."""
        if time.monotonic() - self._ultimo_uso > MINUTOS_INACTIVIDAD * 60:
            self.salir()
        if (
            self._gestor is None
            or self._token is None
            or not secrets.compare_digest(token.encode(), self._token.encode())
        ):
            raise ErrorAcceso("La sesión terminó. Ingrese nuevamente.")
        self._ultimo_uso = time.monotonic()
        return self._gestor

    @staticmethod
    def listar(gestor: GestorClinico) -> dict:
        """Reúne los datos (ya enmascarados) que muestra la página."""
        reportes = GeneradorReportes(gestor.citas)
        citas = [
            {
                "id_cita": c.id_cita,
                "fecha": c.fecha_hora.strftime("%Y-%m-%d %H:%M"),
                "paciente": c.paciente.nombre,
                "documento": c.paciente.obtener_documento_enmascarado(),
                "profesional": c.profesional.nombre,
                "especialidad": c.profesional.especialidad,
                "motivo": c.motivo,
                "estado": c.estado,
            }
            for c in sorted(gestor.citas, key=lambda c: c.fecha_hora)
        ]
        return {
            "pacientes": [p.resumen() for p in gestor.pacientes],
            "profesionales": [p.resumen() for p in gestor.profesionales],
            "citas": citas,
            "por_especialidad": reportes.reporte_por_especialidad(),
            "por_mes": reportes.reporte_por_mes(),
        }

    @staticmethod
    def ejecutar(gestor: GestorClinico, ruta: str, datos: dict) -> dict:
        """Ejecuta una acción que modifica o consulta los registros."""
        if ruta == "/api/buscar":
            paciente = gestor.buscar_paciente_por_doc(_campo(datos, "documento"))
            if paciente is None:
                raise LookupError("No se encontró ningún paciente con ese documento.")
            return {"paciente": paciente.resumen()}

        if ruta in ("/api/pacientes", "/api/profesionales"):
            comunes = {n: _campo(datos, n) for n in ("nombre", "documento", "telefono", "caserio")}
            if ruta == "/api/pacientes":
                codigo = gestor.siguiente_codigo("PAC")
                paciente = FabricaEntidades.crear_paciente(id_paciente=codigo, **comunes)
                gestor.registrar_paciente(paciente, comunes["documento"])
                mensaje = f"Paciente registrado con el código {codigo}."
            else:
                codigo = gestor.siguiente_codigo("PRO")
                profesional = FabricaEntidades.crear_profesional(
                    id_profesional=codigo,
                    especialidad=_campo(datos, "especialidad"),
                    **comunes,
                )
                gestor.registrar_profesional(profesional, comunes["documento"])
                mensaje = f"Profesional registrado con el código {codigo}."

        elif ruta == "/api/citas":
            try:
                fecha_hora = datetime.strptime(_campo(datos, "fecha_hora"), "%Y-%m-%dT%H:%M")
            except ValueError:
                raise ValueError("Elija una fecha y hora válidas.") from None
            cita = gestor.programar_cita(
                id_cita=gestor.siguiente_codigo("CIT"),
                documento_paciente=_campo(datos, "documento"),
                id_profesional=_campo(datos, "id_profesional"),
                fecha_hora=fecha_hora,
                motivo=_campo(datos, "motivo"),
            )
            mensaje = f"Cita {cita.id_cita} programada."

        elif ruta == "/api/citas/atender":
            gestor.marcar_cita_atendida(_campo(datos, "id_cita"))
            mensaje = "Cita marcada como atendida."

        elif ruta == "/api/citas/cancelar":
            gestor.cancelar_cita(_campo(datos, "id_cita"))
            mensaje = "Cita cancelada y horario liberado."

        else:
            raise FileNotFoundError("Ruta no encontrada.")

        gestor.guardar_local()
        return {"mensaje": mensaje}


def crear_servidor(aplicacion: Aplicacion, puerto: int = PUERTO) -> ThreadingHTTPServer:
    """Crea el servidor HTTP escuchando únicamente en la propia computadora."""

    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            """No registra las peticiones en la terminal."""

        def _responder(self, estado: int, cuerpo: bytes, tipo: str) -> None:
            self.send_response(estado)
            self.send_header("Content-Type", f"{tipo}; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(cuerpo)

        def _json(self, datos: dict, estado: int = HTTPStatus.OK) -> None:
            cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
            self._responder(estado, cuerpo, "application/json")

        def _host_valido(self) -> bool:
            puerto_real = self.server.server_address[1]
            permitidos = (f"127.0.0.1:{puerto_real}", f"localhost:{puerto_real}")
            return self.headers.get("Host") in permitidos

        def _atender(self, accion) -> None:
            """Ejecuta una acción y traduce los errores a mensajes para la página."""
            if not self._host_valido():
                self._json({"error": "Acceso no permitido."}, HTTPStatus.FORBIDDEN)
                return
            try:
                with aplicacion.candado:
                    resultado = accion()
            except ErrorAcceso as error:
                self._json({"error": str(error)}, HTTPStatus.UNAUTHORIZED)
            except FileNotFoundError as error:
                self._json({"error": str(error)}, HTTPStatus.NOT_FOUND)
            except (ValueError, LookupError) as error:
                self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except OSError:
                self._json(
                    {"error": "No se pudo leer o guardar el archivo de datos."},
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            else:
                if resultado is not None:
                    self._json(resultado)

        def _token(self) -> str:
            return self.headers.get("X-Token", "")

        def do_GET(self) -> None:
            def accion():
                if self.path == "/":
                    self._responder(HTTPStatus.OK, RUTA_PAGINA.read_bytes(), "text/html")
                    return None
                if self.path == "/api/datos":
                    return aplicacion.listar(aplicacion.exigir_sesion(self._token()))
                raise FileNotFoundError("Ruta no encontrada.")

            self._atender(accion)

        def do_POST(self) -> None:
            def accion():
                tipo = self.headers.get("Content-Type", "")
                largo = int(self.headers.get("Content-Length", "0"))
                if not tipo.startswith("application/json") or not 0 <= largo <= TAMANO_MAXIMO:
                    raise ValueError("Solicitud no válida.")
                datos = json.loads(self.rfile.read(largo) or b"{}")
                if not isinstance(datos, dict):
                    raise ValueError("Solicitud no válida.")
                if self.path == "/api/entrar":
                    return aplicacion.entrar(datos)
                gestor = aplicacion.exigir_sesion(self._token())
                if self.path == "/api/salir":
                    aplicacion.salir()
                    return {"mensaje": "Sesión cerrada."}
                return aplicacion.ejecutar(gestor, self.path, datos)

            self._atender(accion)

    return ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)


def main() -> None:
    """Inicia el servidor y abre la página en el navegador."""
    try:
        servidor = crear_servidor(Aplicacion())
    except OSError:
        print(f"No se pudo usar el puerto {PUERTO}. ¿Ya está abierto SisSalud en otra ventana?")
        return
    direccion = f"http://127.0.0.1:{PUERTO}"
    print(f"SisSalud Simbal disponible en {direccion}")
    print("Para cerrar, presione Ctrl + C.")
    webbrowser.open(direccion)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor cerrado.")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
