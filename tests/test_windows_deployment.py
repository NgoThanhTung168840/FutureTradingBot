from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_deployment_is_no_order_and_requires_admin_worker():
    text = (ROOT / 'scripts' / 'deploy_art_worker.ps1').read_text(encoding='utf-8')
    assert 'WindowsBuiltInRole]::Administrator' in text
    assert 'Get-LocalUser' in text and 'Get-LocalGroupMember' in text
    assert 'orders_sent=0' in text and 'network_calls -ne 0' in text
    assert 'signed Demo preflight' in text
    assert 'verify_art_worker_acl.ps1' in text


def test_deployment_copies_actual_python_artifact_not_exe_assumption():
    text = (ROOT / 'scripts' / 'deploy_art_worker.ps1').read_text(encoding='utf-8')
    assert 'art_execution_host.py' in text
    assert 'art_worker.exe' not in text
    assert 'run_host_selftest.cmd' in text


def test_deployment_uses_explicit_python_and_validates_json():
    text = (ROOT / 'scripts' / 'deploy_art_worker.ps1').read_text(encoding='utf-8')
    assert '$PythonRuntimeRoot' in text and 'ProgramData\\FutureTradingPython' in text
    assert 'Set-Content -LiteralPath $runner -Value $cmdContent' in text
    assert '$LASTEXITCODE' not in text
    for field in ('passed', 'orders_sent', 'network_calls', 'protected_root', 'child_exit_code'):
        assert field in text
    assert '$text = Get-Content $out -Raw' in text and 'ConvertFrom-Json' in text
    assert 'ProbeScript' in text and 'verify_art_worker_acl.ps1' in text
    assert 'C:\\Windows\\System32' in (text + (ROOT / 'scripts' / 'verify_art_worker_acl.ps1').read_text(encoding='utf-8'))
    assert '$errFile' in (text + (ROOT / 'scripts' / 'verify_art_worker_acl.ps1').read_text(encoding='utf-8')) and 'ExitCode' in (text + (ROOT / 'scripts' / 'verify_art_worker_acl.ps1').read_text(encoding='utf-8'))
    verify = (ROOT / 'scripts' / 'verify_art_worker_acl.ps1').read_text(encoding='utf-8')
    assert '-NonInteractive -ExecutionPolicy Bypass' in verify
    assert 'Start-Process cmd.exe' in text
    assert '-WorkingDirectory' in text and 'deployment_selftest.err' in text
