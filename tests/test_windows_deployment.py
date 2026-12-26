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
