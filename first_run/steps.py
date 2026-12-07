"""첫 실행 설정: PyTorch · 파이썬 라이브러리 · Ollama · Qwen 모델을 내려받아 설치한다 (한 번만).

표준 라이브러리만 쓴다 — 아직 아무 패키지도 설치되지 않은 상태에서 돌아야 하기 때문.
끊기면 다시 실행할 때 이미 끝난 단계는 건너뛰고, 내려받던 파일은 이어서 받는다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'
STATE_FILE = OUT / '.setup_state.json'
LOG_FILE = OUT / 'logs' / 'setup.log'

OLLAMA_API = 'http://127.0.0.1:11434'        # Ollama 는 IPv4 에서만 듣는다 ('localhost' 는 IPv6 를 먼저 시도할 수 있음)
OLLAMA_SETUP_URL = 'https://ollama.com/download/OllamaSetup.exe'
VIDEO_URL = 'https://github.com/rlseok/hackathon-ai-agent/releases/download/live-video-v1/pcb_conveyor.mp4'
VIDEO_FILE = ROOT / 'videos' / 'pcb_conveyor.mp4'
LLM = os.environ.get('DEFECT_LLM', 'qwen3:8b')
TORCH_INDEX = {
    'cu128': 'https://download.pytorch.org/whl/cu128',   # Turing(RTX 20) 이후 ~ Blackwell(RTX 50)
    'cu126': 'https://download.pytorch.org/whl/cu126',   # Pascal(GTX 10) 등 이전 세대
    'cpu': 'https://download.pytorch.org/whl/cpu',
}
CHECK_IMPORTS = 'import torch, torchvision, ultralytics, streamlit, docx, openpyxl, mammoth, yaml, ollama, pandas, cv2'
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

STEP_IDS = ['gpu', 'torch', 'packages', 'ollama', 'model', 'video', 'check']


class SetupError(Exception):
    """화면이 3개 언어로 보여 줄 수 있게 문구 대신 키를 들고 다니는 오류 (page.html 의 T 참고)."""

    def __init__(self, key, *args):
        super().__init__(key, *args)
        self.key, self.args_ = key, [str(a) for a in args]

    def detail(self):
        return [self.key, *self.args_]


def python_exe():
    """창 없는 pythonw 로 실행돼도 자식 프로세스는 python.exe 로 (출력을 받아야 하므로)."""
    p = Path(sys.executable)
    c = p.with_name('python.exe')
    return str(c if c.exists() else p)


def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def save_state(**kw):
    st = load_state()
    st.update(kw)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')


def is_done():
    return load_state().get('done') is True


# ---------------------------------------------------------------- 도구

def detect_gpu():
    """NVIDIA GPU 이름과 compute capability. GPU 가 없으면 None, 능력치를 못 읽으면 cap=None."""
    exe = shutil.which('nvidia-smi')
    if not exe:
        return None
    for query in ('name,compute_cap', 'name'):
        try:
            r = subprocess.run([exe, f'--query-gpu={query}', '--format=csv,noheader'], capture_output=True,
                               text=True, timeout=20, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode == 0 and r.stdout.strip():
            parts = [s.strip() for s in r.stdout.strip().splitlines()[0].split(',')]
            cap = None
            if len(parts) > 1:
                try:
                    cap = float(parts[1])
                except ValueError:
                    pass
            return parts[0], cap
    return None


def torch_variant(gpu):
    if gpu is None:
        return 'cpu'
    _, cap = gpu
    if cap is not None and cap >= 7.5:
        return 'cu128'
    return 'cu126'


def ollama_exe():
    found = shutil.which('ollama')
    if found:
        return found
    candidates = []
    if os.environ.get('LOCALAPPDATA'):
        candidates.append(Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Ollama' / 'ollama.exe')   # 기본 (사용자 설치)
    if os.environ.get('ProgramFiles'):
        candidates.append(Path(os.environ['ProgramFiles']) / 'Ollama' / 'ollama.exe')
    return next((str(p) for p in candidates if p.exists()), None)


def ollama_up():
    try:
        with urllib.request.urlopen(f'{OLLAMA_API}/api/tags', timeout=3) as r:
            return json.load(r)
    except Exception:  # noqa: BLE001
        return None


def start_ollama(exe=None):
    """Ollama 서버를 창 없이 켜고 응답할 때까지 기다린다."""
    if ollama_up():
        return True
    exe = exe or ollama_exe()
    if not exe:
        return False
    subprocess.Popen([exe, 'serve'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=NO_WINDOW | getattr(subprocess, 'DETACHED_PROCESS', 0))
    for _ in range(60):
        if ollama_up():
            return True
        time.sleep(1)
    return False


def download(url, dest, progress=None, stop=None):
    """dest.part 에 받다가 끝나면 이름을 바꾼다. 끊겼던 파일은 이어서 받는다 (Range)."""
    dest = Path(dest)
    part = dest.with_name(dest.name + '.part')
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(url, headers={'User-Agent': 'defect-agent-setup'})
    if have:
        req.add_header('Range', f'bytes={have}-')
    with urllib.request.urlopen(req, timeout=60) as r:
        if have and r.status != 206:           # 서버가 이어받기를 지원하지 않으면 처음부터
            have = 0
        total = r.length + have if r.length else None
        with open(part, 'ab' if have else 'wb') as f:
            done = have
            while True:
                if stop is not None and stop.is_set():
                    raise InterruptedError
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    part.replace(dest)
    return dest


def gb(n):
    return f'{n / 1e9:.2f} GB' if n >= 1e9 else f'{n / 1e6:.0f} MB'


# ---------------------------------------------------------------- 진행기

class Runner:
    """설정 단계를 백그라운드 스레드에서 차례로 실행하고, 화면이 읽어 갈 상태를 들고 있다."""

    def __init__(self):
        self.lock = threading.Lock()
        self.thread = None
        self.stop = threading.Event()
        self.steps = {s: {'status': 'wait', 'detail': '', 'progress': None} for s in STEP_IDS}
        self.log = []
        self.status = 'idle'          # idle | running | done | failed
        self.error = ''
        self.with_video = False

    # 상태 -----------------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {'status': self.status, 'error': self.error, 'llm': LLM,
                    'steps': [dict(id=s, **self.steps[s]) for s in STEP_IDS], 'log': self.log[-40:]}

    def set(self, step, **kw):
        with self.lock:
            self.steps[step].update(kw)

    def write_log(self, line):
        line = line.rstrip()
        if not line:
            return
        with self.lock:
            self.log.append(line)
            del self.log[:-400]
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(f'{time.strftime("%H:%M:%S")} {line}\n')

    # 실행 -----------------------------------------------------------
    def start(self, with_video=False):
        with self.lock:
            if self.status == 'running':
                return False
            self.status, self.error, self.with_video = 'running', '', with_video
            for s in STEP_IDS:
                if self.steps[s]['status'] != 'ok':
                    self.steps[s].update(status='wait', detail='', progress=None)
        self.stop.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return True

    def _run(self):
        current = None
        try:
            for step in STEP_IDS:
                if self.steps[step]['status'] == 'ok':
                    continue
                current = step
                self.set(step, status='run', progress=None)
                self.write_log(f'== {step}')
                result = getattr(self, f'_step_{step}')()
                self.set(step, status='skip' if result == 'skip' else 'ok', progress=None)
            save_state(done=True, finished=time.strftime('%Y-%m-%d %H:%M:%S'), llm=LLM)
            with self.lock:
                self.status = 'done'
        except Exception as e:  # noqa: BLE001
            self.write_log(f'!! {type(e).__name__}: {e}')
            detail = e.detail() if isinstance(e, SetupError) else str(e)[:300]
            if current:
                self.set(current, status='fail', detail=detail)
            with self.lock:
                self.status, self.error = 'failed', detail

    def _pip(self, *args):
        cmd = [python_exe(), '-m', 'pip', 'install', '--disable-pip-version-check', '--no-warn-script-location',
               '--progress-bar', 'off', *args]
        self.write_log('$ ' + ' '.join(cmd[1:]))
        p = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding='utf-8', errors='replace', creationflags=NO_WINDOW)
        step = 'torch' if any('torch' == a for a in args) else 'packages'
        for line in p.stdout:
            self.write_log(line)
            s = line.strip()
            if s.startswith(('Downloading', 'Collecting', 'Installing', 'Successfully')):
                self.set(step, detail=s[:160])
        if p.wait():
            raise SetupError('e_pip', p.returncode)

    def _imports_ok(self, stmt):
        r = subprocess.run([python_exe(), '-c', stmt], capture_output=True, text=True, creationflags=NO_WINDOW)
        return r.returncode == 0, (r.stdout + r.stderr).strip()

    def _step_gpu(self):
        gpu = detect_gpu()
        variant = torch_variant(gpu)
        save_state(torch_variant=variant, gpu=gpu[0] if gpu else None)
        self.set('gpu', detail=['gpu_found', gpu[0], variant] if gpu else ['gpu_none'])

    def _step_torch(self):
        ok, _ = self._imports_ok('import torch, torchvision')
        if ok:
            self.set('torch', detail=['already'])
            return 'skip'
        variant = load_state().get('torch_variant', 'cpu')
        self._pip('torch', 'torchvision', '--index-url', TORCH_INDEX[variant])

    def _step_packages(self):
        self._pip('-r', str(ROOT / 'requirements.txt'))

    def _step_ollama(self):
        if ollama_up():
            self.set('ollama', detail=['running'])
            return 'skip'
        exe = ollama_exe()
        if not exe:
            setup = Path(tempfile.gettempdir()) / 'OllamaSetup.exe'
            self.write_log(f'download {OLLAMA_SETUP_URL}')
            download(OLLAMA_SETUP_URL, setup, stop=self.stop,
                     progress=lambda d, t: self.set('ollama', progress=d / t if t else None,
                                                    detail=['dl_setup', gb(d) + (f' / {gb(t)}' if t else '')]))
            self.set('ollama', detail=['installing'], progress=None)
            r = subprocess.run([str(setup), '/VERYSILENT', '/NORESTART', '/SUPPRESSMSGBOXES'], creationflags=NO_WINDOW)
            self.write_log(f'OllamaSetup exit {r.returncode}')
            for _ in range(30):                 # 설치가 끝나도 파일이 잠깐 늦게 보일 수 있다
                exe = ollama_exe()
                if exe:
                    break
                time.sleep(1)
            if not exe:
                raise SetupError('e_ollama_install')
        self.set('ollama', detail=['starting'])
        if not start_ollama(exe):
            raise SetupError('e_ollama_up')
        self.set('ollama', detail=['running'])

    def _step_model(self):
        tags = ollama_up() or {}
        names = {m.get('name') for m in tags.get('models', [])}
        if LLM in names or (':' not in LLM and f'{LLM}:latest' in names):
            self.set('model', detail=['have'])
            return 'skip'
        body = json.dumps({'model': LLM, 'stream': True}).encode()
        req = urllib.request.Request(f'{OLLAMA_API}/api/pull', body, {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=600) as r:
            for raw in r:
                if self.stop.is_set():
                    raise InterruptedError
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if msg.get('error'):
                    raise SetupError('e_model', msg['error'])
                total, done = msg.get('total'), msg.get('completed')
                if total and done is not None:
                    self.set('model', progress=done / total, detail=f'{gb(done)} / {gb(total)}')
                else:
                    self.set('model', detail=msg.get('status', ''))
                if msg.get('status') == 'success':
                    self.write_log(f'pulled {LLM}')
        self.set('model', detail=['ready'])

    def _step_video(self):
        if not self.with_video:
            self.set('video', detail=['not_selected'])
            return 'skip'
        if VIDEO_FILE.exists():
            self.set('video', detail=['have'])
            return 'skip'
        download(VIDEO_URL, VIDEO_FILE, stop=self.stop,
                 progress=lambda d, t: self.set('video', progress=d / t if t else None,
                                                detail=f'{gb(d)}' + (f' / {gb(t)}' if t else '')))

    def _step_check(self):
        ok, out = self._imports_ok(CHECK_IMPORTS + '; print(torch.__version__, torch.cuda.is_available())')
        if not ok:
            self.write_log(out)
            raise SetupError('e_check')
        ver, cuda = (out.splitlines()[-1].split() + ['', ''])[:2]
        self.set('check', detail=['check_gpu' if cuda == 'True' else 'check_cpu', ver])
