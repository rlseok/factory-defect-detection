"""초기 설정 화면 서버 (http://127.0.0.1:8500, 표준 라이브러리만).

GET  /        설정 화면 (page.html)
GET  /state   진행 상태 JSON (화면이 1초마다 읽는다)
POST /start   설정 시작 / 다시 시도  {"video": true|false}
POST /launch  설정이 끝난 뒤 검사 화면 켜기  {"app": "dash"|"chat"|"live"} → {"url": ...}
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from first_run.steps import Runner, VIDEO_FILE, is_done

PAGE = Path(__file__).with_name('page.html')


def serve(port, on_ready=None, launch=None):
    runner = Runner()
    seen = [time.time()]               # 화면이 마지막으로 상태를 물은 시각
    if is_done():                      # 설정을 다시 연 경우: 끝난 상태로 보여 준다
        runner.status = 'done'
        for s in runner.steps.values():
            s['status'] = 'ok'

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):     # 창 없는 실행이라 콘솔 출력 안 함
            pass

        def _send(self, code, body, ctype='application/json; charset=utf-8'):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self):
            n = int(self.headers.get('Content-Length') or 0)
            try:
                return json.loads(self.rfile.read(n) or b'{}')
            except ValueError:
                return {}

        def do_GET(self):
            if self.path in ('/', '/index.html'):
                self._send(200, PAGE.read_bytes(), 'text/html; charset=utf-8')
            elif self.path == '/state':
                seen[0] = time.time()
                snap = runner.snapshot()
                snap['video_present'] = VIDEO_FILE.exists()
                self._send(200, snap)
            else:
                self._send(404, {'error': 'not found'})

        def do_POST(self):
            body = self._body()
            if self.path == '/start':
                self._send(200, {'started': runner.start(with_video=bool(body.get('video')))})
            elif self.path == '/launch':
                app = body.get('app', 'dash')
                if runner.status != 'done' or launch is None or app not in ('dash', 'chat', 'live'):
                    self._send(409, {'error': 'setup not finished'})
                    return
                url = launch(app)
                self._send(200, {'url': url})
                # 검사 화면이 열리면 설정 서버는 할 일이 없다 → 잠시 뒤 종료
                threading.Timer(20, httpd.shutdown).start()
            else:
                self._send(404, {'error': 'not found'})

    httpd = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    if on_ready:
        threading.Timer(0.3, on_ready).start()

    def watchdog():
        """설정이 진행 중이 아닌데 화면이 10분 동안 상태를 묻지 않으면 (창을 닫음) 서버를 끈다."""
        while True:
            time.sleep(30)
            if runner.status != 'running' and time.time() - seen[0] > 600:
                httpd.shutdown()
                return

    threading.Thread(target=watchdog, daemon=True).start()
    try:
        httpd.serve_forever()
    finally:
        runner.stop.set()
        httpd.server_close()
