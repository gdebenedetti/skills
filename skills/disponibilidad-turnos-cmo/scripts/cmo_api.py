#!/usr/bin/env python3
"""CMO API client with credentials and session tokens kept in process memory."""

import argparse
import http.cookiejar
import json
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

SERVICE = "disponibilidad-turnos-cmo.login"
ACCOUNT = "cmo-paciente"
API_BASE = "https://api-portal.gm2.globalapp.ar"
LOGIN_PATH = "/api/pacientes/loguear-portal"
KEYCHAIN_HELPER = Path(__file__).with_name("cmo_keychain.swift")


class CMOAPIError(RuntimeError):
    """Sanitized error that never includes response bodies or credentials."""


def _read_credentials() -> dict:
    result = subprocess.run(
        ["/usr/bin/swift", str(KEYCHAIN_HELPER), "read", SERVICE, ACCOUNT],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise CMOAPIError("No se pudo leer la credencial del Keychain.")
    try:
        credentials = json.loads(result.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise CMOAPIError("La entrada CMO de Keychain no tiene el formato esperado.") from None
    required = ("idcliente", "tipodocumento", "numerodocumento", "password")
    if not isinstance(credentials, dict) or any(not credentials.get(k) for k in required):
        raise CMOAPIError("La entrada CMO de Keychain está incompleta.")
    return credentials


class CMOAPI:
    """Authenticated API session. Do not print or serialize this object."""

    def __init__(self) -> None:
        self._cookies = http.cookiejar.CookieJar()
        self._opener = build_opener(HTTPCookieProcessor(self._cookies))
        self._headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": "https://portal.gm2.globalapp.ar",
            "Referer": "https://portal.gm2.globalapp.ar/",
        }
        self.login_status = 0
        self.authorization_header_present = False
        self.refresh_header_present = False
        self.token_cookie_present = False
        self._login()

    def _open_json(self, request: Request) -> dict | list:
        try:
            with self._opener.open(request, timeout=30) as response:
                raw = response.read()
        except HTTPError as error:
            error.read()
            raise CMOAPIError(f"La API respondió HTTP {error.code}.") from None
        except URLError:
            raise CMOAPIError("No se pudo conectar con la API de CMO.") from None
        except TimeoutError:
            raise CMOAPIError("Se agotó el tiempo de espera de la API de CMO.") from None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise CMOAPIError("La API devolvió una respuesta que no es JSON válido.") from None

    def _login(self) -> None:
        credentials = _read_credentials()
        payload = json.dumps(credentials, ensure_ascii=False).encode("utf-8")
        del credentials
        request = Request(
            API_BASE + LOGIN_PATH,
            data=payload,
            method="POST",
            headers=self._headers,
        )
        del payload
        try:
            with self._opener.open(request, timeout=30) as response:
                self.login_status = response.status
                authorization = response.headers.get("Authorization", "")
                self.authorization_header_present = bool(authorization)
                self.refresh_header_present = bool(response.headers.get("X-Refresh-Token"))
                response.read()
        except HTTPError as error:
            error.read()
            self.login_status = error.code
            raise CMOAPIError(f"El login de CMO respondió HTTP {error.code}.") from None
        except URLError:
            raise CMOAPIError("No se pudo conectar con el login de CMO.") from None
        except TimeoutError:
            raise CMOAPIError("Se agotó el tiempo de espera del login de CMO.") from None

        token_cookies = [cookie for cookie in self._cookies if cookie.name == "token"]
        self.token_cookie_present = bool(token_cookies)
        if authorization:
            self._headers["Authorization"] = (
                authorization if authorization.lower().startswith("bearer ") else f"Bearer {authorization}"
            )
        if not self.authorization_header_present and not self.token_cookie_present:
            raise CMOAPIError("El login respondió sin una credencial de sesión reconocible.")

    def post_json(self, path: str, payload: dict) -> dict | list:
        request = Request(
            API_BASE + path,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers=self._headers,
        )
        return self._open_json(request)

    def suggest(self, query: dict) -> dict | list:
        encoded_query = json.dumps(query, ensure_ascii=False, separators=(",", ":"))
        url = API_BASE + "/api/turnos-sugerir?" + urlencode({"query": encoded_query})
        request = Request(url, method="GET", headers=self._headers)
        return self._open_json(request)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-auth", action="store_true", help="prueba el login y muestra solo metadatos")
    args = parser.parse_args()
    if not args.check_auth:
        parser.error("usa --check-auth o importa CMOAPI desde tu script de consulta")
    if sys.platform != "darwin":
        print("Este flujo requiere macOS y su Keychain.")
        return 2
    try:
        client = CMOAPI()
    except CMOAPIError as error:
        print(str(error))
        return 1
    print(f"login_http_status={client.login_status}")
    print(f"authorization_header_present={str(client.authorization_header_present).lower()}")
    print(f"refresh_header_present={str(client.refresh_header_present).lower()}")
    print(f"token_cookie_present={str(client.token_cookie_present).lower()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
