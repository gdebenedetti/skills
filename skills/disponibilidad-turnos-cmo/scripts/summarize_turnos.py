#!/usr/bin/env python3
"""Summarize a GM2 /api/turnos-sugerir JSON response without credentials."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def load_slots(path: Path) -> tuple[list[dict[str, Any]], Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"No pude leer JSON válido desde {path}: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("TurnosDisponibles"), list):
        raise ValueError("El JSON no contiene una lista TurnosDisponibles.")

    slots = payload["TurnosDisponibles"]
    if not all(isinstance(slot, dict) for slot in slots):
        raise ValueError("TurnosDisponibles contiene elementos que no son objetos JSON.")
    return slots, payload.get("paginaActual")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response", type=Path, help="Archivo JSON guardado de turnos-sugerir")
    parser.add_argument("--doctor", help="Filtrar por fragmento del nombre del profesional")
    parser.add_argument("--specialty", help="Filtrar por fragmento de la especialidad")
    parser.add_argument("--role", default="Solicitada", help="Etiqueta para la tabla, por ejemplo Solicitada o Control")
    parser.add_argument("--date-range", help="Rango consultado, para incluirlo en la tabla")
    args = parser.parse_args()

    try:
        all_slots, page_marker = load_slots(args.response)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2

    doctor_filter = args.doctor.casefold() if args.doctor else None
    specialty_filter = args.specialty.casefold() if args.specialty else None
    slots = [
        slot
        for slot in all_slots
        if (doctor_filter is None or doctor_filter in str(slot.get("profesional", "")).casefold())
        and (specialty_filter is None or specialty_filter in str(slot.get("especialidad", "")).casefold())
    ]

    print(f"Rango consultado: {args.date_range or 'no indicado en el archivo'}")
    print(f"Turnos devueltos: {len(slots)}")
    print()
    print("| Rol | Especialidad | Médico | Fecha | Horarios sugeridos | Cantidad | Sucursal / consultorio |")
    print("|---|---|---|---|---|---:|---|")
    if not slots:
        print(
            f"| {args.role} | {args.specialty or '—'} | {args.doctor or 'Todos'} | — | "
            "Sin turnos sugeridos | 0 | — |"
        )
        if page_marker is not None:
            print(f"\n`paginaActual` informado por el endpoint: {page_marker} (significado no asumido).")
        return 0

    groups: dict[tuple[str, str, str, str, str], set[str]] = {}
    for slot in slots:
        doctor = str(slot.get("profesional") or "(sin profesional)")
        specialty = str(slot.get("especialidad") or "(sin especialidad)")
        day = str(slot.get("fecha") or "(sin fecha)")
        branch = str(slot.get("sucursal") or "—")
        office = str(slot.get("consultorio") or "—")
        key = (doctor, specialty, day, branch, office)
        groups.setdefault(key, set()).add(str(slot.get("hora") or "(sin hora)"))

    for (doctor, specialty, day, branch, office), times in sorted(groups.items()):
        time_list = ", ".join(sorted(times))
        location = " / ".join(value for value in (branch, office) if value != "—") or "—"
        print(f"| {args.role} | {specialty} | {doctor} | {day} | {time_list} | {len(times)} | {location} |")

    if page_marker is not None:
        print(f"\n`paginaActual` informado por el endpoint: {page_marker} (significado no asumido).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
