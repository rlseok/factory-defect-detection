"""바로가기에서 실행하는 런처 (창 없이 pythonw 로 실행).

    pythonw launcher.py dash    대시보드   (http://localhost:8501)
    pythonw launcher.py chat    채팅       (http://localhost:8503)
    pythonw launcher.py live    실시간 검사 (http://localhost:8505, 영상 서버 8506 은 화면이 켠다)
    pythonw launcher.py setup   초기 설정 화면을 다시 연다 (http://127.0.0.1:8500)
    pythonw launcher.py stop    켜 둔 검사 화면 서버를 모두 끈다 (Ollama 는 그대로)

초기 설정이 끝나지 않았으면 어떤 화면을 고르든 초기 설정 화면부터 연다.
표준 라이브러리만 쓴다 (초기 설정 전에도 돌아야 하므로).
"""
import json
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

from first_run import steps

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'outputs'
SERVERS = OUT / '.servers.json'
APPS = {
    'dash': ('app.py', 8501),
    'chat': ('app_chat.py', 8503),
    'live': ('app_live.py', 8505),
}
SETUP_PORT = 8500


def _up(url, timeout=2):
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except Exception:  # noqa: BLE001
        return False


def _servers():
    try:
        return json.loads(SERVERS.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _save_servers(d):
    OUT.mkdir(parents=True, exist_ok=True)
    SERVERS.write_text(json.dumps(d), encoding='utf-8')


def start_app(app):
    """Ollama 와 Streamlit 서버를 (꺼져 있으면) 켜고, 화면 주소를 돌려준다."""
    script, port = APPS[app]
    url = f'http://localhost:{port}/'
    health = f'http://localhost:{port}/_stcore/health'
    steps.start_ollama()
    if not _up(health):
        (OUT / 'logs').mkdir(parents=True, exist_ok=True)
        if app == 'live':
            (OUT / 'live').mkdir(parents=True, exist_ok=True)
        log = open(OUT / 'logs' / f'{app}.log', 'a', encoding='utf-8')  # noqa: SIM115 — 자식 프로세스가 계속 쓴다
        p = subprocess.Popen([steps.python_exe(), '-m', 'streamlit', 'run', script, '--server.port', str(port),
                              '--server.headless', 'true', '--browser.gatherUsageStats', 'false'],
                             cwd=str(ROOT), stdout=log, stderr=log, creationflags=steps.NO_WINDOW)
        d = _servers()
        d[app] = p.pid
        _save_servers(d)
    return url


def open_when_ready(app):
    """서버가 뜨는 10~30초 동안 '여는 중' 페이지를 먼저 보여 주고, 준비되면 화면으로 넘어간다."""
    url = start_app(app)
    page = OUT / f'.opening_{app}.html'
    page.write_text(OPENING_HTML.replace('__URL__', url), encoding='utf-8')
    webbrowser.open(page.as_uri())


def stop_all():
    for app, pid in _servers().items():
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(pid)], capture_output=True, creationflags=steps.NO_WINDOW)
    _save_servers({})


def run_setup():
    url = f'http://127.0.0.1:{SETUP_PORT}/'
    if _up(url + 'state'):                 # 이미 열려 있음 (설정 진행 중) → 창만 다시 연다
        webbrowser.open(url)
        return
    from first_run.server import serve
    serve(SETUP_PORT, on_ready=lambda: webbrowser.open(url), launch=start_app)


OPENING_HTML = """<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>여는 중…</title>
<style>body{font-family:'Malgun Gothic',sans-serif;background:#F2F4F6;color:#191F28;display:grid;place-items:center;height:100vh;margin:0}
.c{text-align:center}.s{width:40px;height:40px;border:4px solid #D1D6DB;border-top-color:#3182F6;border-radius:50%;
animation:r 1s linear infinite;margin:0 auto 16px}@keyframes r{to{transform:rotate(360deg)}}p{color:#6B7684}</style></head>
<body><div class="c"><div class="s"></div><h2>검사 화면을 여는 중입니다</h2><p>처음 켤 때는 10~30초 걸립니다.</p></div>
<script>const u='__URL__';(function poll(){fetch(u,{mode:'no-cors'}).then(()=>location.replace(u)).catch(()=>setTimeout(poll,1000))})();</script>
</body></html>"""


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'dash'
    if cmd == 'stop':
        stop_all()
    elif cmd == 'setup' or not steps.is_done():
        run_setup()
    elif cmd in APPS:
        open_when_ready(cmd)
    else:
        raise SystemExit(f'알 수 없는 명령: {cmd} (dash | chat | live | setup | stop)')


if __name__ == '__main__':
    main()
