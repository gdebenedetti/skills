---
name: disponibilidad-turnos-cmo
description: Log in to the CMO portal through the user's Chrome session, read the session token, query configured specialties and real appointment availability, and report future slots for configured doctors.
---

# Disponibilidad Turnos CMO

Use this skill when the user wants to check future appointment availability at Centro Médico Olivera (CMO) through the GM2 portal.

## Required run sequence

1. Read `config/targets.json` before querying. This local file is intentionally git-ignored because it may contain personal health preferences. If it is absent, ask the user to create it from `config/targets.example.json`, following [config/README.md](config/README.md). `specialties` contains requested specialties; `comparison_specialties` contains optional positive controls. An empty `doctors` list means include all doctors found under that specialty. Do not silently substitute other patients' filters or IDs.
2. Take control of the user's existing Chrome profile with the computer-use browser tools. Navigate to `portal_url` from the config, or `https://portal.gm2.globalapp.ar/` if it is absent, and open the portal login page. If the session is already authenticated, continue; otherwise use Chrome's saved-credential autofill and submit the normal login form. Never read, save, or expose the saved password. If login requires an OTP, CAPTCHA, or unavailable credential, hand the browser to the user.
3. Do not start any API query until the authenticated session token has been obtained. After login, capture it from a real request made by the portal in that Chrome session, using the browser's Network/DevTools inspection or equivalent browser request inspection. Prefer the `Authorization: Bearer ...` header. If needed, trigger only a read-only portal action to generate a request; do not confirm, book, cancel, or change an appointment. If Chrome control or token inspection times out, reacquire the Chrome tab/session and retry once. If it still fails, report that authentication/token capture failed and stop without querying availability.
4. Keep the token only in the current run, use it to call the API below, and redact it from all output. Do not place it in this skill, config, scripts, saved responses, shell history, or reports. The portal issues the token; do not mint/sign a JWT or invent a login endpoint. If an authenticated request cannot be inspected, do not substitute an old token or skip authentication; stop and report the exact blocker.
5. Query specialty/provider data, resolve entries in both target lists, then query actual suggested availability for the requested future date range and the user's current portal filters. When a comparison specialty is configured, use it as a control to check that the search path can return positive results. Use a small bounded retry for a transient connection failure.
6. Use Chrome only to authenticate and capture/renew the token. Run all specialty and appointment availability lookups through the documented direct HTTP calls and scripts below; do not use the portal's availability interface as a fallback. If the API host, session, or script fails, report the exact failed step and stop rather than silently switching to UI lookup.
7. Parse `TurnosDisponibles` from the API JSON and report each configured doctor-specialty pair as having returned slots or none for that exact query. Present the answer in a Markdown table with columns for role (requested/control), specialty, doctor, slot count/status, date and time(s), and branch/office. Use one row per doctor or date when that keeps the table readable. Include the date range and materially relevant eligibility filters.
8. For each fully successful run, append a compact local history entry with `scripts/record_cmo_run.py`. Keep raw API responses in a temporary directory and delete them when parsing and recording finish. Each entry records the date range, a hash of `query_defaults`, returned slot totals and per-doctor counts/next slot, the number of schedules returned by `get-all`, and schedule additions/removals/field changes. The comparison tracks selected `medicoHorarios` fields. It never stores the token, raw JSON, or patient filters. The private Markdown log retains at most 180 runs; a single state file containing the latest tracked schedule fields is overwritten on each run. The first run creates a baseline; it cannot reconstruct changes from before that baseline. Both files are git-ignored; consult `config/README.md` for their local storage and reset behavior.

## API contract

Base host: `https://api-portal.gm2.globalapp.ar`.

### Resolve specialties and doctors

Call `POST /api/especialidades-servicios/get-all` using the portal's JSON body. In the observed request, `filters` and `includes` are themselves JSON-encoded strings. Read `servEsp` for specialty/service IDs and match each specialty's `medicoEspecialidads[].medico.id` and `.nombre` against the targets file.

This endpoint returns configured schedules (`medicoHorarios`), not reservable slots. Use it to resolve IDs and explain schedule patterns only. Do not infer availability from `fechavigdes`, `fechavighas`, weekday, `topesobreturnos`, or `liberar_dias`. The history recorder tracks these fields (and schedule time fields) to reveal when the portal changes its configuration; a change is a clue to investigate, not proof of when bookable turns are released.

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

The parser expects the JSON shape `{"TurnosDisponibles": [...]}`. If an API response is missing or invalid, report that failure and stop; do not switch to portal UI availability lookup or fabricate a JSON file.

After all specialty queries and parsing succeed, run `scripts/record_cmo_run.py --get-all <temporary-get-all.json> --slots <specialty-id>=<temporary-slots.json> ... --start <range-start> --end <range-end>`. Pass one `--slots` argument for each specialty in both configured lists. The recorder appends to private `config/availability-history.md`, updates private `config/.availability-state.json` for change comparisons, and trims history to 180 runs. Never commit these two files or any raw response.

For each specialty in both configured lists, first resolve its doctors from `get-all`; if `doctors` is non-empty, restrict the comparison to those configured doctors. Query actual availability with their doctor IDs. Report control results separately from requested specialties and use them to distinguish “no slots found for these filters” from a broken query path. Keep these two data types separate in the answer:

- schedule configured in `medicoHorarios`;
- appointment slots returned by `TurnosDisponibles`.

Do not archive raw responses. Temporary local files needed for parsing and recording are allowed, but delete them at the end of the run. Raw data can contain sensitive scheduling or patient context; redact patient identifiers from the user-facing summary unless needed to answer the request.
