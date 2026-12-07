# Configuración local

1. Copiá `targets.example.json` como `targets.json` en esta carpeta.
2. Reemplazá el ID y el nombre de ejemplo por las especialidades que quieras consultar.
3. Guardá el archivo y ejecutá la skill. No compartas ni publiques `targets.json`.
4. En macOS, guardá el acceso al portal en el Keychain de inicio de sesión con `python3 scripts/cmo_credentials.py`. Los campos se ingresan en diálogos locales; la contraseña no se escribe en el chat ni en archivos del repositorio. El elemento usa protección `WhenUnlockedThisDeviceOnly`, así que debe configurarse de nuevo en otra Mac. Las corridas programadas requieren que el Keychain de inicio de sesión esté desbloqueado.

## Campos

- `portal_url`: dirección de inicio de sesión del portal. Si falta, se usa el portal CMO/GM2 predeterminado.
- `specialties`: especialidades solicitadas. Cada elemento tiene `id`, `name` y `doctors`.
- `comparison_specialties`: especialidades opcionales para comprobar que la consulta puede devolver resultados. Usa la misma estructura que `specialties`.
- `doctors`: lista opcional de profesionales `{ "id": 123, "name": "Nombre del médico" }`. Si queda vacía, se incluyen todos los médicos asociados a esa especialidad.

Los IDs deben corresponder a los del portal; no uses `null` del ejemplo como un ID válido. Si no conocés un ID, dejá la configuración pendiente y resolvelo desde los datos de especialidades del portal.

Este repositorio ignora `targets.json` para no versionar preferencias personales. Al instalar la skill en otro lugar, comprobá las reglas de exclusión de Git de ese proyecto antes de guardar datos personales en ese archivo.

La autenticación se hace con un POST directo al endpoint de login del portal. El token de sesión solo vive en memoria durante la corrida; no se almacena en Keychain ni en el historial. Chrome y sus archivos de contraseñas no se consultan.

## Historial local de cambios

Después de una corrida exitosa, la skill agrega un resumen a `availability-history.md` y mantiene `.availability-state.json` como comparación con la corrida anterior. Ambos archivos son privados e ignorados por Git. El Markdown conserva hasta 180 corridas; el JSON de estado se reemplaza en cada corrida. No se guardan las respuestas JSON completas, el token ni los filtros personales.

Cada entrada registra fecha y rango consultado, una huella de los filtros generales, cantidades de turnos sugeridos por médico y especialidad, horarios devueltos por `get-all` y un resumen de horarios agregados, retirados o modificados. También detalla cambios en campos seleccionados de `medicoHorarios`, como `fechavigdes`, `fechavighas`, días, `topesobreturnos`, `liberar_dias` y horas. Esos cambios son pistas para investigar la liberación de turnos, no una predicción ni una confirmación de disponibilidad.

El espacio ocupado es pequeño y acotado al resumen más el último estado. Para revisarlo localmente, ejecutá `du -h availability-history.md .availability-state.json` desde esta carpeta. Se pueden borrar ambos archivos para liberar espacio; al borrar `.availability-state.json`, la próxima corrida iniciará una nueva línea de base y no comparará con el estado anterior. La primera corrida también crea una línea de base, no un historial retroactivo.
