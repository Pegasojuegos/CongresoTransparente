from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_documentacion_tiene_cobertura_completa():
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "verificar_documentacion.py"),
            "--db",
            str(ROOT / "transparencia.db"),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Cobertura documental:" in result.stdout
    assert "100.0%" in result.stdout
