#!/usr/bin/env python3
"""Limpieza única (31-dic-2026): quita los tokens de ZSky de data/estado.json.

Uso (desde la raíz del proyecto, una sola vez):
    python3 scripts/limpiar_tokens_estado.py

Qué hace:
  - Pone data/estado.json -> "zsky_sesion" en {} (sin access_token ni
    refresh_token), para que el archivo que el robot sube a GitHub ya no
    exponga credenciales.
  - NO imprime ningún token. Solo dice cuántas claves quitó.
  - No toca videos_publicados ni ninguna otra parte del estado.

Nota importante: esto limpia el archivo ACTUAL. Los commits antiguos de
GitHub conservan el historial; por eso el proveedor ya guarda la sesión en
config/zsky_sesion.json (ignorado por Git) y la próxima sesión ZSky será
nueva. Si el repositorio es público, considera ponerlo privado o aceptar
que la sesión anónima vieja caduque sola (no volver a usar esos valores).
"""
import json
import os
import sys

RUTA = os.path.join("data", "estado.json")


def main() -> int:
    if not os.path.exists(RUTA):
        print(f"No existe {RUTA}; nada que limpiar.")
        return 0
    with open(RUTA, "r", encoding="utf-8") as f:
        estado = json.load(f)
    sesion = estado.get("zsky_sesion") or {}
    quitadas = [k for k in ("access_token", "refresh_token") if sesion.get(k)]
    estado["zsky_sesion"] = {}
    with open(RUTA, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2)
    if quitadas:
        print(f"Limpio: se quitaron de estado.json las claves {', '.join(quitadas)}.")
        print("Súbelo a GitHub (commit) y la sesión ZSky nueva vivirá solo en tu PC.")
    else:
        print("Limpio: estado.json ya no tenía tokens de ZSky.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
