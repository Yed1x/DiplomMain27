"""Однокнопочный локальный запуск. Сетевые загрузки не требуются."""

from pathlib import Path
import os
import sys
import webbrowser
import zipfile
import urllib.request

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
if sys.version_info < (3, 10):
    raise SystemExit("Требуется Python 3.10 или новее")
lib = ROOT / ".runtime"
if not (lib / ".ready").exists():
    print("Подготовка Django из локальных пакетов…", flush=True)
    lib.mkdir(exist_ok=True)
    for wheel in sorted((ROOT / "wheels").glob("*.whl")):
        with zipfile.ZipFile(wheel) as package:
            package.extractall(lib)
    (lib / ".ready").touch()
sys.path.insert(0, str(lib))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "settings")

import django
from django.core.management import call_command
from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler
from django.core.wsgi import get_wsgi_application

django.setup()
if "--dean" in sys.argv:
    call_command("migrate", interactive=False, verbosity=0)
    call_command("seed")
    print("Задайте пароль для входа admin. Введите его дважды, от 10 до 128 символов.")
    print("При вводе символы не отображаются.", flush=True)
    call_command("changepassword", "admin")
    print("Теперь войдите с логином admin и новым паролем.", flush=True)
    sys.exit(0)

if "--replay" in sys.argv:
    position = sys.argv.index("--replay") + 1
    if position >= len(sys.argv):
        raise SystemExit("Укажите JSON-файл после --replay")
    call_command("study", replay=Path(sys.argv[position]))
    sys.exit(0)
if "--test" in sys.argv:
    call_command("test", "sport", interactive=False, verbosity=2)
    sys.exit(0)

address = "127.0.0.1"
port = int(os.getenv("TEMPO_PORT", "8765"))
url = f"http://{address}:{port}/"
try:
    with urllib.request.urlopen(url + "static/logo.svg", timeout=1) as response:
        if response.read(1024) == (ROOT / "static/logo.svg").read_bytes():
            print("Темп уже работает", url)
            if "--no-browser" not in sys.argv:
                webbrowser.open(url)
            sys.exit(0)
except OSError:
    pass

with ThreadedWSGIServer((address, port), WSGIRequestHandler) as server:
    call_command("migrate", interactive=False, verbosity=0)
    call_command("seed")
    server.set_app(get_wsgi_application())
    print(f"Темп · {url}\nДля остановки нажмите Ctrl+C в этом окне.", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
