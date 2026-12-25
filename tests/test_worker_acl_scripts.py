from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_provisioning_has_three_boundaries_and_no_current_user_grant():
    text = (ROOT / "scripts" / "provision_art_worker.ps1").read_text(encoding="utf-8")
    assert "$RuntimeRoot" in text
    assert ':(OI)(CI)(RX)' in text
    assert ':(OI)(CI)(R)' in text
    assert ':(OI)(CI)(M)' in text
    assert 'USERDOMAIN\\$env:USERNAME' in text


def test_verifier_runs_effective_write_probes():
    text = (ROOT / "scripts" / "verify_art_worker_acl.ps1").read_text(encoding="utf-8")
    assert "Set-Content" in text and "WRITE_DENIED" in text
    assert "Get-Credential" in text and "Start-Process" in text
    assert "RedirectStandardOutput" in text and "ConvertFrom-Json" in text
    assert "existing_permit" in text and "existing_executable" in text
    assert "WRITE_ALLOWED" in text and "PASS: effective worker write checks passed" in text
    assert "missing field $key" in text
    assert "PermitFile does not exist" in text and "ExecutableFile does not exist" in text
    assert "VerifyCurrentIdentity" in text


def test_provisioning_removes_inheritance_but_preserves_recovery():
    text = (ROOT / "scripts" / "provision_art_worker.ps1").read_text(encoding="utf-8")
    assert "/inheritance:r" in text
    assert 'SYSTEM:(OI)(CI)(F)' in text and 'Administrators:(OI)(CI)(F)' in text
