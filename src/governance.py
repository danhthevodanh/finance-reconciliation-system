"""Apply the data policy before any row is shown to an AI model.

- Restricted columns (names, bank accounts, tax codes) are always removed.
- Identifiers are replaced with stable tokens, so the model never sees a real ID.
- Only columns on the allow-list survive.
- Sending to an outside provider is refused unless the policy allows it.
- Every request, allowed or refused, is written to an audit log with a hash
  of exactly what was sent, but not the data itself.
"""
import hashlib
import hmac
import json
import os
import secrets
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


class PolicyError(RuntimeError):
    """Raised when a request would break the data policy."""


def load_policy(path: Path | None = None) -> dict:
    with open(path or ROOT / "config" / "data_policy.toml", "rb") as f:
        return tomllib.load(f)


def _token(value: str, salt: bytes) -> str:
    return "T" + hmac.new(salt, str(value).encode(), hashlib.sha256).hexdigest()[:10]


def prepare(df: pd.DataFrame, policy: dict, salt: bytes | None = None) -> tuple[pd.DataFrame, dict[str, str]]:
    """Return the rows that may be sent, and the token map kept on this machine."""
    cols = policy["columns"]
    # A fixed salt would let anyone rebuild tokens for known IDs. Without AI_PSEUDO_SALT,
    # use a random salt for this run only: the token map lives in memory and is not reused.
    if salt is None:
        env = os.environ.get("AI_PSEUDO_SALT")
        salt = env.encode() if env else secrets.token_bytes(32)
    keep = [c for c in df.columns if c in cols["allowed"] and c not in cols["restricted"]]
    out = df[keep].head(policy["ai"]["max_rows_per_request"]).copy()
    mapping: dict[str, str] = {}
    for c in cols["pseudonymize"]:
        if c in out.columns:
            for v in out[c].astype(str).unique():
                mapping[_token(v, salt)] = v
            out[c] = out[c].astype(str).map(lambda v: _token(v, salt))
    return out, mapping


def is_external(provider: str, policy: dict) -> bool:
    if provider == "none":
        return False
    if provider == "ollama":
        host = urlparse(policy["ai"]["ollama_url"]).hostname or ""
        return host not in {"localhost", "127.0.0.1", "::1"}
    return True


def check_allowed(provider: str, policy: dict) -> None:
    if is_external(provider, policy) and not policy["ai"]["allow_external_ai"]:
        raise PolicyError(
            f"provider '{provider}' would send data off this machine, and "
            "allow_external_ai is false in config/data_policy.toml")


def audit(policy: dict, provider: str, payload: str, columns: list[str], rows: int, decision: str) -> None:
    path = ROOT / policy["audit"]["log_path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    endpoint = {"ollama": policy["ai"]["ollama_url"], "api": policy["ai"]["api_url"]}.get(provider, "")
    record = {
        "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "provider": provider,
        "endpoint_host": urlparse(endpoint).hostname if endpoint else None,
        "external": is_external(provider, policy),
        "decision": decision,
        "rows": rows,
        "columns_sent": columns,
        "payload_sha256": hashlib.sha256(payload.encode()).hexdigest(),
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
