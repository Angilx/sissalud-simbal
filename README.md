# SisSalud Simbal

Módulo de software libre y local para el registro de pacientes, programación de citas y generación de reportes del **Centro de Salud de Simbal** (Trujillo, La Libertad). Es un proyecto académico y se usa con datos ficticios.

## Requisitos
Python 3.10 o superior. Instalar las dependencias una sola vez (necesita internet):

```bash
python -m pip install -r requirements.txt
```

Después el sistema funciona sin internet.

## Ejecución
Desde la carpeta del proyecto:

```bash
python web.py      # Página web en http://127.0.0.1:8000
python main.py     # Menú en consola
pytest -v          # Pruebas automatizadas
```

La consola y la página web piden usuario y contraseña. El usuario es `Ingeniero`; la contraseña la entrega el equipo.

Si aparece que el archivo de datos se creó con otra contraseña, hay que borrar `datos_simbal.json` (se pierden los registros guardados).

Use la página web **o** la consola, no ambas a la vez, porque cada una guardaría encima de los cambios de la otra.

## Datos de demostración
Si el sistema está vacío, al ingresar se cargan 15 pacientes, 6 profesionales y 20 citas **inventados** (`src/datos_demo.py`). Las fechas se calculan respecto al día de la primera carga. Si ya existen registros, no se agrega nada; para volver a cargarlos hay que borrar `datos_simbal.json`.

## Estructura del proyecto
- `src/modelos.py`: Clases `Persona`, `Paciente`, `ProfesionalSalud` y `Cita`.
- `src/fabrica.py`: Patrón *Factory* (`FabricaEntidades`) para validación y creación de entidades.
- `src/gestor.py`: Registros sin duplicados, reglas de citas y persistencia local.
- `src/seguridad.py`: Cifrado del archivo de datos y verificación de la contraseña.
- `src/datos_demo.py`: Datos inventados para la demostración.
- `src/reportes.py`: Reportes mensuales y por especialidad con `filter`, `map` y `reduce`.
- `main.py`: Menú en consola.
- `web.py` e `interfaz/index.html`: Servidor local y página web.
- `test/`: Pruebas automatizadas con `pytest`.

## Reglas principales
- No se permiten pacientes ni profesionales repetidos por documento.
- No se programan citas en el pasado ni dos citas activas de un profesional en la misma fecha y hora.
- Una cita se marca como atendida desde el día en que está programada.
- Solo las citas programadas pueden atenderse o cancelarse.

## Protección de datos (Ley N.° 29733)
- El documento y el teléfono se guardan como hash SHA-256 con salt y se muestran enmascarados.
- El archivo de datos completo se cifra (Fernet) con una llave derivada de la contraseña mediante scrypt.
- La página web solo acepta conexiones desde la misma computadora, cierra la sesión tras 15 minutos sin actividad y bloquea un minuto tras 5 intentos de ingreso fallidos.

## Limitaciones conocidas
- Hay un solo usuario con una contraseña fija y sencilla, apta solo para demostración: no existen roles, cambio de contraseña ni registro de auditoría.
- El control de cruces compara la hora exacta; no considera la duración de la consulta.
- No se pueden editar ni eliminar registros, ni se registra el consentimiento del paciente.
- No se ha validado con el personal del establecimiento ni está preparado para uso en red.
