---
name: disponibilidad-turnos-cmo
description: Log in directly to the CMO portal API using credentials stored in macOS Keychain, query configured specialties and real appointment availability, and report future slots for configured doctors.
---

# Disponibilidad Turnos CMO

Use this skill when the user wants to check future appointment availability at Centro Médico Olivera (CMO) through the GM2 portal.

## Required run sequence

1. Read `config/targets.json` before querying. This local file is intentionally git-ignored because it may contain personal health preferences. If it is absent, ask the user to create it from `config/targets.example.json`, following [config/README.md](config/README.md). `specialties` contains requested specialties; `comparison_specialties` contains optional positive controls. An empty `doctors` list means include all doctors found under that specialty. Do not silently substitute other patients' filters or IDs.
2. Authenticate directly with `scripts/cmo_api.py` using the credential saved in this Mac's login Keychain. If the entry is missing or invalid, run `python3 scripts/cmo_credentials.py`; it collects the portal fields in local dialogs and hides the password field. Never ask the user to paste a password into chat, read Chrome's password database, or export passwords to CSV. The Keychain item is device-only and the credential is not stored in this repository.
3. Run the query orchestrator from the skill directory with `PYTHONPATH=scripts` (or add `scripts` to `sys.path`). Create one `CMOAPI` client with `from cmo_api import CMOAPI` and keep it in the same Python process as the API queries. The client POSTs to `/api/pacientes/loguear-portal`, holds the returned bearer/cookie only in process memory, and sends it with the API calls. Do not print, serialize, or persist the client, credential, or token. Do not use `--check-auth` as a separate login before a query run; that diagnostic discards the session when it exits.
4. This workflow uses direct HTTP calls only. Do not open Chrome, DevTools, Playwright, or the portal's availability UI. If Keychain access, login, or token acquisition fails, report the failed step and stop without querying availability or falling back to browser login.
5. Query specialty/provider data, resolve entries in both target lists, then query actual suggested availability for the requested future date range and the user's current portal filters. Always send `pagina: 0` for the initial `turnos-sugerir` request; omitting it can produce empty results even when future slots exist. When a comparison specialty is configured, use it as a control to check that the search path can return positive results. Use a small bounded retry for a transient connection failure.
6. Parse `TurnosDisponibles` from the API JSON and report each configured doctor-specialty pair as having returned slots or none for that exact query. Present the answer in a Markdown table with columns for role (requested/control), specialty, doctor, slot count/status, date and time(s), and branch/office. Use one row per doctor or date when that keeps the table readable. Include the date range and materially relevant eligibility filters.
7. For each fully successful run, append a compact local history entry with `scripts/record_cmo_run.py`. Keep raw API responses in a temporary directory and delete them when parsing and recording finish. Each entry records the date range, a hash of `query_defaults`, returned slot totals and per-doctor counts/next slot, the number of schedules returned by `get-all`, and schedule additions/removals/field changes. The comparison tracks selected `medicoHorarios` fields. It never stores the token, raw JSON, or patient filters. The private Markdown log retains at most 180 runs; a single state file containing the latest tracked schedule fields is overwritten on each run. The first run creates a baseline; it cannot reconstruct changes from before that baseline. Both files are git-ignored; consult `config/README.md` for their local storage and reset behavior.

## API contract

Base host: `https://api-portal.gm2.globalapp.ar`.

### Authentication

`scripts/cmo_credentials.py` stores `idcliente`, `tipodocumento`, `numerodocumento`, and `password` as one JSON value in the macOS login Keychain with `WhenUnlockedThisDeviceOnly` protection. Scheduled runs require the login Keychain to be unlocked. The Keychain helper sends the value over stdin to the Swift Security framework; credentials are not command-line arguments, repository files, or logs. `scripts/cmo_api.py` reads the item and POSTs to `/api/pacientes/loguear-portal`. The observed login response carries session credentials in the `Authorization` header and `token` cookie (and a refresh header); `CMOAPI` keeps them in memory and never prints them. For a real query run, instantiate `CMOAPI` once and reuse it for all calls in that same Python process. `--check-auth` is only a diagnostic that logs in and then discards the token.

### Resolve specialties and doctors

Call `POST /api/especialidades-servicios/get-all` using the portal's JSON body. In the observed request, `filters` and `includes` are themselves JSON-encoded strings. Read `servEsp` for specialty/service IDs and match each specialty's `medicoEspecialidads[].medico.id` and `.nombre` against the targets file.

This endpoint returns configured schedules (`medicoHorarios`), not reservable slots. Use it to resolve IDs and explain schedule patterns only. Do not infer availability from `fechavigdes`, `fechavighas`, weekday, `topesobreturnos`, or `liberar_dias`. The history recorder tracks these fields (and schedule time fields) to reveal when the portal changes its configuration; a change is a clue to investigate, not proof of when bookable turns are released.

### Query actual future slots

Call `GET /api/turnos-sugerir?query=<URL-encoded JSON>`. Build the query from the current portal form and target config. Relevant query fields observed:

- `origen` (normally `portal`)
- `especialidad: {id: ...}`
- `fechas: [start, end]`
- `medico: [doctor IDs]`
- `dias`, `sucursal`, `pagina` (set `pagina` to `0` on the initial request)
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
