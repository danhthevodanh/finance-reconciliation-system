"""Write a short note for each payment exception, for the person following it up.

Three ways to run it, set in config/data_policy.toml or with --provider:

- none    (default) rule-based notes, no AI, nothing leaves the machine
- ollama  a local model through Ollama, data stays on this machine
- api     an OpenAI-compatible API, refused unless the policy allows external AI

Whatever the provider, rows go through governance.prepare() first, and the
model's notes are mapped back to real agent IDs only here, locally.
"""
import argparse
import json
import os
import urllib.request
from pathlib import Path

import pandas as pd

from governance import audit, check_allowed, load_policy, prepare

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "output"

RULE_NOTES = {
    "MISSING_PAYMENT": "No payment found. Confirm whether it was held on purpose before paying {exp_net:,} VND.",
    "DUPLICATE_PAYMENT": "Paid {payments} times. Stop or recover {difference:,} VND paid twice.",
    "TAX_NOT_WITHHELD": "Tax of {exp_pit:,} VND was not withheld. Recover it or correct the tax declaration.",
    "DEBT_NOT_OFFSET": "Debt of {exp_offset:,} VND was not recovered from the commission. Recover it or add it to the reminder list.",
    "AMOUNT_MISMATCH": "Paid {difference:+,} VND against the system. Check the commission calculation and any manual change.",
    "UNEXPECTED_PAYMENT": "Payment with no commission behind it. Find who approved it.",
}

PROMPT = (
    "You help a payments accountant. For each row, write one short sentence saying what to check "
    "next. Keep the agent_id token exactly as given. Answer as JSON: a list of objects with keys "
    "agent_id and note. Rows:\n{rows}"
)


def rule_notes(exceptions: pd.DataFrame) -> pd.DataFrame:
    notes = [RULE_NOTES[r["reason_code"]].format(**r) for r in exceptions.to_dict("records")]
    return pd.DataFrame({"agent_id": exceptions["agent_id"].values, "note": notes})


def _post(url: str, body: dict, headers: dict, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def ask_model(prompt: str, provider: str, policy: dict, post=_post) -> str:
    ai = policy["ai"]
    if provider == "ollama":
        r = post(ai["ollama_url"].rstrip("/") + "/api/generate",
                 {"model": ai["ollama_model"], "prompt": prompt, "stream": False, "format": "json"}, {})
        return r["response"]
    key = os.environ.get(ai["api_key_env"], "")
    if not key:
        raise RuntimeError(f"set the {ai['api_key_env']} environment variable to use provider 'api'")
    r = post(ai["api_url"], {"model": ai["api_model"], "messages": [{"role": "user", "content": prompt}]},
             {"Authorization": f"Bearer {key}"})
    return r["choices"][0]["message"]["content"]


def model_notes(exceptions: pd.DataFrame, provider: str, policy: dict, post=_post) -> pd.DataFrame:
    check_allowed(provider, policy)
    safe, mapping = prepare(exceptions, policy)
    rows = safe.to_json(orient="records")
    prompt = PROMPT.format(rows=rows)
    audit(policy, provider, prompt, list(safe.columns), len(safe), "sent")
    text = ask_model(prompt, provider, policy, post)
    data = json.loads(text)
    if isinstance(data, dict):  # some models wrap the list
        data = next((v for v in data.values() if isinstance(v, list)), [])
    out = pd.DataFrame(data, columns=["agent_id", "note"])
    out["agent_id"] = out["agent_id"].map(mapping)  # back to real IDs, locally
    return out.dropna(subset=["agent_id"])


def main(argv: list[str] | None = None) -> pd.DataFrame:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--provider", choices=["none", "ollama", "api"])
    args = ap.parse_args(argv)
    policy = load_policy()
    provider = args.provider or policy["ai"]["provider"]

    check = pd.read_csv(OUT / "agent_payment_check.csv")
    agents = pd.read_csv(ROOT / "data" / "raw" / "agents.csv")
    exc = check[check["reason_code"] != "MATCHED"].merge(agents[["agent_id", "channel"]], on="agent_id", how="left")
    exc["channel"] = exc["channel"].fillna("Unknown")  # keep exceptions for agents missing from the master file
    if provider == "none":
        audit(policy, provider, "", [], 0, "local rules only")
        notes = rule_notes(exc)
    else:
        try:
            notes = model_notes(exc, provider, policy)
        except Exception as err:  # policy refusals included
            audit(policy, provider, "", [], 0, f"refused or failed: {type(err).__name__}")
            raise
    notes.to_csv(OUT / "exception_notes.csv", index=False)
    print(f"{len(notes)} exception notes written with provider '{provider}'")
    return notes


if __name__ == "__main__":
    main()
