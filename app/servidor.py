"""Mantém o sistema ligado em segundo plano no computador local, sem janela.

Quem usa é o sempre-ligado.bat. Na VPS esse papel é do Gunicorn, não deste arquivo.
"""
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PORTA = int(os.environ.get("PORTA", 5000))
WINDOWS = os.name == "nt"
PARAR, REGISTRO = RAIZ / "instance" / "parar.txt", RAIZ / "instance" / "servidor.log"


def ligado():
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORTA)) == 0


def _python():
    exe = Path(sys.executable)
    return str(exe.with_name("python.exe")) if exe.name.lower() == "pythonw.exe" else str(exe)


def _abrir(saida, *args):
    ambiente = {**os.environ, "FLASK_APP": "app", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1",
                "PYTHONPYCACHEPREFIX": str(RAIZ / ".venv" / "cache")}
    extra = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {"start_new_session": True}
    return subprocess.Popen([_python(), "-m", *args], cwd=RAIZ, env=ambiente, stdin=subprocess.DEVNULL, stdout=saida,
                            stderr=subprocess.STDOUT, **extra)


def _encerrar(processo):
    """O recarregamento automático usa dois processos: encerra os dois."""
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(processo.pid), "/T", "/F"], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        os.killpg(processo.pid, signal.SIGTERM)
    processo.wait(10)


def _componentes(saida):
    pedido, feito = RAIZ / "requirements.txt", RAIZ / ".venv" / "instalado.txt"
    if feito.exists() and feito.read_bytes() != pedido.read_bytes():
        if _abrir(saida, "pip", "install", "-q", "-r", str(pedido)).wait() == 0:
            feito.write_bytes(pedido.read_bytes())


def manter():
    if ligado():
        return
    REGISTRO.parent.mkdir(exist_ok=True)
    PARAR.unlink(missing_ok=True)
    with open(REGISTRO, "wb") as saida:
        while True:
            _componentes(saida)
            _abrir(saida, "flask", "db", "upgrade").wait()
            processo = _abrir(saida, "flask", "run", "--port", str(PORTA), "--reload")
            while processo.poll() is None:
                time.sleep(1)
                if PARAR.exists():
                    _encerrar(processo)
                    PARAR.unlink(missing_ok=True)
                    return
            time.sleep(5)  # caiu: liga de novo
            if PARAR.exists():
                PARAR.unlink(missing_ok=True)
                return


def parar():
    if ligado():
        PARAR.write_text("parar", encoding="ascii")
        for _ in range(15):
            time.sleep(1)
            if not ligado():
                break
        PARAR.unlink(missing_ok=True)
    return 1 if ligado() else 0


def esperar():
    for _ in range(60):
        if ligado():
            return 0
        time.sleep(1)
    return 1


if __name__ == "__main__":
    acao = sys.argv[1] if len(sys.argv) > 1 else "manter"
    acoes = {"manter": manter, "parar": parar, "esperar": esperar, "ligado": lambda: 0 if ligado() else 1}
    sys.exit(acoes[acao]())
