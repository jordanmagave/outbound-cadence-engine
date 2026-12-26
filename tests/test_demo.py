import pytest

from cadence import demo


def test_the_demo_runs(capsys: pytest.CaptureFixture[str]) -> None:
    demo.main()

    out = capsys.readouterr().out
    assert '"mode": "DRY_RUN"' in out
    assert "Acme School: Draft · Email 1 · D+0 · 2026-11-16" in out
    assert "Beta Clinic: finding waiting for human review" in out
    assert '"d4"' in out
