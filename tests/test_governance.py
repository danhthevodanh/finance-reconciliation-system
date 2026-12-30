import copy
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ai_assist  # noqa: E402
from governance import PolicyError, check_allowed, load_policy, prepare  # noqa: E402

POLICY = load_policy()
ROWS = pd.DataFrame({
    "agent_id": ["AG0001", "AG0002"],
    "agent_name": ["Nguyen An", "Tran Binh"],
    "bank_account": ["SYN-12345678", "SYN-87654321"],
    "channel": ["Agency", "Telesales"],
    "reason_code": ["TAX_NOT_WITHHELD", "MISSING_PAYMENT"],
    "exp_net": [4_500_000, 900_000], "paid_net": [5_000_000, 0], "difference": [500_000, -900_000],
    "exp_pit": [500_000, 0], "paid_pit": [0, 0], "exp_offset": [0, 0], "paid_offset": [0, 0],
    "payments": [1, 0], "gross_commission": [5_000_000, 900_000],
})


def test_default_policy_is_local_only():
    assert POLICY["ai"]["provider"] == "none"
    assert POLICY["ai"]["allow_external_ai"] is False


def test_restricted_columns_are_removed_and_ids_are_tokens():
    safe, mapping = prepare(ROWS, POLICY)
    assert not set(safe.columns) & {"agent_name", "bank_account"}
    text = safe.to_json()
    assert "AG0001" not in text and "Nguyen" not in text and "SYN-" not in text
    assert set(mapping.values()) == {"AG0001", "AG0002"}


def test_external_api_is_refused_unless_the_policy_allows_it():
    with pytest.raises(PolicyError):
        check_allowed("api", POLICY)
    check_allowed("ollama", POLICY)  # localhost is fine
    remote = copy.deepcopy(POLICY)
    remote["ai"]["ollama_url"] = "http://gpu-box.example.com:11434"
    with pytest.raises(PolicyError):
        check_allowed("ollama", remote)
    allowed = copy.deepcopy(POLICY)
    allowed["ai"]["allow_external_ai"] = True
    check_allowed("api", allowed)


def test_local_model_only_sees_tokens_and_notes_map_back(tmp_path, monkeypatch):
    seen = {}

    def fake_post(url, body, headers):
        seen["url"], seen["prompt"] = url, body["prompt"]
        rows = json.loads(body["prompt"].split("Rows:\n", 1)[1])
        return {"response": json.dumps([{"agent_id": r["agent_id"], "note": "check it"} for r in rows])}

    policy = copy.deepcopy(POLICY)
    policy["audit"]["log_path"] = str(tmp_path / "audit.jsonl")
    notes = ai_assist.model_notes(ROWS, "ollama", policy, post=fake_post)

    assert seen["url"].startswith("http://localhost:11434")
    assert "AG0001" not in seen["prompt"] and "Nguyen" not in seen["prompt"]
    assert sorted(notes["agent_id"]) == ["AG0001", "AG0002"]
    log = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert log[-1]["decision"] == "sent" and log[-1]["external"] is False
    assert "agent_name" not in log[-1]["columns_sent"]


def test_rule_notes_need_no_model():
    notes = ai_assist.rule_notes(ROWS)
    assert notes.loc[0, "note"].startswith("Tax of 500,000 VND")


def test_tokens_use_a_random_salt_unless_one_is_set(monkeypatch):
    monkeypatch.delenv("AI_PSEUDO_SALT", raising=False)
    a, _ = prepare(ROWS, POLICY)
    b, _ = prepare(ROWS, POLICY)
    assert a["agent_id"].tolist() != b["agent_id"].tolist()
    monkeypatch.setenv("AI_PSEUDO_SALT", "team-secret")
    c, _ = prepare(ROWS, POLICY)
    d, _ = prepare(ROWS, POLICY)
    assert c["agent_id"].tolist() == d["agent_id"].tolist()
