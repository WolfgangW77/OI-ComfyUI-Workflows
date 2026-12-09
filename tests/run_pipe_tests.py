"""Simulation tests for the pipe v0.20.0 (several ComfyUI instances,
series rendered in parallel).

Usage:
    python run_pipe_tests.py <comfyui_workflows.py> <alpaka_ollama_log_proxy.py>
                             [<older alpaka> ...] [only=<name part>]

The Alpaka proxy has to be v5.6 or newer (progress of a series in the
status). Older proxy files are optional: one below v5.5 runs the checks
9.8 ff. (one slot), a v5.5 runs group 10 (two slots, no progress).

Needs aiohttp and pydantic (the pipe's own requirements); Pillow is
optional. Starts a simulated Ollama (11436), two simulated ComfyUI
instances (8189 "RTX 5070 Ti" fast, 8190 "RTX 5060 Ti" slow) and the
REAL Alpaka proxy (11435) from a temporary copy with a .env. The pipe
runs in this process, Open WebUI's modules are replaced by small
stand-ins. The Ollama-Status filter (ollama-status.py) is taken from
the folder of the Alpaka proxy, if it is there.

The simulation uses the ports of the real services, so it only runs
where Alpaka, Ollama and ComfyUI are NOT running (it says so and stops
otherwise). It never talks to a real installation. A full run takes
about eight minutes; only=<part> runs one group (single, offline, multi,
series, editserie, robust, stop, late, attempts, names, grow, fallbacks,
v55).
"""
import asyncio
import base64
import importlib.util
import inspect
import json
import re
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import types
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sim_servers import SimComfy, SimOllama  # noqa: E402

PROXY = "http://127.0.0.1:11435"
A_URL = "http://127.0.0.1:8189"
B_URL = "http://127.0.0.1:8190"
A_NAME = "RTX 5070 Ti"
B_NAME = "RTX 5060 Ti"
RESULTS = []

ENV_TWO = [
    f"ALPAKA_COMFY_1_NAME={A_NAME}",
    f"ALPAKA_COMFY_1_URL={A_URL}",
    f"ALPAKA_COMFY_2_NAME={B_NAME}",
    f"ALPAKA_COMFY_2_URL={B_URL}",
    "ALPAKA_CLEAN_HANDOVER=on",
]
ENV_ONE = [
    f"ALPAKA_COMFY_1_NAME={A_NAME}",
    f"ALPAKA_COMFY_1_URL={A_URL}",
    "ALPAKA_CLEAN_HANDOVER=on",
]


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"   [{detail}]" if detail and not cond else ""), flush=True)


# ------------------------------------------------------------ Open WebUI


def install_owui_stubs(store: dict):
    """Stand-ins for the Open WebUI modules the pipe imports lazily."""

    def mod(name):
        m = types.ModuleType(name)
        sys.modules[name] = m
        return m

    mod("open_webui")
    mod("open_webui.models")
    mod("open_webui.storage")
    files = mod("open_webui.models.files")
    provider = mod("open_webui.storage.provider")
    chats = mod("open_webui.models.chats")
    models = mod("open_webui.models.models")

    class FileForm:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class Files:
        @staticmethod
        async def insert_new_file(user_id, form):
            store["files"].append(form.filename)
            return form

    class Storage:
        @staticmethod
        def upload_file(fileobj, name, tags):
            return fileobj.read(), f"/sim/{name}"

    class _Chat:
        title = "Neuer Chat"

    class Chats:
        @staticmethod
        def get_chat_by_id(chat_id):
            return _Chat()

        @staticmethod
        def update_chat_title_by_id(chat_id, title):
            store["titles"].append(title)
            return _Chat()

    class Models:
        @staticmethod
        async def get_base_models():
            return store["base_models"]

        @staticmethod
        async def get_models():
            return store["models"]

    files.FileForm, files.Files = FileForm, Files
    provider.Storage = Storage
    chats.Chats = Chats
    models.Models = Models


# ---------------------------------------------------------------- Alpaka


def start_proxy(src: Path, env):
    tmp = Path(tempfile.mkdtemp(prefix="alpaka_pipe_test_"))
    target = tmp / "alpaka_ollama_log_proxy.py"
    shutil.copy(src, target)
    if env is not None:
        (tmp / ".env").write_text("\n".join(env) + "\n", encoding="utf-8")
    out = open(tmp / "stdout.txt", "w")
    penv = {k: v for k, v in os.environ.items() if not k.upper().startswith("ALPAKA_")}
    proc = subprocess.Popen(
        [sys.executable, "-u", str(target)], cwd=tmp, stdout=out, stderr=subprocess.STDOUT, env=penv
    )
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", 11435), timeout=0.2).close()
            return proc
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("proxy did not start: " + (tmp / "stdout.txt").read_text())


def stop_proxy(proc):
    proc.terminate()
    try:
        proc.wait(5)
    except Exception:
        proc.kill()
    time.sleep(0.4)


def http(method, url, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(), e.code
    try:
        return status, json.loads(raw)
    except Exception:
        return status, raw.decode(errors="replace")


def proxy_status():
    return http("GET", PROXY + "/proxy/status")[1]


def proxy_idle(timeout=6.0):
    """True once Alpaka holds no slot and no waiting entry."""
    end = time.time() + timeout
    while True:
        st = proxy_status()
        if not st.get("queue") and not st.get("slots") and st.get("inflight") is None:
            return True
        if time.time() > end:
            return False
        time.sleep(0.2)


class Watch(threading.Thread):
    """Polls /proxy/status and remembers the most slots seen at once."""

    def __init__(self):
        super().__init__(daemon=True)
        self.max_slots = 0
        self.max_queue = 0
        self.samples = []
        self._stop = threading.Event()
        self.start()

    def run(self):
        while not self._stop.is_set():
            try:
                st = proxy_status()
                slots = st.get("slots")
                n = len(slots) if isinstance(slots, list) else (1 if (st.get("inflight") or {}).get("kind") == "image" else 0)
                self.max_slots = max(self.max_slots, n)
                self.max_queue = max(self.max_queue, len(st.get("queue") or []))
                self.samples.append(st)
            except Exception:
                pass
            time.sleep(0.15)

    def stop(self):
        self._stop.set()
        self.join(2)
        return self


class Hold(threading.Thread):
    """Somebody else's image job: holds a slot at Alpaka until release()."""

    def __init__(self, label="fremd"):
        super().__init__(daemon=True)
        self.label = label
        self.data = None
        self.status = None
        self.start()

    def run(self):
        self.status, self.data = http(
            "POST", PROXY + "/proxy/acquire", {"label": self.label, "tag": self.label, "multi": True}, timeout=300
        )

    def granted(self, wait=4.0):
        self.join(wait)
        return self.status == 200

    def beat(self):
        http("POST", PROXY + "/proxy/heartbeat", {"slot_id": self.data["slot_id"]})

    def release(self):
        http("POST", PROXY + "/proxy/release", {"slot_id": self.data["slot_id"]})


class ChatCall(threading.Thread):
    """A chat request of another user through Alpaka."""

    def __init__(self, tag="chat-x", seconds=0.4):
        super().__init__(daemon=True)
        self.body = {
            "model": "llm",
            "stream": True,
            "messages": [{"role": "user", "content": "hi"}],
            "options": {"fake_seconds": seconds},
            "x_owui_tag": tag,
        }
        self.t_end = None
        self.status = None
        self.start()

    def run(self):
        try:
            req = urllib.request.Request(
                PROXY + "/api/chat", data=json.dumps(self.body).encode(), method="POST",
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=300) as r:
                r.read()
                self.status = r.status
        except Exception as e:
            self.status = repr(e)
        self.t_end = time.monotonic()


# ------------------------------------------------------------------ pipe

WF_TXT = {
    "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sim.safetensors"}},
    "2": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["1", 1]}, "_meta": {"title": "PIPE_PROMPT"}},
    "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["1", 1]}, "_meta": {"title": "PIPE_NEGATIVE"}},
    "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
    "5": {
        "class_type": "KSampler",
        "inputs": {
            "seed": 1, "steps": 20, "cfg": 5.0, "sampler_name": "euler", "scheduler": "normal",
            "denoise": 1.0, "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0],
            "latent_image": ["4", 0],
        },
    },
    "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
    "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "sim", "images": ["6", 0]}},
}


def wf_edit(marker: str) -> dict:
    wf = json.loads(json.dumps(WF_TXT))
    wf["8"] = {"class_type": "LoadImage", "inputs": {"image": "example.png"}, "_meta": {"title": "PIPE_IMAGE"}}
    wf["9"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["8", 0], "vae": ["1", 2]}}
    wf["5"]["inputs"]["latent_image"] = ["9", 0]
    wf["7"]["inputs"]["filename_prefix"] = marker  # tells the editors apart
    del wf["4"]
    return wf


WF_AUDIO = {
    "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "ace.safetensors"}},
    "2": {
        "class_type": "TextEncodeAceStepAudio1.5",
        "inputs": {"tags": "pop", "lyrics": "[verse]\nla la", "seed": 1, "bpm": 120, "duration": 30,
                   "keyscale": "C major", "clip": ["1", 1]},
    },
    "3": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": 30, "batch_size": 1}},
    "4": {
        "class_type": "KSampler",
        "inputs": {"seed": 1, "steps": 8, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
                   "denoise": 1.0, "model": ["1", 0], "positive": ["2", 0], "negative": ["2", 0],
                   "latent_image": ["3", 0]},
    },
    "5": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["4", 0], "vae": ["1", 2]}},
    "6": {"class_type": "SaveAudio", "inputs": {"filename_prefix": "audio/sim", "audio": ["5", 0]}},
}


def photo(i: int) -> str:
    """A small real PNG as data URL, different per i."""
    try:
        import io

        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (120, 80), (20 * i % 255, 90, 160)).save(buf, "PNG")
        raw = buf.getvalue()
    except Exception:
        raw = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
        )
    return "data:image/png;base64," + base64.b64encode(raw).decode()


# settings made on the workflow models in Open WebUI (name, system prompt)
EDITORS = [
    {"id": "comfyui_workflows.edit-a", "base_model_id": None, "name": "Editor A",
     "params": {"system": "make it red"}, "is_active": True},
    {"id": "comfyui_workflows.edit-b", "base_model_id": None, "name": "Editor B",
     "params": {"system": "make it blue"}, "is_active": True},
]


class Run:
    def __init__(self):
        self.text = ""
        self.chunks = []  # (time, text)
        self.events = []  # (time, event)
        self.cancelled = False
        self.error = None
        self.started = time.monotonic()
        self.ended = None

    @property
    def statuses(self) -> list:
        return [
            str((e.get("data") or {}).get("description") or "")
            for _, e in self.events
            if isinstance(e, dict) and e.get("type") == "status"
        ]

    @property
    def seconds(self) -> float:
        return (self.ended or time.monotonic()) - self.started

    def has_status(self, part: str) -> bool:
        return any(part in s for s in self.statuses)


class Env:
    def __init__(self, pipe_file: Path):
        self.store = {"files": [], "titles": [], "base_models": list(EDITORS), "models": []}
        install_owui_stubs(self.store)
        spec = importlib.util.spec_from_file_location("pipe_under_test", pipe_file)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.data = Path(tempfile.mkdtemp(prefix="pipe_test_data_"))
        wfdir = self.data / "comfy_workflows"
        wfdir.mkdir()
        (wfdir / "txt2img.json").write_text(json.dumps(WF_TXT))
        (wfdir / "edit_a.json").write_text(json.dumps(wf_edit("edit_a")))
        (wfdir / "edit_b.json").write_text(json.dumps(wf_edit("edit_b")))
        (wfdir / "song.json").write_text(json.dumps(WF_AUDIO))
        self.module.WORKFLOW_DIR = wfdir
        self.module.DEFAULTS_FILE = self.data / "comfy_pipe_defaults.json"
        if hasattr(self.module, "AUDIO_STYLES_FILE"):
            self.module.AUDIO_STYLES_FILE = self.data / "comfy_audio_styles.json"
        self.pipe = self.new_pipe()

    def new_pipe(self, **valves):
        pipe = self.module.Pipe()
        pipe.valves.comfy_url = A_URL
        pipe.valves.ollama_url = PROXY
        pipe.valves.proxy_url = PROXY
        pipe.valves.use_alpaka_proxy = True
        pipe.valves.series_model = "llm"
        pipe.valves.translate_model = ""
        for k, v in valves.items():
            setattr(pipe.valves, k, v)
        return pipe

    async def call(self, text, images=0, model="txt2img", history=None, role="admin",
                   pipe=None, cancel_after=None, close_after=None, cancel_on_status=None,
                   limit=90, **user_valves) -> Run:
        pipe = pipe or self.pipe
        run = Run()

        async def emitter(event):
            run.events.append((time.monotonic(), event))

        if images:
            content = [{"type": "text", "text": text}] + [
                {"type": "image_url", "image_url": {"url": photo(i)}} for i in range(1, images + 1)
            ]
        else:
            content = text
        body = {
            "model": f"comfyui_workflows.{model}",
            "messages": list(history or []) + [{"role": "user", "content": content}],
        }
        user = {"id": "user-1", "role": role, "valves": pipe.UserValves(**user_valves)}
        meta = {"chat_id": "chat-" + uuid.uuid4().hex[:8]}

        async def go():
            res = await pipe.pipe(body, user, emitter, None, meta)
            if inspect.isasyncgen(res):
                async for piece in res:
                    run.chunks.append((time.monotonic(), str(piece)))
                    if close_after and sum(1 for _, c in run.chunks if "![sim" in c) >= close_after:
                        await res.aclose()  # the consumer goes away
                        break
                run.text = "".join(c for _, c in run.chunks)
            else:
                run.text = str(res)

        task = asyncio.ensure_future(go())
        try:
            if cancel_on_status:
                # stop shortly after a certain status line appeared
                while not task.done() and not run.has_status(cancel_on_status):
                    await asyncio.sleep(0.02)
                await asyncio.wait({task}, timeout=0.4)
                if not task.done():
                    task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    run.cancelled = True
            elif cancel_after is None:
                await asyncio.wait({task}, timeout=limit)
                if not task.done():
                    run.error = f"no end after {limit} s"
                    task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            else:
                await asyncio.wait({task}, timeout=cancel_after)
                if not task.done():
                    task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    run.cancelled = True
        except asyncio.CancelledError:
            run.cancelled = True
        except Exception as e:  # the pipe must never raise
            run.error = f"{type(e).__name__}: {e}"
            traceback.print_exc()
        run.ended = time.monotonic()
        if not run.text:
            run.text = "".join(c for _, c in run.chunks)
        return run


async def queue_empty(timeout=6.0) -> bool:
    """Alpaka drops a withdrawn slot request with its watch cycle."""
    end = time.time() + timeout
    while True:
        if not proxy_status().get("queue"):
            return True
        if time.time() > end:
            return False
        await asyncio.sleep(0.25)


def order_ok(text: str, marks: list) -> bool:
    """All marks appear, each after the one before."""
    pos = -1
    for m in marks:
        nxt = text.find(m, pos + 1)
        if nxt < 0:
            return False
        pos = nxt
    return True


def overlap(a: SimComfy, b: SimComfy) -> bool:
    """Did the two instances render at the same time at some point?"""
    for s1, e1 in a.intervals():
        for s2, e2 in b.intervals():
            if min(e1, e2) - max(s1, s2) > 0.05:
                return True
    return False


LIST = "**Prompt-Serie**\n\n" + "\n".join(f"{i}. cat scene {i}" for i in range(1, 7))


def los_history(text=LIST, first="Katzen --serie 6"):
    return [{"role": "user", "content": first}, {"role": "assistant", "content": text}]


# ----------------------------------------------------------------- tests


async def t_single(env, A, B):
    print("\n[1] single image, two instances")
    r = await env.call("eine Katze --seed 5", show_prompt=True)
    check("1.1 image delivered", "![" in r.text and not r.error, r.text[:300])
    check("1.2 rendered on the first instance", A.done() == 1 and B.done() == 0, f"A={A.states()} B={B.states()}")
    check("1.3 status names the card", r.has_status(f"rechnet auf {A_NAME}"), str(r.statuses))
    check("1.4 closing status names the card", r.statuses and r.statuses[-1].endswith(f"· {A_NAME}"), str(r.statuses[-2:]))
    check("1.5 info line names the card", f"gerechnet auf {A_NAME}" in r.text, r.text[-400:])
    check("1.6 slot released", proxy_idle())

    A.reset(); B.reset()
    hold = Hold()
    check("1.7 foreign job holds instance 1", hold.granted() and hold.data.get("instance") == A_NAME, str(hold.data))
    r = await env.call("eine Katze", show_prompt=True)
    hold.release()
    check("1.8 pipe renders on instance 2 meanwhile", B.done() == 1 and A.done() == 0, f"A={A.states()} B={B.states()}")
    check("1.9 status and info line name instance 2",
          r.has_status(f"rechnet auf {B_NAME}") and f"gerechnet auf {B_NAME}" in r.text, r.text[-300:])
    check("1.10 all slots released", proxy_idle())

    A.reset(); B.reset()
    r = await env.call("eine Katze --batch 3")
    check("1.11 --batch stays one job on one instance",
          len(A.jobs) + len(B.jobs) == 1 and r.text.count("![") == 3, f"A={A.states()} B={B.states()} imgs={r.text.count('![')}")

    A.reset(); B.reset()
    r = await env.call("Pop, fröhlich --start", model="song", show_prompt=True)
    check("1.12 audio job delivered", "<audio" in r.text and A.done() == 1, r.text[:400])
    check("1.13 audio info line names the card", f"gerechnet auf {A_NAME}" in r.text, r.text[-300:])
    check("1.14 slot released after audio", proxy_idle())

    A.reset(); B.reset()
    A.fail_exec = lambda wf: True
    r = await env.call("eine Katze")
    check("1.15 single image fails: message names the card, no second card is tried",
          "ComfyUI meldet einen Fehler" in r.text and A_NAME in r.text and len(B.jobs) == 0, r.text[-300:])
    check("1.16 slot released after the failure", proxy_idle())

    A.reset(); B.reset()
    hold = Hold()
    hold.granted()
    B.seconds = 8.0
    r = await env.call("eine Katze", cancel_after=3.0)
    B.seconds = 2.2
    hold.release()
    await asyncio.sleep(0.3)
    check("1.17 stop on a single image withdraws the job on the assigned instance",
          r.cancelled and B.count("POST", "/interrupt") == 1 and A.count("POST", "/interrupt") == 0,
          f"B={B.states()} A={A.states()}")
    check("1.18 slot released after the stop", proxy_idle())


async def t_offline(env, A, B):
    print("\n[2] instances offline")
    A.reset(); B.reset()
    A.stop()
    try:
        r = await env.call("mach das Foto bunt", images=1, model="edit-a", show_prompt=True)
        check("2.1 valve instance down: upload goes to the other one",
              B.count("POST", "/upload/image") == 1 and B.done() == 1, f"B={B.states()} text={r.text[:300]}")
        check("2.2 note says so", "nicht erreichbar" in r.text and "Vorbereitung über" in r.text, r.text[-400:])
        check("2.3 result delivered from instance 2", "![" in r.text and f"gerechnet auf {B_NAME}" in r.text, r.text[-400:])

        B.reset()
        r = await env.call("--unload-comfy")
        check("2.4 --unload-comfy frees the running instance and reports the other one",
              B.count("POST", "/free") >= 1 and f"{A_NAME} läuft nicht" in r.text and B_NAME in r.text, r.text)
        B.stop()
        r = await env.call("eine Katze")
        check("2.5 no instance: clear message, nothing rendered",
              "Keine ComfyUI-Instanz erreichbar" in r.text, r.text[:400])
        check("2.6 no slot left behind", proxy_idle())
    finally:
        A.start(); B.start()
    A.reset(); B.reset()
    r = await env.call("--unload-comfy")
    check("2.7 --unload-comfy frees both instances",
          A.count("POST", "/free") >= 1 and B.count("POST", "/free") >= 1 and A_NAME in r.text and B_NAME in r.text,
          r.text)
    r = await env.call("--unload-comfy", role="user")
    check("2.8 clean-up stays admin only", "Administratoren" in r.text, r.text)


def table_rows(env, text: str, lead: str) -> list:
    """Rows of a comparison table in the form the pipe writes since
    v0.20.0: both image cells start with CELL_TOP (so that Open WebUI
    puts a text cell of the row at its top) and end with CELL_SPACER
    (so that both image columns are equally wide). lead: regular
    expression for the cells before the original."""
    top = re.escape(getattr(env.module, "CELL_TOP", "\x00"))
    spacer = re.escape(getattr(env.module, "CELL_SPACER", "\x00"))
    row = re.compile(
        rf"^\| {lead}{top}!\[Original\]\([^)]*\){spacer} \| {top}!\[sim[^\]]*\]\([^)]*\){spacer} \|$"
    )
    return [line for line in text.splitlines() if row.match(line)]


async def t_multi(env, A, B):
    print("\n[3] several input images in parallel")
    A.reset(); B.reset()
    w = Watch()
    r = await env.call("mach es bunt", images=6, model="edit-a", show_prompt=True)
    w.stop()
    marks = [f"Bild {i}/6" for i in range(1, 7)]
    check("3.1 all six results, in order", order_ok(r.text, marks) and r.text.count("![sim") == 6,
          f"imgs={r.text.count('![sim')} text={r.text[:500]}")
    check("3.1b table cells: image at the top of the cell, spacer image behind it",
          len(table_rows(env, r.text, "")) == 6, r.text[:500])
    check("3.2 both instances rendered", A.done() >= 1 and B.done() >= 1, f"A={A.done()} B={B.done()}")
    check("3.3 the faster card rendered more", A.done() > B.done(), f"A={A.done()} B={B.done()}")
    check("3.4 they rendered at the same time", overlap(A, B))
    check("3.5 Alpaka showed two slots", w.max_slots == 2, f"max={w.max_slots}")
    check("3.6 six jobs in total, none twice", A.done() + B.done() == 6 and len(A.jobs) + len(B.jobs) == 6,
          f"A={A.states()} B={B.states()}")
    check("3.7 closing line says who rendered how many",
          f"{A.done()}× {A_NAME}" in r.text and f"{B.done()}× {B_NAME}" in r.text, r.text[-500:])
    check("3.8 info lines name the cards", f"gerechnet auf {A_NAME}" in r.text and f"gerechnet auf {B_NAME}" in r.text)
    check("3.9 status showed both jobs at once", any(" · " in s and A_NAME in s and B_NAME in s for s in r.statuses),
          str(r.statuses[:12]))
    check("3.10 uploads went to the valve instance only",
          A.count("POST", "/upload/image") == 6 and B.count("POST", "/upload/image") == 0)
    check("3.11 all slots released", proxy_idle())

    A.reset(); B.reset()
    w = Watch()
    pipe = env.new_pipe(parallel_series=False)
    r = await env.call("mach es bunt", images=4, model="edit-a", pipe=pipe)
    w.stop()
    check("3.12 parallel_series off: one slot, one instance",
          w.max_slots == 1 and A.done() == 4 and B.done() == 0, f"max={w.max_slots} A={A.done()} B={B.done()}")
    check("3.13 output unchanged", order_ok(r.text, [f"Bild {i}/4" for i in range(1, 5)]))
    check("3.14 slot released", proxy_idle())

    A.reset(); B.reset()
    r = await env.call("mach es bunt", images=4, model="edit-a")
    check("3.15 last job is left to the faster card (4 jobs: 3 + 1)",
          A.done() == 3 and B.done() == 1 and r.text.count("![sim") == 4, f"A={A.done()} B={B.done()}")
    check("3.16 that is faster than giving it to the slow card", r.seconds < 6.0, f"{r.seconds:.1f} s")

    # the faster card hangs: the waiting one takes the job after all
    A.reset(); B.reset()
    A.slow_jobs = {2: 40.0}  # the second job of the fast card hangs
    pipe = env.new_pipe(timeout_seconds=14)
    r = await env.call("mach es bunt", images=4, model="edit-a", pipe=pipe)
    check("3.17 a hanging fast card is not waited for: the other one takes the last job",
          B.done() == 2 and order_ok(r.text, ["Bild 1/4", "Bild 2/4", "Bild 4/4"]) and "Zeitüberschreitung" in r.text,
          f"A={A.states()} B={B.states()} {r.seconds:.1f} s {r.text[-500:]}")
    check("3.18 slots released", proxy_idle())


async def t_series(env, A, B):
    print("\n[4] --los and --serie in parallel")
    A.reset(); B.reset()
    w = Watch()
    r = await env.call("--los", history=los_history())
    w.stop()
    check("4.1 six images in list order", order_ok(r.text, [f"cat scene {i}" for i in range(1, 7)]) and r.text.count("![sim") == 6,
          r.text[:600])
    check("4.2 both instances rendered, at the same time", A.done() >= 1 and B.done() >= 1 and overlap(A, B),
          f"A={A.done()} B={B.done()}")
    check("4.3 every prompt rendered exactly once",
          sorted(A.prompts() + B.prompts()) == sorted(f"cat scene {i}" for i in range(1, 7)), str(A.prompts() + B.prompts()))
    check("4.4 two slots at Alpaka, all released", w.max_slots == 2 and proxy_idle(), f"max={w.max_slots}")
    check("4.5 closing line with the shares", f"× {A_NAME}" in r.text and f"× {B_NAME}" in r.text, r.text[-400:])

    A.reset(); B.reset()
    r = await env.call("--los 2,5", history=los_history())
    check("4.6 selection of two: two jobs", A.done() + B.done() == 2 and order_ok(r.text, ["cat scene 2", "cat scene 5"]),
          r.text[:400])

    A.reset(); B.reset()
    r = await env.call("Katze in vier Jahreszeiten --serie 4 --nowait")
    check("4.7 --serie --nowait: list from the LLM, then four images",
          r.text.count("![sim") == 4 and A.done() + B.done() == 4, f"A={A.done()} B={B.done()} {r.text[:500]}")
    check("4.8 slots released", proxy_idle())

    A.reset(); B.reset()
    pipe = env.new_pipe(translate_model="llm")
    r = await env.call("mach es bunt --translate 1", images=3, model="edit-a", pipe=pipe)
    prompts = A.prompts() + B.prompts()
    check("4.9 translation runs once, under the first slot, before the jobs",
          len(prompts) == 3 and all(p == "EN mach es bunt" for p in prompts), str(prompts))
    check("4.10 slots released", proxy_idle())


async def t_editserie(env, A, B):
    print("\n[5] --editserie in parallel")
    A.reset(); B.reset()
    w = Watch()
    r = await env.call("--editserie", images=3, model="txt2img", edit_series_models="Editor A, Editor B")
    w.stop()
    check("5.1 six results (3 photos x 2 editors)", r.text.count("![sim") == 6 and A.done() + B.done() == 6,
          f"imgs={r.text.count('![sim')} A={A.done()} B={B.done()} {r.text[:600]}")
    check("5.2 rows in order: per photo editor A then B",
          order_ok(r.text, ["Editor A", "Editor B", "Editor A", "Editor B", "Editor A", "Editor B"]), r.text[:800])
    check("5.2b table cells: image at the top of the cell, spacer image behind it",
          len(table_rows(env, r.text, "Editor [AB] \\| ")) == 6, r.text[:800])
    check("5.3 both instances, at the same time", A.done() >= 1 and B.done() >= 1 and overlap(A, B))
    prompts = sorted(A.prompts() + B.prompts())
    check("5.4 every editor prompt used three times",
          prompts.count("make it red") == 3 and prompts.count("make it blue") == 3, str(prompts))
    check("5.5 two slots, all released", w.max_slots == 2 and proxy_idle(), f"max={w.max_slots}")

    # editor B fails everywhere: skipped after two failures
    A.reset(); B.reset()
    # (the pipe appends the instance's addition to the prefix, hence startswith)
    bad = lambda wf: wf["7"]["inputs"]["filename_prefix"].startswith("edit_b")  # noqa: E731
    A.fail_exec = bad
    B.fail_exec = bad
    r = await env.call("--editserie", images=4, model="txt2img", edit_series_models="Editor A, Editor B")
    low = r.text.lower()
    check("5.6 failing editor: its rows are reported, editor A delivers all four",
          r.text.count("![sim") == 4 and "fehl" in low, r.text[:900])
    check("5.7 failing editor is skipped for later photos", "übersprungen" in low, r.text[-900:])
    check("5.8 no instance was blamed (the job failed everywhere)", "nicht mehr verwendet" not in r.text, r.text[-500:])
    check("5.9 slots released", proxy_idle())


async def t_robust(env, A, B):
    print("\n[6] failures on one instance")
    # instance 2 dies in the middle
    A.reset(); B.reset()

    async def killer():
        for _ in range(200):
            if B.running:
                break
            await asyncio.sleep(0.05)
        B.stop()

    k = asyncio.ensure_future(killer())
    r = await env.call("--los", history=los_history())
    await k
    try:
        check("6.1 instance dies mid-series: all six images still arrive, in order",
              r.text.count("![sim") == 6 and order_ok(r.text, [f"cat scene {i}" for i in range(1, 7)]), r.text[:700])
        check("6.2 the lost job was repeated on the other card", A.done() == 6, f"A={A.states()} B={B.states()}")
        check("6.3 note about the lost instance", "nicht mehr erreichbar" in r.text, r.text[-600:])
        check("6.4 both slots released", proxy_idle())
    finally:
        B.start()

    # instance 2 fails every job (e.g. a missing custom node)
    A.reset(); B.reset()
    B.fail_exec = lambda wf: True
    r = await env.call("mach es bunt", images=8, model="edit-a", show_prompt=True)
    check("6.5 jobs failing on one card are repeated on the other: all eight images",
          r.text.count("![sim") == 8 and A.done() == 8, f"A={A.states()} B={B.states()} {r.text[:500]}")
    check("6.6 result says where it failed first", f"zuerst auf {B_NAME} gescheitert" in r.text, r.text[-700:])
    b_jobs = len(B.jobs)
    check("6.7 the card is left out after two such failures (two tries each)",
          "nicht mehr verwendet" in r.text and b_jobs == 4, f"B jobs={b_jobs} {r.text[-400:]}")
    check("6.8 slots released", proxy_idle())

    # separate input folders: instance 2 does not know the uploaded file
    A.reset(); B.reset()
    B.inputs = set()  # own folder
    try:
        r = await env.call("mach es bunt", images=5, model="edit-a")
        check("6.9 upload unknown on the other card: jobs repeated on the first, five images",
              r.text.count("![sim") == 5 and A.done() == 5, f"A={A.states()} B={B.states()} {r.text[:500]}")
        check("6.10 the other card is left out", "nicht mehr verwendet" in r.text, r.text[-500:])
        check("6.11 slots released", proxy_idle())
    finally:
        B.inputs = A.inputs

    # one job fails everywhere
    A.reset(); B.reset()
    bad = lambda wf: "scene 2" in str(wf["2"]["inputs"]["text"])  # noqa: E731
    A.fail_exec = bad
    B.fail_exec = bad
    r = await env.call("--los", history=los_history())
    check("6.12 a job failing everywhere is reported once, the other five arrive",
          r.text.count("![sim") == 5 and r.text.count("fehlgeschlagen –") == 1 and "nicht mehr verwendet" not in r.text,
          r.text[:900])
    check("6.12b the failure line names both cards",
          f"{A_NAME} und {B_NAME}" in r.text or f"{B_NAME} und {A_NAME}" in r.text, r.text[:900])
    check("6.13 slots released", proxy_idle())

    # three failures in a row end the series
    A.reset(); B.reset()
    bad = lambda wf: any(f"scene {i}" in str(wf["2"]["inputs"]["text"]) for i in (2, 3, 4))  # noqa: E731
    A.fail_exec = bad
    B.fail_exec = bad
    r = await env.call("--los", history=los_history())
    check("6.14 three failures in a row end the series", r.text.count("![sim") == 1 and "in Folge" in r.text, r.text[-700:])
    check("6.15 slots released after the early end", proxy_idle())
    shown = A.prompts() + B.prompts()
    check("6.15b at most the one job the other card had already taken ran past the end",
          not any("scene 6" in p for p in shown) and sum("scene 5" in p for p in shown) <= 1, str(shown))

    # mixed: job 2 fails on card 2 only, job 3 fails everywhere
    A.reset(); B.reset()
    A.fail_exec = lambda wf: "scene 3" in str(wf["2"]["inputs"]["text"])
    B.fail_exec = lambda wf: any(f"scene {i}" in str(wf["2"]["inputs"]["text"]) for i in (2, 3))
    r = await env.call("--los", history=los_history(), show_prompt=True)
    check("6.16 mixed failures: five images, one failure, in order, no hang",
          not r.error and r.text.count("![sim") == 5 and r.text.count("fehlgeschlagen –") == 1
          and order_ok(r.text, ["Bild 1/6", "Bild 2/6", "Bild 3/6", "Bild 4/6", "Bild 5/6", "Bild 6/6"]),
          f"{r.error} {r.text[:600]}")
    check("6.17 slots released", proxy_idle())

    # one card only fails, with one more job than cards (single retry path at the end)
    A.reset(); B.reset()
    A.fail_exec = lambda wf: True  # the FAST card fails everything
    r = await env.call("--los 1,2,3", history=los_history())
    check("6.18 the fast card fails everything: all three images come from the slow one",
          not r.error and r.text.count("![sim") == 3 and B.done() == 3, f"{r.error} A={A.states()} B={B.states()}")
    check("6.19 slots released", proxy_idle())


async def t_stop(env, A, B):
    print("\n[7] stop button")
    A.reset(); B.reset()
    B.seconds, old = 6.0, B.seconds
    A.seconds, old_a = 6.0, A.seconds
    try:
        r = await env.call("--los", history=los_history(), cancel_after=3.5)
        check("7.1 the request ends as cancelled", r.cancelled or "bgebrochen" in r.text, r.text[-300:])
        await asyncio.sleep(0.5)
        check("7.2 both running jobs were withdrawn from ComfyUI",
              A.count("POST", "/interrupt") == 1 and B.count("POST", "/interrupt") == 1,
              f"A={A.states()} {A.count('POST', '/interrupt')} B={B.states()} {B.count('POST', '/interrupt')}")
        check("7.3 no further job was started", len(A.jobs) == 1 and len(B.jobs) == 1, f"A={A.states()} B={B.states()}")
        check("7.4 both slots released, nothing waiting", proxy_idle())
        check("7.5 status ends with the abort", any("bgebrochen" in s for s in r.statuses[-2:]), str(r.statuses[-3:]))
    finally:
        A.seconds, B.seconds = old_a, old

    for kind, text, kw in (
        ("several images", "mach es bunt", {"images": 4, "model": "edit-a"}),
        ("edit series", "--editserie", {"images": 2, "model": "txt2img", "edit_series_models": "Editor A, Editor B"}),
    ):
        A.reset(); B.reset()
        A.seconds = B.seconds = 6.0
        r = await env.call(text, cancel_after=4.0, **kw)
        A.seconds, B.seconds = 0.4, 2.2
        await asyncio.sleep(0.5)
        check(f"7.5 stop in {kind}: both jobs withdrawn, slots released",
              r.cancelled and A.count("POST", "/interrupt") == 1 and B.count("POST", "/interrupt") == 1 and proxy_idle(),
              f"A={A.states()} B={B.states()}")

    # the consumer closes the stream after the first result
    A.reset(); B.reset()
    r = await env.call("--los", history=los_history(), close_after=1)
    await asyncio.sleep(0.5)
    check("7.5c stream closed by the consumer: no further job, slots released",
          len(A.jobs) + len(B.jobs) <= 4 and proxy_idle() and not A.running and not B.running,
          f"A={A.states()} B={B.states()}")

    # stop in the very moment a job is handed to ComfyUI
    A.reset(); B.reset()
    A.prompt_delay = 2.0
    A.seconds = 6.0
    r = await env.call("eine Katze", cancel_on_status="Auftrag geht raus")
    await asyncio.sleep(0.5)
    check("7.5d stop during the submission (single image): the job is withdrawn all the same",
          r.cancelled and A.states() in (["interrupted"], ["deleted"]) and proxy_idle(), f"A={A.states()}")
    A.reset(); B.reset()
    A.prompt_delay = B.prompt_delay = 2.0
    A.seconds = B.seconds = 6.0
    r = await env.call("--los", history=los_history(), cancel_on_status="Auftrag geht raus")
    await asyncio.sleep(0.5)
    check("7.5e stop during the submission (series): no job renders on",
          r.cancelled and not A.running and not B.running and A.done() + B.done() == 0 and proxy_idle(),
          f"A={A.states()} B={B.states()}")
    A.prompt_delay = B.prompt_delay = 0.0
    A.seconds, B.seconds = 0.4, 2.2

    # stop while the first slot is still waited for
    A.reset(); B.reset()
    h1, h2 = Hold("fremd1"), Hold("fremd2")
    check("7.6 both cards held by others", h1.granted() and h2.granted())
    r = await env.call("--los", history=los_history(), cancel_after=2.5)
    check("7.7 waiting shows the queue position", r.has_status("wartet auf freie GPU"), str(r.statuses))
    check("7.8 the waiting slot request is gone after the stop", await queue_empty(), str(proxy_status().get("queue")))
    h1.release(); h2.release()
    check("7.9 nothing rendered, Alpaka idle", len(A.jobs) + len(B.jobs) == 0 and proxy_idle())


async def t_late(env, A, B):
    print("\n[8] second slot late or never")
    A.reset(); B.reset()
    hold = Hold()
    check("8.1 foreign job holds instance 1", hold.granted() and hold.data.get("instance") == A_NAME, str(hold.data))

    async def later():
        await asyncio.sleep(4.0)
        hold.release()

    rel = asyncio.ensure_future(later())
    r = await env.call("--los", history=los_history())
    await rel
    check("8.2 series starts on the free card and gets the other one later",
          r.text.count("![sim") == 6 and B.done() >= 1 and A.done() >= 1, f"A={A.done()} B={B.done()}")
    check("8.3 order intact", order_ok(r.text, [f"cat scene {i}" for i in range(1, 7)]))
    check("8.4 slots released", proxy_idle())

    A.reset(); B.reset()
    hold = Hold()
    check("8.5 foreign job holds instance 1 for the whole series", hold.granted())
    beat = True

    async def beats():
        while beat:
            await asyncio.get_running_loop().run_in_executor(None, hold.beat)
            await asyncio.sleep(3)

    hb = asyncio.ensure_future(beats())
    r = await env.call("--los 1,2,3", history=los_history())
    beat = False
    await hb
    check("8.6 series finishes on one card", r.text.count("![sim") == 3 and B.done() == 3 and A.done() == 0,
          f"A={A.done()} B={B.done()}")
    gone = await queue_empty()
    st = proxy_status()
    check("8.7 the open request for the second slot is withdrawn", gone, str(st.get("queue")))
    check("8.8 only the foreign slot is left", len(st.get("slots") or []) == 1, str(st.get("slots")))
    hold.release()
    check("8.9 idle after the foreign job", proxy_idle())

    # a chat request arrives during a parallel series
    A.reset(); B.reset()
    filt = env.filter

    async def chat_later():
        await asyncio.sleep(1.0)
        chat = ChatCall()
        texts = []
        slots_seen = []
        for _ in range(40):
            await asyncio.sleep(0.2)
            st = await asyncio.get_running_loop().run_in_executor(None, proxy_status)
            mine = next((q for q in st.get("queue") or [] if q.get("tag") == "chat-x"), None)
            if mine and len(st.get("slots") or []) == 2:
                own = env.module.Pipe._alpaka_queue_text(mine, st)
                texts.append((filt.Filter._queue_text(mine, st) if filt else own, own))
                slots_seen.append([(sl.get("jobs_total"), sl.get("jobs_done")) for sl in st["slots"]])
        return chat, texts, slots_seen

    c = asyncio.ensure_future(chat_later())
    r = await env.call("--los", history=los_history())
    t_series_end = time.monotonic()
    chat, texts, slots_seen = await c
    chat.join(20)
    check("8.10 series complete despite the waiting chat", r.text.count("![sim") == 6, r.text[:400])
    check("8.11 chat is served after the series", chat.status == 200 and chat.t_end and chat.t_end >= t_series_end - 0.3,
          f"status={chat.status}")
    lefts = [int(m.group(1)) for a, _ in texts for m in [re.search(r"noch (\d+) von 6 Bildern", a)] if m]
    check("8.12 wait text names the series and the images still to come",
          lefts and all("läuft noch eine Bildserie" in a for a, _ in texts if "Bildern" in a)
          and not any("Bildaufträge" in a for a, _ in texts), str([a for a, _ in texts][:4]))
    check("8.12b the number goes down while the series renders",
          len(set(lefts)) >= 2 and lefts == sorted(lefts, reverse=True) and 1 <= min(lefts) and max(lefts) <= 6, str(lefts))
    check("8.12c Alpaka's status carries size and progress on both slots",
          slots_seen and all(t == 6 for pair in slots_seen for t, _ in pair)
          and max(d for pair in slots_seen for _, d in pair) >= 3, str(slots_seen[-3:]))
    check("8.13 pipe copy of the wait text matches the filter", texts and all(a == b for a, b in texts), str(texts[:3]))
    check("8.14 idle afterwards", proxy_idle())

    # an image job waits behind a series
    A.reset(); B.reset()

    async def image_later():
        await asyncio.sleep(1.5)
        return await env.call("eine Katze")

    c = asyncio.ensure_future(image_later())
    r = await env.call("--los", history=los_history())
    single = await c
    behind = [s for s in single.statuses if "hinter einer Bildserie" in s]
    check("8.15 an image job behind a series says so, with the images still to come",
          behind and re.search(r"wartet auf freie GPU hinter einer Bildserie \(noch \d von 6 Bildern\)", behind[0])
          and "Position 1" in behind[0], str(single.statuses[:6]))
    check("8.16 both finish, the single image after the series",
          r.text.count("![sim") == 6 and "![sim" in single.text and proxy_idle(), single.text[:200])


CAUSE = "CUDA error: shared object initialization failed"
# Ollama's answer when its runner crashes while loading (taken from a
# real log): the cause stands at the very end of a long text
CRASH = {
    "status": 500,
    "error": (
        "llama-server process has terminated: exit status 0xc0000409: The system detected "
        "an overrun of a stack-based buffer in this application. This overrun could "
        "potentially allow a malicious user to gain control of this application.: " + CAUSE
    ),
}
USELESS = {"garbage": True}


async def t_attempts(env, A, B):
    """The pipe's own requests to Ollama when an attempt fails: thinking
    stays off, one repeat, the reason is shown."""
    print("\n[11] prompt list and translation: failed attempts")
    O = env.ollama
    ask = "Katze im Jahreslauf --serie 3"
    note = "ein Anlauf an das Prompt-Modell ist gescheitert"

    def thinks(bodies):  # what each request said about thinking
        return [b.get("think", "absent") for b in bodies]

    def listed(r):
        return "**Prompt-Serie**" in r.text and "scene number 3 of a cat" in r.text

    O.reset([CRASH])
    r = await env.call(ask)
    sent = O.prompts(stream=True)
    check("11.1 list request crashed once: the list arrives after one repeat",
          listed(r) and len(sent) == 2 and not r.error, f"{len(sent)} requests | {r.text[:300]}")
    check("11.2 the repeat keeps thinking off and the system role",
          thinks(sent) == [False, False] and all(b.get("system") for b in sent), str(thinks(sent)))
    check("11.3 the reason stands under Hinweise, with the cause from the end of Ollama's text",
          "Hinweise:" in r.text and note in r.text and CAUSE in r.text and "HTTP 500" in r.text, r.text[-500:])
    check("11.4 the status line names the second attempt", r.has_status("Serie (2. Anlauf)"), str(r.statuses))

    O.reset(no_think=True)
    r = await env.call(ask)
    sent = O.prompts(stream=True)
    check("11.5 model without thinking: think field left out, no note, no second-attempt label",
          listed(r) and thinks(sent) == [False, "absent"] and "gescheitert" not in r.text
          and not r.has_status("Anlauf"), f"{thinks(sent)} | {r.text[-300:]}")

    O.reset([CRASH, CRASH])
    r = await env.call(ask)
    sent = O.prompts(stream=True)
    check("11.6 crashed twice: error text with the cause, two requests, both with thinking off",
          "Prompt-Liste konnte nicht erzeugt werden" in r.text and CAUSE in r.text
          and thinks(sent) == [False, False], f"{thinks(sent)} | {r.text[:400]}")

    O.reset([USELESS])
    r = await env.call(ask)
    sent = O.prompts(stream=True)
    check("11.7 useless answer: asked again with the instruction inside the prompt, thinking still off",
          listed(r) and thinks(sent) == [False, False] and bool(sent[0].get("system"))
          and "system" not in sent[1] and sent[1]["prompt"].startswith(sent[0]["system"])
          and "gescheitert" not in r.text, f"{thinks(sent)} | {r.text[-300:]}")

    O.reset([USELESS, USELESS])
    r = await env.call(ask)
    sent = O.prompts(stream=True)
    check("11.8 useless twice: only the last attempt goes without the think field, and says so",
          listed(r) and thinks(sent) == [False, False, "absent"]
          and "letzter Anlauf ohne abgeschaltetes Denken" in r.text, f"{thinks(sent)} | {r.text[-300:]}")

    O.reset([CRASH], no_think=True)
    r = await env.call(ask)
    sent = O.prompts(stream=True)
    check("11.9 no thinking and a crash: think field dropped first, then one repeat",
          listed(r) and thinks(sent) == [False, "absent", "absent"] and note in r.text,
          f"{thinks(sent)} | {r.text[-300:]}")

    O.reset([{"status": 404, "error": "model 'llm' not found"}] * 4)
    r = await env.call(ask)
    sent = O.prompts(stream=True)
    check("11.10 lasting error: two requests, then the error text - no third or fourth try",
          "Prompt-Liste konnte nicht erzeugt werden" in r.text and "not found" in r.text and len(sent) == 2,
          f"{len(sent)} requests | {r.text[:300]}")

    O.reset([CRASH]); A.reset(); B.reset()
    r = await env.call("Katze im Jahreslauf --serie 2 --nowait")
    check("11.11 --nowait: both images rendered, the note stands with them",
          r.text.count("![sim") == 2 and note in r.text and CAUSE in r.text, r.text[:500])
    check("11.12 slots released", proxy_idle())

    pipe = env.new_pipe(translate_model="llm")
    tell = "eine Katze --translate 1"
    tnote = "ein Anlauf der Übersetzung ist gescheitert"

    O.reset([CRASH]); A.reset(); B.reset()
    r = await env.call(tell, pipe=pipe, show_prompt=True)
    sent = O.prompts(stream=False)
    check("11.13 translation crashed once: translated after one repeat, thinking off both times",
          A.prompts() + B.prompts() == ["EN eine Katze"] and thinks(sent) == [False, False],
          f"{A.prompts() + B.prompts()} {thinks(sent)}")
    check("11.14 info line: reason of the failed attempt, then 'übersetzt mit'",
          tnote in r.text and CAUSE in r.text and "übersetzt mit llm" in r.text, r.text[-500:])

    O.reset(no_think=True); A.reset(); B.reset()
    r = await env.call(tell, pipe=pipe, show_prompt=True)
    sent = O.prompts(stream=False)
    check("11.15 translation, model without thinking: think field left out, no note",
          A.prompts() + B.prompts() == ["EN eine Katze"] and thinks(sent) == [False, "absent"]
          and "gescheitert" not in r.text, f"{A.prompts() + B.prompts()} {thinks(sent)} | {r.text[-300:]}")

    O.reset([CRASH, CRASH]); A.reset(); B.reset()
    r = await env.call(tell, pipe=pipe, show_prompt=True)
    sent = O.prompts(stream=False)
    check("11.16 translation crashed twice: original prompt used, the message names the cause",
          A.prompts() + B.prompts() == ["eine Katze"] and len(sent) == 2
          and "Übersetzung fehlgeschlagen" in r.text and CAUSE in r.text, f"{A.prompts() + B.prompts()} | {r.text[-400:]}")

    O.reset([USELESS]); A.reset(); B.reset()
    r = await env.call(tell, pipe=pipe, show_prompt=True)
    sent = O.prompts(stream=False)
    check("11.17 empty translation: asked again with the instruction inside the prompt, thinking off",
          A.prompts() + B.prompts() == ["EN eine Katze"] and thinks(sent) == [False, False]
          and "system" not in sent[1], f"{A.prompts() + B.prompts()} {thinks(sent)}")

    O.reset()
    check("11.18 slots released, Alpaka idle", proxy_idle())


async def t_names(env, A, B):
    """Two instances, ONE output folder: ComfyUI numbers its files by
    looking into the folder and writes without a lock, so two instances
    that save at almost the same moment take the same file name. The
    pipe gives every instance its own addition to the file names."""
    print("\n[12] file names with a shared output folder")
    folder = {}
    A.folder = B.folder = folder
    own = {A_NAME: "sim_rtx-5070-ti", B_NAME: "sim_rtx-5060-ti"}
    four = "--los 1,2,3,4"

    def shown(r):  # file names of the images in the chat
        return re.findall(r"!\[([^\]]+)\]", r.text)

    def clash() -> bool:  # both took their number before the other one's file was there
        return any(a[0] < b[1] and b[0] < a[1] for a in A.saves for b in B.saves)

    try:
        A.reset(); B.reset(); folder.clear()
        A.seconds = B.seconds = 0.6
        r = await env.call(four, history=los_history())
        names = shown(r)
        check("12.1 the collision situation arose: both instances took their file number at the same time",
              clash(), f"A={A.saves} B={B.saves}")
        check("12.2 four images, four different files, none written twice",
              len(names) == 4 and len(set(names)) == 4 and sorted(folder) == sorted(names)
              and all(len(v) == 1 for v in folder.values()), f"{names} | {folder}")
        check("12.3 every instance got its own prefix, and only that one",
              set(A.prefixes()) == {own[A_NAME]} and set(B.prefixes()) == {own[B_NAME]},
              f"A={A.prefixes()} B={B.prefixes()}")
        check("12.4 every file was written by the instance it is named after",
              all(k.startswith(own[v[0][0]] + "_") for k, v in folder.items()), str(folder))
        by_prompt = {v[0][1]: k for k, v in folder.items()}
        marks = []
        for i in range(1, 5):
            marks += [f"cat scene {i}", by_prompt.get(f"cat scene {i}", "?")]
        check("12.5 every prompt is shown with the file that holds its image", order_ok(r.text, marks), r.text[:700])
        check("12.6 slots released", proxy_idle())

        A.reset(); B.reset(); folder.clear()
        pipe = env.new_pipe(instance_file_suffix="rtx 5070 ti = a\nRTX  5060 Ti=B-2")
        r = await env.call(four, history=los_history(), pipe=pipe)
        check("12.7 additions of one's own from the admin valve (names without regard to case and blanks)",
              set(A.prefixes()) == {"sim_a"} and set(B.prefixes()) == {"sim_B-2"}
              and len(set(shown(r))) == 4 and all(len(v) == 1 for v in folder.values()),
              f"A={A.prefixes()} B={B.prefixes()} {shown(r)}")

        A.reset(); B.reset(); folder.clear()
        pipe = env.new_pipe(instance_file_suffix="RTX 5070 Ti=8189, RTX 5060 Ti=mein zusatz/2_")
        r = await env.call(four, history=los_history(), pipe=pipe)
        check("12.8 a leading digit gets a letter in front, other characters become hyphens",
              set(A.prefixes()) == {"sim_i8189"} and set(B.prefixes()) == {"sim_mein-zusatz-2"},
              f"A={A.prefixes()} B={B.prefixes()}")

        A.reset(); B.reset(); folder.clear()
        pipe = env.new_pipe(instance_file_suffix="RTX 5070 Ti=x, RTX 5060 Ti=X")
        r = await env.call(four, history=los_history(), pipe=pipe)
        check("12.9 the same addition for both instances is ignored: the card names apply",
              set(A.prefixes()) == {own[A_NAME]} and set(B.prefixes()) == {own[B_NAME]}
              and len(set(shown(r))) == 4, f"A={A.prefixes()} B={B.prefixes()} {shown(r)}")

        A.reset(); B.reset(); folder.clear()
        B.fail_exec = lambda wf: True
        r = await env.call(four, history=los_history())
        check("12.10 a job repeated on the other instance is sent there with that one's addition",
              len(B.jobs) >= 1 and set(B.prefixes()) == {own[B_NAME]} and set(A.prefixes()) == {own[A_NAME]}
              and len(shown(r)) == 4 and all(n.startswith(own[A_NAME] + "_") for n in shown(r)),
              f"A={A.prefixes()} B={B.prefixes()} {shown(r)}")

        A.reset(); B.reset(); folder.clear()
        r = await env.call("eine Katze")
        check("12.11 single image: named after the instance that rendered it",
              shown(r) == [own[A_NAME] + "_00001_.png"] and A.prefixes() == [own[A_NAME]], f"{shown(r)} {A.prefixes()}")

        A.reset(); B.reset(); folder.clear()
        r = await env.call("Pop, fröhlich --start", model="song")
        check("12.12 audio: the addition follows the file name, the subfolder stays",
              A.prefixes() + B.prefixes() == ["audio/sim_rtx-5070-ti"], str(A.prefixes() + B.prefixes()))

        P = env.module.Pipe
        wf = {
            "1": {"class_type": "SaveImage", "inputs": {"filename_prefix": ["9", 0]}},
            "2": {"class_type": "Custom", "inputs": {"filename_prefix": "out/"}},
            "3": {"class_type": "KSampler", "inputs": {"seed": 1}},
        }
        before = json.dumps(wf)
        out = P._with_file_suffix(wf, "a")
        check("12.13 a prefix fed from another node stays, a bare folder gets the addition as file name, the original is untouched",
              out["1"]["inputs"]["filename_prefix"] == ["9", 0] and out["2"]["inputs"]["filename_prefix"] == "out/a"
              and json.dumps(wf) == before and P._with_file_suffix(wf, "") is wf, str(out))
        check("12.14 slots released, Alpaka idle", proxy_idle())
    finally:
        A.folder = B.folder = None


def proxy_version(path: Path) -> tuple:
    m = re.search(r"^version:\s*(\d+)\.(\d+)", path.read_text(encoding="utf-8"), re.M)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


LIST10 = "**Prompt-Serie**\n\n" + "\n".join(f"{i}. cat scene {i}" for i in range(1, 11))
JOINED = f"{B_NAME} kam während der Serie dazu"
BACK = f"{B_NAME} war zwischendurch nicht erreichbar und kam später wieder dazu"
GONE = f"{B_NAME} war nicht mehr erreichbar – der Rest lief ohne sie"
GONE_AGAIN = f"{B_NAME} war erneut nicht erreichbar"


class Looks:
    """Counts how often a pipe asks Alpaka which instances answer (GET
    /proxy/comfy, on which Alpaka probes them)."""

    def __init__(self, pipe):
        self.pipe = pipe
        self.times = []
        asked = pipe._comfy_overview

        async def counted():
            self.times.append(time.monotonic())
            return await asked()

        pipe._comfy_overview = counted

    def stop(self) -> int:
        self.pipe.__dict__.pop("_comfy_overview", None)
        return len(self.times)


def shares(text: str) -> dict:
    """The closing line "5× RTX 5070 Ti, 3× RTX 5060 Ti" as {card: images};
    a card named twice counts as -1."""
    out = {}
    for n, name in re.findall(r"(\d+)× (RTX 50[67]0 Ti)", text):
        out[name] = -1 if name in out else int(n)
    return out


async def wait_for(cond, timeout=30.0):
    end = time.monotonic() + timeout
    while not cond():
        if time.monotonic() > end:
            return False
        await asyncio.sleep(0.02)
    return True


async def t_grow(env, A, B):
    print("\n[13] an instance becomes reachable while a series runs")
    cats = [f"cat scene {i}" for i in range(1, 11)]

    # how often a series asks for the overview by itself
    A.reset(); B.reset()
    looks = Looks(env.pipe)
    r = await env.call("--los 1,2,3", history=los_history())
    base = looks.stop()
    looks = Looks(env.pipe)
    r = await env.call("--los", history=los_history())
    n = looks.stop()
    check("13.1 both instances in use: the series does not look again",
          n == base and r.text.count("![sim") == 6 and B.done() >= 1, f"3 jobs: {base}, 6 jobs: {n}")

    # instance 2 is started while the series runs
    A.reset(); B.reset()
    A.seconds, B.seconds = 1.0, 1.0
    B.stop()
    looks = Looks(env.pipe)

    async def starter():
        await wait_for(lambda: A.done() >= 1 and A.running)  # the second job renders
        await asyncio.sleep(0.3)
        B.start()
        return time.monotonic()

    s = asyncio.ensure_future(starter())
    try:
        r = await env.call("--los", history=los_history())
        t_up = await s
    finally:
        B.start() if B.server is None else None
    n = looks.stop()
    a_jobs, b_jobs = sorted(A.intervals()), sorted(B.intervals())
    check("13.2 instance started mid-series: all six images, in order",
          r.text.count("![sim") == 6 and order_ok(r.text, cats[:6]), r.text[:600])
    check("13.3 the new instance rendered part of the series",
          B.done() >= 1 and A.done() + B.done() == 6 and overlap(A, B), f"A={A.states()} B={B.states()}")
    nxt = next((j for j in a_jobs if j[0] > t_up), None)  # first job taken after the start
    check("13.4 it was noticed with the next job, and joined while that one rendered",
          bool(nxt and b_jobs) and nxt[0] - 0.05 <= b_jobs[0][0] < nxt[1],
          f"up={t_up:.2f} next={nxt} B={b_jobs[:1]}")
    check("13.5 note says that it joined", JOINED in r.text and "nicht mehr erreichbar" not in r.text, r.text[-500:])
    got = shares(r.text)
    check("13.6 closing line names both cards", got.get(A_NAME, 0) + got.get(B_NAME, 0) == 6 and got.get(B_NAME, 0) >= 1,
          f"{got} {r.text[-300:]}")
    before = sum(1 for j in a_jobs if b_jobs and j[0] <= b_jobs[0][0])  # jobs taken until it joined
    check("13.7 asked once before each of those jobs, not afterwards",
          bool(b_jobs) and before >= 2 and n - base == before, f"looks={n - base} jobs until then={before}")
    check("13.8 slots released", proxy_idle())

    # instance 2 never comes
    A.reset(); B.reset()
    A.seconds = 0.4
    B.stop()
    looks = Looks(env.pipe)
    try:
        r = await env.call("--los", history=los_history())
    finally:
        B.start()
    n = looks.stop()
    check("13.9 instance stays away: series finishes on one card, nothing said about it",
          r.text.count("![sim") == 6 and A.done() == 6 and B.done() == 0 and B_NAME not in r.text, r.text[-400:])
    check("13.10 asked once before every job but the last", n - base == 5, f"looks={n - base}")
    check("13.11 idle, no slot request left behind", proxy_idle() and await queue_empty())

    # instance 2 drops out and comes back
    A.reset(); B.reset()
    A.seconds, B.seconds = 1.0, 1.0

    async def bounce():
        await wait_for(lambda: B.running)
        await asyncio.sleep(0.2)
        B.stop()
        await wait_for(lambda: len(A.jobs) >= 2)  # the lost job is being repeated
        B.start()
        return time.monotonic()

    k = asyncio.ensure_future(bounce())
    try:
        r = await env.call("--los", history=los_history(LIST10, "Katzen --serie 10"))
        t_back = await k
    finally:
        B.start() if B.server is None else None
    late = [j for j in B.intervals() if j[0] > t_back]
    check("13.12 instance lost and started again: all ten images, in order",
          r.text.count("![sim") == 10 and order_ok(r.text, cats), r.text[:600])
    check("13.13 it rendered again after its return", len(late) >= 1 and B.done() == len(late),
          f"A={A.states()} B={B.states()}")
    check("13.14 one note tells both, the earlier one is replaced",
          BACK in r.text and GONE not in r.text and JOINED not in r.text, r.text[-500:])
    got = shares(r.text)
    check("13.15 closing line: one entry per card, ten images together",
          got.get(A_NAME, 0) + got.get(B_NAME, 0) == 10 and got.get(B_NAME, 0) == B.done(), f"{got} {r.text[-300:]}")
    lost_on_b = [p for j, p in zip(sorted(B.jobs.values(), key=lambda j: j["number"]), B.prompts()) if j["state"] == "lost"]
    check("13.16 the job that was lost there did not go to that instance again",
          len(lost_on_b) == 1 and B.prompts().count(lost_on_b[0]) == 1 and A.prompts().count(lost_on_b[0]) == 1,
          f"lost={lost_on_b} B={B.prompts()}")
    check("13.17 slots released", proxy_idle())

    # ... and drops out a second time
    A.reset(); B.reset()
    A.seconds, B.seconds = 1.0, 1.0
    looks = Looks(env.pipe)
    marks = {}

    async def bounce_twice():
        await wait_for(lambda: B.running)
        await asyncio.sleep(0.2)
        B.stop()
        await wait_for(lambda: len(A.jobs) >= 2)
        B.start()
        first = len(B.jobs)
        await wait_for(lambda: len(B.jobs) > first and B.running)  # it renders again
        await asyncio.sleep(0.2)
        B.stop()
        marks["stop2"] = time.monotonic()
        await wait_for(lambda: len(A.jobs) >= 5)
        B.start()
        marks["jobs"] = len(B.jobs)
        marks["up3"] = time.monotonic()

    k = asyncio.ensure_future(bounce_twice())
    try:
        r = await env.call("--los", history=los_history(LIST10, "Katzen --serie 10"))
        await k
    finally:
        B.start() if B.server is None else None
    looks.stop()
    check("13.18 lost twice: all ten images, in order",
          r.text.count("![sim") == 10 and order_ok(r.text, cats) and A.done() == 10, f"A={A.states()} B={B.states()}")
    check("13.19 after the second loss the instance gets no further job",
          "up3" in marks and len(B.jobs) == marks.get("jobs") == 2 and A.done() - sum(1 for j in A.intervals() if j[0] < marks["up3"]) >= 2,
          f"B jobs={len(B.jobs)} marks={marks} A={len(A.jobs)}")
    check("13.20 and the series does not ask for it any more",
          "stop2" in marks and not any(t > marks["stop2"] for t in looks.times),
          f"{[round(t - marks.get('stop2', 0), 2) for t in looks.times]}")
    check("13.21 notes: came back once, then left out",
          BACK in r.text and GONE_AGAIN in r.text and "nicht mehr verwendet" in r.text and GONE not in r.text, r.text[-600:])
    check("13.22 slots released", proxy_idle())

    # an instance that was left out for its failures stays out
    A.reset(); B.reset()
    A.seconds, B.seconds = 0.6, 0.3
    B.fail_exec = lambda wf: True
    looks = Looks(env.pipe)
    r = await env.call("--los", history=los_history(LIST10, "Katzen --serie 10"))
    n = looks.stop()
    check("13.23 instance left out after two failures: all ten images from the other card",
          r.text.count("![sim") == 10 and A.done() == 10 and "nicht mehr verwendet" in r.text and len(B.jobs) == 4,
          f"A={A.done()} B jobs={len(B.jobs)} {r.text[-400:]}")
    check("13.24 it is not asked for again and does not come back", n == base and JOINED not in r.text and BACK not in r.text,
          f"looks={n - base}")
    check("13.25 slots released", proxy_idle())

    # parallel_series off: one instance per series, as before
    A.reset(); B.reset()
    A.seconds, B.seconds = 0.4, 0.4
    pipe = env.new_pipe(parallel_series=False)
    looks = Looks(pipe)
    r = await env.call("--los", history=los_history(), pipe=pipe)
    n = looks.stop()
    check("13.26 parallel_series off: one card, no looking again",
          r.text.count("![sim") == 6 and min(A.done(), B.done()) == 0 and n == base, f"A={A.done()} B={B.done()} looks={n - base}")
    check("13.27 slots released", proxy_idle())


async def t_v55(env, A, B, proxy55: Path):
    """Alpaka v5.5: two slots, but no progress fields in the status."""
    print("\n[10] Alpaka v5.5 (several instances, no progress in the status)")
    proc = start_proxy(proxy55, ENV_TWO)
    try:
        A.reset(); B.reset()
        filt = env.filter

        async def chat_later():
            await asyncio.sleep(1.0)
            chat = ChatCall()
            texts = []
            for _ in range(20):
                await asyncio.sleep(0.2)
                st = await asyncio.get_running_loop().run_in_executor(None, proxy_status)
                mine = next((q for q in st.get("queue") or [] if q.get("tag") == "chat-x"), None)
                if mine and len(st.get("slots") or []) == 2:
                    own = env.module.Pipe._alpaka_queue_text(mine, st)
                    texts.append((filt.Filter._queue_text(mine, st) if filt else own, own))
            return chat, texts

        c = asyncio.ensure_future(chat_later())
        r = await env.call("--los", history=los_history())
        chat, texts = await c
        chat.join(20)
        check("10.1 v5.5 ignores the progress fields: series runs on both cards",
              r.text.count("![sim") == 6 and A.done() >= 1 and B.done() >= 1 and not r.error, r.text[:300])
        check("10.2 wait text names the series, without numbers",
              texts and all("läuft noch eine Bildserie ..." in a for a, _ in texts), str(texts[:3]))
        check("10.3 idle afterwards", chat.status == 200 and proxy_idle())
    finally:
        stop_proxy(proc)


async def t_fallbacks(env, A, B, proxy_file: Path, old_proxy: Path):
    """Runs with other proxies; returns the proxy process to stop."""
    print("\n[9] one instance, no instance list, older Alpaka, no Alpaka")
    proc = start_proxy(proxy_file, ENV_ONE)
    try:
        A.reset(); B.reset()
        w = Watch()
        r = await env.call("--los 1,2,3,4", history=los_history())
        w.stop()
        check("9.1 one instance: four images one after another", r.text.count("![sim") == 4 and A.done() == 4 and B.done() == 0)
        check("9.2 one slot only", w.max_slots == 1, f"max={w.max_slots}")
        check("9.3 no card names with a single instance", A_NAME not in r.text and not r.has_status(A_NAME), r.text[-300:])
        check("9.3b one instance: file name prefix unchanged", set(A.prefixes()) == {"sim"}, str(A.prefixes()))
        check("9.4 idle", proxy_idle())
        looks = Looks(env.pipe)
        await env.call("--los 1,2", history=los_history())
        short = looks.stop()
        looks = Looks(env.pipe)
        await env.call("--los", history=los_history())
        check("9.4b one instance: a series never looks for further ones", looks.stop() == short,
              f"2 jobs: {short}, 6 jobs: {len(looks.times)}")
    finally:
        stop_proxy(proc)

    proc = start_proxy(proxy_file, [])
    try:
        A.reset(); B.reset()
        pipe = env.new_pipe(comfy_url=B_URL)
        r = await env.call("eine Katze", pipe=pipe)
        check("9.5 Alpaka without instance list: the valve decides", B.done() == 1 and A.done() == 0 and "![" in r.text, r.text[:300])
        r = await env.call("mach es bunt", images=3, model="edit-a", pipe=pipe)
        check("9.6 several images run on the valve instance", B.done() == 4 and A.done() == 0 and r.text.count("![sim") == 3,
              f"A={A.done()} B={B.done()}")
        check("9.7 idle", proxy_idle())
    finally:
        stop_proxy(proc)

    if old_proxy:
        proc = start_proxy(old_proxy, None)
        try:
            A.reset(); B.reset()
            r = await env.call("eine Katze --seed 3")
            check("9.8 Alpaka v5.4: single image as before", A.done() == 1 and "![" in r.text and A_NAME not in r.text, r.text[:300])
            w = Watch()
            r = await env.call("--los 1,2,3", history=los_history())
            w.stop()
            check("9.9 Alpaka v5.4: series one after another", r.text.count("![sim") == 3 and A.done() == 4 and B.done() == 0,
                  f"A={A.done()} B={B.done()} {r.text[:300]}")
            r = await env.call("--editserie", images=2, model="txt2img", edit_series_models="Editor A, Editor B")
            check("9.10 Alpaka v5.4: edit series", r.text.count("![sim") == 4, r.text[:400])
            r = await env.call("--unload-comfy")
            check("9.11 Alpaka v5.4: --unload-comfy frees the valve instance", A.count("POST", "/free") >= 1, r.text)
            st = proxy_status()
            check("9.12 idle", not st.get("queue") and st.get("inflight") is None, str(st)[:300])
        finally:
            stop_proxy(proc)
    else:
        print("  (no older Alpaka given - 9.8 to 9.12 skipped)")

    A.reset(); B.reset()
    pipe = env.new_pipe(use_alpaka_proxy=False)
    r = await env.call("eine Katze", pipe=pipe)
    check("9.13 without Alpaka: single image on the valve instance", A.done() == 1 and "![" in r.text, r.text[:300])
    r = await env.call("mach es bunt", images=3, model="edit-a", pipe=pipe)
    check("9.14 without Alpaka: several images one after another", A.done() == 4 and B.done() == 0 and r.text.count("![sim") == 3)
    r = await env.call("--los 1,2", history=los_history(), pipe=pipe)
    check("9.15 without Alpaka: series", r.text.count("![sim") == 2 and A.done() == 6 and B.done() == 0,
          f"A={A.done()} B={B.done()} {r.text[:200]}")
    check("9.16 without Alpaka: file name prefixes unchanged", set(A.prefixes()) == {"sim", "edit_a"}, str(A.prefixes()))


async def main():
    args = [a for a in sys.argv[1:] if not a.startswith("only=")]
    only = next((a[5:] for a in sys.argv[1:] if a.startswith("only=")), "")
    pipe_file, proxy_file = Path(args[0]).resolve(), Path(args[1]).resolve()
    # older proxies: below v5.5 = one slot (9.8 ff.), v5.5 = group 10
    older = [Path(a).resolve() for a in args[2:]]
    old_proxy = next((p for p in older if proxy_version(p) < (5, 5)), None)
    proxy55 = next((p for p in older if proxy_version(p) == (5, 5)), None)
    filter_file = proxy_file.with_name("ollama-status.py")

    busy = []
    for port in (11435, 11436, 8189, 8190):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
            busy.append(port)
        except OSError:
            pass
    if busy:
        print(
            "Port(s) in use: " + ", ".join(str(b) for b in busy) + ". The simulation needs the "
            "ports of the real services (Alpaka 11435, Ollama 11436, ComfyUI 8189/8190) and "
            "only runs where those are not running."
        )
        return 2

    ollama = SimOllama()
    shared = set()
    A = SimComfy(8189, A_NAME, seconds=0.4, inputs=shared, color=(200, 60, 60))
    B = SimComfy(8190, B_NAME, seconds=2.2, inputs=shared, color=(60, 60, 200))
    env = Env(pipe_file)
    env.ollama = ollama
    env.filter = None
    if filter_file.is_file():
        spec = importlib.util.spec_from_file_location("filter_under_test", filter_file)
        env.filter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(env.filter)
    else:
        print(f"({filter_file.name} not found next to the proxy - filter checks skipped)")
    print(f"pipe {pipe_file.name}: {env.module.__doc__.split('version:')[1].split()[0]}")

    groups = [
        ("single", t_single), ("offline", t_offline), ("multi", t_multi), ("series", t_series),
        ("editserie", t_editserie), ("robust", t_robust), ("stop", t_stop), ("late", t_late),
        ("attempts", t_attempts), ("names", t_names), ("grow", t_grow),
    ]
    started = time.time()
    proc = start_proxy(proxy_file, ENV_TWO)
    try:
        for name, fn in groups:
            if only and only not in name:
                continue
            try:
                await fn(env, A, B)
            except Exception:
                traceback.print_exc()
                check(f"{name}: ran through", False, "exception, see above")
            A.reset(); B.reset()
            A.seconds, B.seconds = 0.4, 2.2
    finally:
        stop_proxy(proc)
    if not only or only in "fallbacks":
        try:
            await t_fallbacks(env, A, B, proxy_file, old_proxy)
        except Exception:
            traceback.print_exc()
            check("fallbacks: ran through", False, "exception, see above")
    if proxy55 and (not only or only in "v55"):
        try:
            await t_v55(env, A, B, proxy55)
        except Exception:
            traceback.print_exc()
            check("v55: ran through", False, "exception, see above")

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)} of {len(RESULTS)} checks passed in {time.time() - started:.0f} s")
    for name, _, detail in failed:
        print("  FAILED:", name, "|", detail[:300])
    A.close(); B.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
