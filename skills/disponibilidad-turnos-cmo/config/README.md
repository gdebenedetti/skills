# Configuración local

1. Copiá `targets.example.json` como `targets.json` en esta carpeta.
2. Reemplazá el ID y el nombre de ejemplo por las especialidades que quieras consultar.
3. Guardá el archivo y ejecutá la skill. No compartas ni publiques `targets.json`.

## Campos

- `portal_url`: dirección de inicio de sesión del portal. Si falta, se usa el portal CMO/GM2 predeterminado.
- `specialties`: especialidades solicitadas. Cada elemento tiene `id`, `name` y `doctors`.
- `comparison_specialties`: especialidades opcionales para comprobar que la consulta puede devolver resultados. Usa la misma estructura que `specialties`.
- `doctors`: lista opcional de profesionales `{ "id": 123, "name": "Nombre del médico" }`. Si queda vacía, se incluyen todos los médicos asociados a esa especialidad.

Los IDs deben corresponder a los del portal; no uses `null` del ejemplo como un ID válido. Si no conocés un ID, dejá la configuración pendiente y resolvelo desde los datos de especialidades del portal.

Este repositorio ignora `targets.json` para no versionar preferencias personales. Al instalar la skill en otro lugar, comprobá las reglas de exclusión de Git de ese proyecto antes de guardar datos personales en ese archivo.
