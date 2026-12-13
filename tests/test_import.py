import subprocess
import sys


def test_import_is_silent_and_exposes_pick():
    probe = (
        "import inspect, kino; "
        "assert list(inspect.signature(kino.pick).parameters) "
        "== ['client', 'model', 'query', 'films']"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == result.stderr == ""
