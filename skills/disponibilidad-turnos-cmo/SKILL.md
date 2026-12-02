---
name: disponibilidad-turnos-cmo
description: Log in to the CMO portal through the user's Chrome session, read the session token, query configured specialties and real appointment availability, and report future slots for configured doctors.
---

# Disponibilidad Turnos CMO

Use this skill when the user wants to check future appointment availability at Centro Médico Olivera (CMO) through the GM2 portal.

## Required run sequence

1. Read `config/targets.json` before querying. This local file is intentionally git-ignored because it may contain personal health preferences. If it is absent, ask the user to create it from `config/targets.example.json` and fill in the requested specialty and optional doctor IDs/names. `specialties` contains requested specialties; `comparison_specialties` contains optional positive controls. An empty `doctors` list means include all doctors found under that specialty. Do not silently substitute other patients' filters or IDs.
2. Open Chrome and navigate to `https://portal.gm2.globalapp.ar/`, the portal entry/login page. Reuse an already authenticated session if present. If logged out, let Chrome autofill its saved credentials and submit the normal login form. Never read, save, or expose the saved password. If login requires an OTP, CAPTCHA, or unavailable credential, hand the browser to the user.
3. After successful login, obtain the current session token from a real portal API request in Chrome DevTools Network. Prefer the `Authorization: Bearer ...` request header. If needed, trigger only the read-only “Consultar Citas Disponibles” action to create a request. Do not click Confirmar, book, cancel, or change a turn.
4. Keep the token only in the current run, use it to call the API below, and redact it from all output. Do not place it in this skill, config, scripts, saved responses, shell history, or reports. The portal issues the token; do not mint/sign a JWT or invent a login endpoint. If the browser's authenticated request cannot be inspected, use the portal UI fallback when available; ask the user for a fresh cURL only if neither direct API access nor the authenticated UI can complete the lookup.
5. Query specialty/provider data, resolve entries in both target lists, then query actual suggested availability for the requested future date range and the user's current portal filters. When a comparison specialty is configured, use it as a control to check that the search path can return positive results. Use a small bounded retry for a transient connection failure.
6. If the terminal cannot resolve or reach the API host while the authenticated portal is working, continue in Chrome: select each configured specialty, leave the professional as “Todos” when its `doctors` list is empty, preserve the same date range and advanced filters, and click only “Consultar Citas Disponibles”. Treat the returned table or “No se encontraron datos” message as the availability result for those exact filters. Do not stop after a terminal DNS failure.
7. Parse `TurnosDisponibles` when the JSON response is available, and report each configured doctor-specialty pair as having returned slots or none for that exact query. When using the UI fallback, read the availability table and say that the result came from the portal UI. Present the answer in a Markdown table with columns for role (requested/control), specialty, doctor, slot count/status, date and time(s), and branch/office. Use one row per doctor or date when that keeps the table readable. Include the date range and materially relevant eligibility filters.

## API contract

Base host: `https://api-portal.gm2.globalapp.ar`.

### Resolve specialties and doctors

Call `POST /api/especialidades-servicios/get-all` using the portal's JSON body. In the observed request, `filters` and `includes` are themselves JSON-encoded strings. Read `servEsp` for specialty/service IDs and match each specialty's `medicoEspecialidads[].medico.id` and `.nombre` against the targets file.

This endpoint returns configured schedules (`medicoHorarios`), not reservable slots. Use it to resolve IDs and explain schedule patterns only. Do not infer availability from `fechavigdes`, `fechavighas`, weekday, `topesobreturnos`, or `liberar_dias`.

### Query actual future slots

Call `GET /api/turnos-sugerir?query=<URL-encoded JSON>`. Build the query from the current portal form and target config. Relevant query fields observed:

- `origen` (normally `portal`)
- `especialidad: {id: ...}`
- `fechas: [start, end]`
- `medico: [doctor IDs]`
- `dias`, `sucursal`, `pagina`
- `checkRestrictions`, `idplancobertura`, `idcobertura`
- `sexoPaciente`, `edadPaciente`, `turnoPresencial`

Preserve the portal's current patient eligibility, plan, coverage, branch, modality, restriction, and date filters; ask the user if a needed value is not available. Do not reuse health or coverage details from an old request as a default.

The actual slot list is `TurnosDisponibles`. Parse `fecha`, `hora`, `profesional`, `especialidad`, `sucursal`, and `consultorio`. An empty list means no slot was suggested for that doctor/specialty, date range, and filters; it does not mean the doctor has no availability outside them. The response also has `paginaActual`; do not assume it is a total-page count. Follow pagination only as indicated by the portal behavior.

## Parsing and reporting

Use `scripts/summarize_turnos.py` to turn a saved `turnos-sugerir` response into a Markdown table grouped by professional, specialty, date, and time. It accepts `--doctor` and `--specialty` substring filters, plus `--role` and `--date-range` labels; run `--help` for usage. When a target query returns an empty array, it emits a zero-slot row for that target and range.

The parser expects the JSON shape `{"TurnosDisponibles": [...]}`. If the portal UI is the only available path, use its visible availability table directly; do not fabricate a JSON file from the UI message.

For each specialty in both configured lists, first resolve its doctors from `get-all`; if `doctors` is non-empty, restrict the comparison to those configured doctors. Query actual availability with their doctor IDs. Report control results separately from requested specialties and use them to distinguish “no slots found for these filters” from a broken query path. Keep these two data types separate in the answer:

- schedule configured in `medicoHorarios`;
- appointment slots returned by `TurnosDisponibles`.

Save raw responses only if the user asks, and keep them local. They can contain sensitive scheduling or patient context; redact patient identifiers from summaries unless needed to answer the request.
