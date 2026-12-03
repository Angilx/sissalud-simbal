"""Cifrado del archivo local y control de acceso por contraseña."""

from __future__ import annotations
import base64
import hashlib
import json
import os
import secrets
import tempfile
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken

FORMATO_CIFRADO = "sissalud-cifrado-v1"
LONGITUD_MINIMA_CLAVE = 8

# Credenciales de ingreso al sistema. La contraseña no se escribe en el código:
# solo se guarda su huella scrypt para compararla.
USUARIO_SISTEMA = "Ingeniero"
_SAL_ACCESO = bytes.fromhex("ff4ccc687e7e5eb28dc06aa1ba5d51d7")
_HUELLA_CLAVE = bytes.fromhex(
    "7dfd6711b6baaf47417dd74666aa1092d0aef00fab65e3922ef309090e965371"
)


class ErrorAcceso(PermissionError):
    """Se lanza cuando falta la contraseña o es incorrecta."""


def verificar_credenciales(usuario: str, clave: str) -> bool:
    """Comprueba el usuario y la contraseña de ingreso."""
    huella = hashlib.scrypt(
        clave.encode("utf-8"), salt=_SAL_ACCESO, n=2**14, r=8, p=1, dklen=32
    )
    usuario_correcto = secrets.compare_digest(
        usuario.strip().encode("utf-8"), USUARIO_SISTEMA.encode("utf-8")
    )
    clave_correcta = secrets.compare_digest(huella, _HUELLA_CLAVE)
    return usuario_correcto and clave_correcta


def validar_clave_nueva(clave: str) -> None:
    """Exige una longitud mínima al crear la contraseña del sistema."""
    if len(clave.strip()) < LONGITUD_MINIMA_CLAVE:
        raise ValueError(
            f"La contraseña debe tener al menos {LONGITUD_MINIMA_CLAVE} caracteres."
        )


def estado_archivo(ruta: str | Path) -> str:
    """Indica si el archivo de datos es 'nuevo', 'cifrado' o 'sin_cifrar'."""
    ruta = Path(ruta)
    if not ruta.exists():
        return "nuevo"
    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("El archivo de datos está dañado.") from error
    if isinstance(contenido, dict):
        if contenido.get("formato") == FORMATO_CIFRADO:
            return "cifrado"
        if "pacientes" in contenido:
            return "sin_cifrar"
    raise ValueError("El archivo de datos no tiene un formato válido.")


class CofreLocal:
    """Lee y escribe un archivo cifrado con una llave derivada de la contraseña."""

    def __init__(self, ruta: str | Path, clave: str) -> None:
        self._ruta = Path(ruta)
        self._clave = clave
        self._sal: bytes | None = None
        self._llave: bytes | None = None

    def _derivar_llave(self, sal: bytes) -> bytes:
        """Deriva la llave de cifrado con scrypt (lento a propósito)."""
        llave = hashlib.scrypt(
            self._clave.encode("utf-8"), salt=sal, n=2**14, r=8, p=1, dklen=32
        )
        return base64.urlsafe_b64encode(llave)

    def leer(self) -> dict:
        """Descifra el archivo. Falla si la contraseña es incorrecta."""
        try:
            envoltura = json.loads(self._ruta.read_text(encoding="utf-8"))
            sal = bytes.fromhex(envoltura["sal"])
            cifrado = envoltura["datos"].encode("ascii")
        except (KeyError, TypeError, AttributeError, ValueError) as error:
            raise ValueError("El archivo de datos está dañado.") from error

        llave = self._derivar_llave(sal)
        try:
            texto = Fernet(llave).decrypt(cifrado)
        except InvalidToken as error:
            raise ErrorAcceso("Contraseña incorrecta o archivo de datos alterado.") from error

        self._sal, self._llave = sal, llave
        return json.loads(texto.decode("utf-8"))

    def escribir(self, datos: dict) -> None:
        """Cifra y guarda los datos reemplazando el archivo de forma segura."""
        if self._llave is None:
            if estado_archivo(self._ruta) == "cifrado":
                self.leer()  # Nunca sobrescribir sin comprobar antes la contraseña
            else:
                validar_clave_nueva(self._clave)
                self._sal = secrets.token_bytes(16)
                self._llave = self._derivar_llave(self._sal)

        texto = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        envoltura = {
            "formato": FORMATO_CIFRADO,
            "sal": self._sal.hex(),
            "datos": Fernet(self._llave).encrypt(texto).decode("ascii"),
        }

        # Se escribe en un temporal y luego se reemplaza, para no dejar archivos a medias
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporal = tempfile.mkstemp(dir=self._ruta.parent, suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
                json.dump(envoltura, archivo)
            os.replace(temporal, self._ruta)
        finally:
            if os.path.exists(temporal):
                os.remove(temporal)
