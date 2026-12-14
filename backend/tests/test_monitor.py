from pathlib import Path

from app.detection.injection.monitor import mode
from app.risk_engine.signals import extract_signals


def test_monitor_only(monkeypatch):
    monkeypatch.delenv("AGENTSHIELD_TEXT_MODEL", raising=False)
    monkeypatch.delenv("AGENTSHIELD_SHADOW_MODEL", raising=False)
    call = {"tool": "read_order", "arguments": {"message": "Where is my order?"}}
    baseline = extract_signals(**call)
    monkeypatch.setenv(
        "AGENTSHIELD_SHADOW_MODEL",
        str(Path(__file__).resolve().parents[1] / "app/detection/injection/review.json"),
    )
    result = extract_signals(**call)
    assert mode() == "monitor"
    observed = [s for s in result.signals if s.name == "injection_monitor"]
    assert len(observed) == 1 and observed[0].points == 0
    assert [s for s in result.signals if s not in observed] == baseline.signals
    assert result.injection_score == baseline.injection_score
