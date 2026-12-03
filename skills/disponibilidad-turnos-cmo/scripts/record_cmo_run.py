#!/usr/bin/env python3
"""Append a compact, private CMO run summary and tracked schedule-field changes."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = SKILL_DIR / "config/targets.json"
LOG_PATH = SKILL_DIR / "config/availability-history.md"
STATE_PATH = SKILL_DIR / "config/.availability-state.json"
MAX_RUNS = 180

TRACKED_KEYS = {
    "fechavigdes",
    "fechavighas",
    "topesobreturnos",
    "liberardias",
    "dia",
    "dias",
    "diasemana",
    "diaatencion",
    "weekday",
    "dayofweek",
    "horario",
    "horadesde",
    "horahasta",
    "horainicio",
    "horafin",
    "desde",
    "hasta",
}
TIME_KEYS = {
    "horadesde", "horahasta", "horainicio", "horafin", "desde", "hasta"
}


def normalize_key(key: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(key).casefold())


def normalize_name(value: Any) -> str:
    decomposed = unicodedata.normalize("NFKD", str(value).casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char)).strip()


def find_list_with_key(value: Any, wanted: str) -> list[Any] | None:
    if isinstance(value, dict):
        if isinstance(value.get(wanted), list):
            return value[wanted]
        for child in value.values():
            found = find_list_with_key(child, wanted)
            if found is not None:
                return found
    elif isinstance(value, list):
        for child in value:
            found = find_list_with_key(child, wanted)
            if found is not None:
                return found
    return None


def specialty_id(row: dict[str, Any]) -> int | None:
    for key in ("id", "idservEsp", "idservicio"):
        value = row.get(key)
        if value is not None:
            try:
                return int(value)
            except (TypeError, ValueError):
                pass
    return None


def load_schedule_records(payload: Any, targets: list[dict[str, Any]]) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]]]:
    rows = find_list_with_key(payload, "servEsp")
    if rows is None and isinstance(payload, list):
        rows = payload
    if not isinstance(rows, list):
        raise ValueError("get-all no contiene una lista servEsp.")

    by_id = {sid: row for row in rows if isinstance(row, dict) and (sid := specialty_id(row)) is not None}
    records: list[dict[str, Any]] = []
    for target in targets:
        sid = int(target["id"])
        service = by_id.get(sid)
        if service is None:
            raise ValueError(f"No se encontró la especialidad {target.get('name', sid)} (id={sid}) en get-all.")
        links = service.get("medicoEspecialidads") or service.get("medicoEspecialidad") or []
        if not isinstance(links, list):
            continue

        wanted_doctors = {int(d["id"]): d for d in target.get("doctors", [])}
        for link in links:
            if not isinstance(link, dict):
                continue
            doctor = link.get("medico") or {}
            if not isinstance(doctor, dict) or doctor.get("id") is None:
                continue
            doctor_id = int(doctor["id"])
            if wanted_doctors and doctor_id not in wanted_doctors:
                continue
            doctor_name = str(
                doctor.get("nombre") or doctor.get("nombreCompleto") or doctor.get("name")
                or wanted_doctors.get(doctor_id, {}).get("name") or f"Médico {doctor_id}"
            )
            schedules = (
                link.get("medicoHorarios") or link.get("medicoHorario")
                or doctor.get("medicoHorarios") or []
            )
            if isinstance(schedules, dict):
                schedules = [schedules]
            for position, schedule in enumerate(schedules if isinstance(schedules, list) else []):
                if not isinstance(schedule, dict):
                    continue
                fields = {
                    str(key): value
                    for key, value in schedule.items()
                    if normalize_key(key) in TRACKED_KEYS
                }
                branch = schedule.get("sucursal") or link.get("sucursal") or {}
                if not isinstance(branch, dict):
                    branch = {}
                if branch.get("id") is not None or schedule.get("idsucursal") is not None:
                    fields["sucursal_id"] = branch.get("id") or schedule.get("idsucursal")
                if schedule.get("consultorio") is not None:
                    fields["consultorio"] = schedule["consultorio"]
                time_identity = {
                    normalize_key(key): value
                    for key, value in schedule.items()
                    if normalize_key(key) in TIME_KEYS
                }
                identity_value = schedule.get("id")
                identity = (
                    f"schedule:{identity_value}" if identity_value is not None else
                    hashlib.sha256(json.dumps({
                        "branch": branch.get("id") or schedule.get("idsucursal"),
                        "room": schedule.get("consultorio"),
                        "times": time_identity,
                        "position": position,
                    }, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]
                )
                record_key = f"{sid}/{doctor_id}/{identity}"
                records.append({
                    "key": record_key,
                    "specialty_id": sid,
                    "specialty": str(service.get("nombre") or service.get("descripcion") or target.get("name", sid)),
                    "doctor_id": doctor_id,
                    "doctor": doctor_name,
                    "schedule_id": schedule.get("id"),
                    "branch_id": branch.get("id") or schedule.get("idsucursal"),
                    "fields": fields,
                })
    return by_id, records


def load_slots(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"No pude leer JSON válido desde {path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("TurnosDisponibles"), list):
        raise ValueError(f"{path} no contiene una lista TurnosDisponibles.")
    if not all(isinstance(item, dict) for item in data["TurnosDisponibles"]):
        raise ValueError(f"{path}: TurnosDisponibles contiene entradas que no son objetos.")
    return data["TurnosDisponibles"]


def slot_summary(slots: list[dict[str, Any]], doctors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unmatched: dict[str, list[dict[str, Any]]] = defaultdict(list)
    doctor_by_name = {normalize_name(d["name"]): d for d in doctors}
    for slot in slots:
        name = str(slot.get("profesional") or "(sin profesional)").strip()
        key = normalize_name(name)
        (by_name if key in doctor_by_name else unmatched)[key].append(slot)

    result = []
    for doctor in doctors:
        name = str(doctor["name"])
        matches = by_name.get(normalize_name(name), [])
        result.append({"doctor": name, "doctor_id": doctor.get("id"), "slots": len(matches), "next": next_slot(matches)})
    for group in unmatched.values():
        name = str(group[0].get("profesional") or "(sin profesional)")
        result.append({"doctor": name, "doctor_id": None, "slots": len(group), "next": next_slot(group)})
    return result


def next_slot(slots: list[dict[str, Any]]) -> str:
    if not slots:
        return "—"
    slot = min(slots, key=lambda item: (str(item.get("fecha", "")), str(item.get("hora", ""))))
    branch = str(slot.get("sucursal") or "—")
    room = str(slot.get("consultorio") or "—")
    location = " / ".join(part for part in (branch, room) if part != "—") or "—"
    return f"{slot.get('fecha', '—')} {slot.get('hora', '—')} ({location})"


def changed_schedule_rows(
    previous: dict[str, Any] | None,
    current: list[dict[str, Any]],
) -> tuple[str, list[str], dict[str, int]]:
    old_records = {row["key"]: row for row in (previous or {}).get("schedules", [])}
    new_records = {row["key"]: row for row in current}
    lines: list[str] = []
    stats = {
        "added": 0,
        "removed": 0,
        "changed_records": 0,
        "changed_fields": 0,
        "baseline_schedules": 0,
    }
    if previous is None:
        lines.append(f"Baseline inicial: {len(new_records)} horarios con campos rastreables.")
        for record in current:
            if record["fields"]:
                values = json.dumps(record["fields"], ensure_ascii=False, sort_keys=True)
                lines.append(f"- {record['specialty']} / {record['doctor']} (horario {record.get('schedule_id') or record['key']}): `{values}`")
        stats["baseline_schedules"] = len(new_records)
        return "baseline", lines, stats

    for key in sorted(new_records.keys() - old_records.keys()):
        record = new_records[key]
        lines.append(f"- Horario agregado: {record['specialty']} / {record['doctor']} (horario {record.get('schedule_id') or key}); campos `{json.dumps(record['fields'], ensure_ascii=False, sort_keys=True)}`.")
        stats["added"] += 1
    for key in sorted(old_records.keys() - new_records.keys()):
        record = old_records[key]
        lines.append(f"- Horario ya no devuelto: {record['specialty']} / {record['doctor']} (horario {record.get('schedule_id') or key}).")
        stats["removed"] += 1
    for key in sorted(old_records.keys() & new_records.keys()):
        old = old_records[key].get("fields", {})
        new = new_records[key].get("fields", {})
        changed_this_record = False
        for field in sorted(old.keys() | new.keys()):
            if old.get(field) != new.get(field):
                lines.append(f"- {new_records[key]['specialty']} / {new_records[key]['doctor']} (horario {new_records[key].get('schedule_id') or key}): `{field}` `{old.get(field, '∅')}` → `{new.get(field, '∅')}`.")
                stats["changed_fields"] += 1
                changed_this_record = True
        if changed_this_record:
            stats["changed_records"] += 1
    if not lines:
        lines.append("Sin cambios en horarios ni en los campos rastreados.")
    return "changes", lines, stats


def trim_log(existing: str) -> str:
    heading = "## Corrida "
    pieces = existing.split(heading)
    if len(pieces) <= MAX_RUNS + 1:
        return existing
    return pieces[0] + "".join(heading + part for part in pieces[-MAX_RUNS:])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--get-all", type=Path, required=True, help="Respuesta temporal de get-all")
    parser.add_argument("--slots", action="append", required=True, metavar="SPECIALTY_ID=PATH", help="JSON temporal de turnos-sugerir; repetir por especialidad")
    parser.add_argument("--start", required=True, help="Inicio del rango consultado")
    parser.add_argument("--end", required=True, help="Fin del rango consultado")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--log", type=Path, default=LOG_PATH)
    parser.add_argument("--state", type=Path, default=STATE_PATH)
    args = parser.parse_args()

    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        targets = config.get("specialties", []) + config.get("comparison_specialties", [])
        get_all = json.loads(args.get_all.read_text(encoding="utf-8"))
        _, schedules = load_schedule_records(get_all, targets)
        slot_paths = {}
        for item in args.slots:
            sid_text, separator, path_text = item.partition("=")
            if not separator:
                raise ValueError(f"--slots debe tener formato SPECIALTY_ID=PATH: {item}")
            slot_paths[int(sid_text)] = Path(path_text)
        expected_ids = {int(target["id"]) for target in targets}
        if expected_ids != set(slot_paths):
            raise ValueError("Debe proveerse exactamente un JSON de turnos-sugerir por especialidad configurada.")
        slot_data = {sid: load_slots(path) for sid, path in slot_paths.items()}
        previous = json.loads(args.state.read_text(encoding="utf-8")) if args.state.exists() else None
    except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError) as exc:
        print(f"No registré la corrida: {exc}", file=sys.stderr)
        return 2

    run_time = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    defaults = config.get("query_defaults", {})
    filter_hash = hashlib.sha256(json.dumps(defaults, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    role_by_id = {int(t["id"]): "Control" if t in config.get("comparison_specialties", []) else "Solicitada" for t in targets}
    specialties_by_id = {int(t["id"]): t for t in targets}

    lines = [
        f"## Corrida {run_time}",
        f"- Rango consultado: `{args.start}` a `{args.end}`.",
        f"- Especialidades: {len(targets)}; huella de filtros (`query_defaults`): `{filter_hash}`.",
        "- No se guardaron respuestas crudas ni datos del paciente.",
    ]
    slot_count = sum(len(slots) for slots in slot_data.values())
    specialties_with_slots = sum(bool(slots) for slots in slot_data.values())
    lines.extend([
        f"- Resultado API: {slot_count} turnos sugeridos; {specialties_with_slots}/{len(slot_data)} especialidades con al menos uno.",
        f"- Horarios de atención devueltos por `get-all`: {len(schedules)}.",
        "",
        "| Rol | Especialidad | Médico | Turnos | Próximo turno sugerido |",
        "|---|---|---|---:|---|",
    ])
    for sid, target in specialties_by_id.items():
        response_slots = slot_data[sid]
        service = next((r for r in find_list_with_key(get_all, "servEsp") or [] if isinstance(r, dict) and specialty_id(r) == sid), {})
        links = service.get("medicoEspecialidads") or service.get("medicoEspecialidad") or []
        doctors = []
        wanted = {int(d["id"]): d for d in target.get("doctors", [])}
        seen_doctors = set()
        for link in links if isinstance(links, list) else []:
            doctor = link.get("medico") or {} if isinstance(link, dict) else {}
            if not isinstance(doctor, dict) or doctor.get("id") is None:
                continue
            did = int(doctor["id"])
            if wanted and did not in wanted:
                continue
            if did in seen_doctors:
                continue
            seen_doctors.add(did)
            doctors.append({"id": did, "name": str(doctor.get("nombre") or doctor.get("nombreCompleto") or doctor.get("name") or wanted.get(did, {}).get("name") or f"Médico {did}")})
        if wanted:
            for did, doctor in wanted.items():
                if did not in {d["id"] for d in doctors}:
                    doctors.append({"id": did, "name": doctor["name"]})
        grouped = slot_summary(response_slots, doctors)
        service_name = str(service.get("nombre") or service.get("descripcion") or target.get("name", sid))
        for doctor in grouped or [{"doctor": "Todos", "slots": 0, "next": "—"}]:
            lines.append(f"| {role_by_id[sid]} | {service_name} | {doctor['doctor']} | {doctor['slots']} | {doctor['next']} |")
    lines.extend(["", "### Cambios en horarios configurados", ""])
    change_kind, changes, change_stats = changed_schedule_rows(previous, schedules)
    if change_kind == "baseline":
        lines.append(
            "Resumen de comparación: línea de base con "
            f"{change_stats['baseline_schedules']} horarios rastreados; no hay corrida previa."
        )
    else:
        lines.append(
            "Resumen de comparación: "
            f"{change_stats['added']} horarios agregados, "
            f"{change_stats['removed']} retirados, "
            f"{change_stats['changed_records']} con cambios "
            f"({change_stats['changed_fields']} campos modificados)."
        )
    lines.append("")
    lines.extend(changes)
    lines.append("")

    args.log.parent.mkdir(parents=True, exist_ok=True)
    prefix = "# Historial compacto de disponibilidad CMO\n\n> Solo conserva resúmenes y campos de horario seleccionados. Retención máxima: 180 corridas.\n\n"
    existing = args.log.read_text(encoding="utf-8") if args.log.exists() else prefix
    if not existing.startswith("# Historial compacto"):
        existing = prefix + existing
    next_log = trim_log(existing + "\n" + "\n".join(lines))
    temporary_log = args.log.with_suffix(args.log.suffix + ".tmp")
    temporary_log.write_text(next_log, encoding="utf-8")
    temporary_log.replace(args.log)

    args.state.parent.mkdir(parents=True, exist_ok=True)
    next_state = {"version": 1, "last_run": run_time, "schedules": schedules}
    temporary_state = args.state.with_suffix(args.state.suffix + ".tmp")
    temporary_state.write_text(json.dumps(next_state, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    temporary_state.replace(args.state)
    print(f"Registro agregado a {args.log}; se conservarán como máximo {MAX_RUNS} corridas. Campos de horario: {len(schedules)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
