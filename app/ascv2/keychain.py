"""Token de Hugging Face guardado en el llavero de macOS (nunca en texto plano).

Se usa la biblioteca ``keyring`` (backend nativo de macOS: Security.framework), que
no expone el token en la línea de comandos. En sistemas sin llavero (CI) se puede
pasar con la variable ``HF_TOKEN``.
"""

from __future__ import annotations

import os

SERVICE = "ASCV2-HuggingFace"
ACCOUNT = "hf_token"


def _keyring():
    try:
        import keyring  # type: ignore
        from keyring.errors import KeyringError  # noqa: F401
        return keyring
    except Exception:  # pragma: no cover - keyring siempre está en el entorno core
        return None


def get_token() -> str | None:
    env = os.environ.get("HF_TOKEN")
    if env:
        return env
    kr = _keyring()
    if kr is None:
        return None
    try:
        return kr.get_password(SERVICE, ACCOUNT)
    except Exception:
        return None


def set_token(token: str) -> None:
    token = token.strip()
    if not token.startswith("hf_") or len(token) < 20:
        raise ValueError("El token de Hugging Face empieza por «hf_». Cópialo entero desde huggingface.co/settings/tokens.")
    kr = _keyring()
    if kr is None:
        raise RuntimeError("No hay llavero disponible en este sistema.")
    kr.set_password(SERVICE, ACCOUNT, token)


def delete_token() -> None:
    kr = _keyring()
    if kr is None:
        return
    try:
        kr.delete_password(SERVICE, ACCOUNT)
    except Exception:
        pass


def has_token() -> bool:
    return bool(get_token())
