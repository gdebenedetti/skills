#!/usr/bin/env python3
"""Securely provision the CMO login in this Mac's Keychain."""

import json
import subprocess
import sys
from pathlib import Path

SERVICE = "disponibilidad-turnos-cmo.login"
ACCOUNT = "cmo-paciente"
KEYCHAIN_HELPER = Path(__file__).with_name("cmo_keychain.swift")


def _escape_applescript(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _prompt(label: str, default: str = "", hidden: bool = False) -> str:
    script = (
        f'text returned of (display dialog "{_escape_applescript(label)}" '
        f'default answer "{_escape_applescript(default)}"'
    )
    if hidden:
        script += " with hidden answer)"
    else:
        script += ")"
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    value = result.stdout
    return value[:-1] if value.endswith("\n") else value


def _store(value: bytes) -> None:
    result = subprocess.run(
        ["/usr/bin/swift", str(KEYCHAIN_HELPER), "store", SERVICE, ACCOUNT],
        input=value,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("Keychain write failed")


def main() -> int:
    if sys.platform != "darwin":
        print("Este flujo requiere macOS y su Keychain.")
        return 2

    try:
        idcliente = _prompt("ID de cliente del portal (idcliente)").strip()
        tipodocumento = _prompt("Tipo de documento tal como lo acepta el portal").strip()
        numerodocumento = _prompt("Número de documento").strip()
        password = _prompt("Contraseña del portal (campo oculto)", hidden=True)
    except subprocess.CalledProcessError:
        print("Configuración cancelada; no se guardó ninguna credencial.")
        return 2

    if not idcliente.isdigit() or not tipodocumento or not numerodocumento or not password:
        print("Faltan datos; no se guardó ninguna credencial.")
        return 2

    payload = json.dumps(
        {
            "idcliente": int(idcliente),
            "tipodocumento": tipodocumento,
            "numerodocumento": numerodocumento,
            "password": password,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    del password
    try:
        _store(payload)
    except RuntimeError:
        del payload
        print("No se pudo guardar la credencial en Keychain.")
        return 1
    del payload
    print("Credencial guardada en el Keychain de inicio de sesión de esta Mac.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
