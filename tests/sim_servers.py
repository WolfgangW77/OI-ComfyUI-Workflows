"""Simulated ComfyUI and Ollama for the pipe tests (standard library
only; the test image comes from Pillow if it is installed).

SimComfy  answers the calls the pipe makes: /prompt, /history/<id>,
          /queue, /interrupt, /view, /upload/image, /object_info/<x>,
          /free, /system_stats. One job renders at a time, like a real
          instance. Speed and failures are adjustable per instance.
SimOllama answers the series list request (streamed JSON), the
          translation (not streamed), /api/show, /api/ps and unloads.
"""
import io
import json
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


def _png(color) -> bytes:
    try:
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (96, 64), color).save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        # 1x1 PNG, enough where Pillow is missing
        import base64

        return base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
            "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
        )


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, obj, status=200):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""


class SimComfy:
    """One ComfyUI instance.

    seconds      render time of one job
    slow_jobs    {job number of this instance: seconds} for single jobs
    prompt_delay seconds between taking a job and answering /prompt
    inputs       set of uploaded file names; pass the SAME set to two
                 instances to simulate the shared input folder
    fail_exec    callable(workflow) -> bool: the job ends with an
                 execution error (history status "error")
    reject       callable(workflow) -> text or None: /prompt answers
                 HTTP 400 with that text
    check_inputs a LoadImage whose file is not in inputs is rejected
                 (what a real instance does with an unknown file)
    folder       None: files are called sim<port>_<job>_<i>.png.
                 A dict (pass the SAME one to two instances): the shared
                 output folder, with ComfyUI's way of naming - when a job
                 has rendered, the instance looks into the folder, takes
                 the highest number with the save node's filename_prefix
                 plus one, and only write_seconds later the file is
                 there. No lock, as in ComfyUI; the gap is far longer
                 than the real one so that two instances that finish
                 close to each other take the same number for certain.
                 folder[name] = [who wrote it, prompt text, ...], one
                 entry per write - two entries are an overwritten file.
    """

    def __init__(self, port, name, seconds=0.4, inputs=None, color=(200, 60, 60)):
        self.port = port
        self.name = name
        self.seconds = seconds
        self.inputs = inputs if inputs is not None else set()
        self.folder = None
        self.write_seconds = 1.5
        self.saves = []  # (looked into the folder at, file written at)
        self.slow_jobs = {}
        self.prompt_delay = 0.0
        self.fail_exec = None
        self.reject = None
        self.check_inputs = True
        self.png = _png(color)
        self.lock = threading.Condition()
        self.pending = []  # job ids
        self.running = None
        self.jobs = {}  # id -> {"wf", "number", "start", "end", "state", "stop"}
        self.history = {}
        self.calls = []  # (method, path, time)
        self.counter = 0
        self.dead = False
        self.server = None
        self._alive = True
        threading.Thread(target=self._render_loop, daemon=True).start()
        self.start()

    # -- the "GPU" -----------------------------------------------------

    def _render_loop(self):
        while self._alive:
            with self.lock:
                while not self.pending and self._alive:
                    self.lock.wait(0.2)
                if not self._alive:
                    return
                jid = self.pending.pop(0)
                job = self.jobs[jid]
                job["state"] = "running"
                job["start"] = time.monotonic()
                self.running = jid
            end = time.monotonic() + self.slow_jobs.get(job["number"], self.seconds)
            while time.monotonic() < end and not job["stop"] and not self.dead:
                time.sleep(0.02)
            write = None  # (history entry, file names) of a job that went through
            with self.lock:
                self.running = None
                job["end"] = time.monotonic()
                if self.dead:
                    job["state"] = "lost"
                    continue
                wf = job["wf"]
                if job["stop"]:
                    job["state"] = "interrupted"
                    self.history[jid] = {
                        "outputs": {},
                        "status": {
                            "status_str": "error",
                            "completed": False,
                            "messages": [["execution_interrupted", {}]],
                        },
                    }
                elif self.fail_exec and self.fail_exec(wf):
                    job["state"] = "error"
                    self.history[jid] = {
                        "outputs": {},
                        "status": {
                            "status_str": "error",
                            "completed": False,
                            "messages": [
                                ["execution_error", {"exception_message": "simulated"}]
                            ],
                        },
                    }
                else:
                    names: list = []
                    entry = {
                        "outputs": self._outputs(wf, job["number"], names),
                        "status": {"status_str": "success", "completed": True},
                    }
                    if not names:
                        job["state"] = "done"
                        self.history[jid] = entry
                    else:
                        write = (entry, names)
            if write is not None:
                # shared output folder: the number was taken when the job
                # had rendered, the file appears only now - nothing keeps
                # the other instance from taking the same number meanwhile
                looked = time.monotonic()
                time.sleep(self.write_seconds)
                text = next(
                    (
                        str((n.get("inputs") or {}).get("text"))
                        for n in wf.values()
                        if n.get("class_type") == "CLIPTextEncode"
                    ),
                    "",
                )
                for name in write[1]:
                    self.folder.setdefault(name, []).append((self.name, text))
                with self.lock:
                    self.saves.append((looked, time.monotonic()))
                    job["state"] = "done"
                    self.history[jid] = write[0]

    def _next_number(self, prefix: str) -> int:
        """ComfyUI's folder_paths.get_save_image_path: the highest number
        among the files '<prefix>_<number>_...' plus one. What stands
        between the prefix and the next '_' counts as the number; if it
        is not one, the file counts as number 0."""
        best = 0
        start = (prefix + "_").lower()
        for name in list(self.folder):
            if name.lower().startswith(start):
                token = name[len(start):].split(".")[0].split("_")[0]
                try:
                    best = max(best, int(token))
                except ValueError:
                    pass
        return best + 1

    def _outputs(self, wf: dict, number: int, names=None) -> dict:
        batch = 1
        for node in wf.values():
            size = (node.get("inputs") or {}).get("batch_size")
            if isinstance(size, int) and size > 1:
                batch = size
        out = {}
        for nid, node in wf.items():
            ctype = node.get("class_type")
            if ctype == "SaveImage" and self.folder is not None:
                prefix = str((node.get("inputs") or {}).get("filename_prefix") or "ComfyUI")
                first = self._next_number(prefix)
                files = [f"{prefix}_{first + i:05d}_.png" for i in range(batch)]
                if names is not None:
                    names.extend(files)
                out[nid] = {
                    "images": [{"filename": f, "subfolder": "", "type": "output"} for f in files]
                }
            elif ctype == "SaveImage":
                out[nid] = {
                    "images": [
                        {
                            "filename": f"sim{self.port}_{number:05d}_{i}.png",
                            "subfolder": "",
                            "type": "output",
                        }
                        for i in range(batch)
                    ]
                }
            elif ctype == "SaveAudio":
                out[nid] = {
                    "audio": [
                        {
                            "filename": f"sim{self.port}_{number:05d}.flac",
                            "subfolder": "audio",
                            "type": "output",
                        }
                    ]
                }
        return out

    # -- HTTP ----------------------------------------------------------

    def start(self):
        outer = self
        self.dead = False

        class H(_Handler):
            def _gate(self) -> bool:
                if outer.dead:
                    # a crashed instance: the open connection just ends
                    self.close_connection = True
                    try:
                        self.connection.close()
                    except Exception:
                        pass
                    return False
                return True

            def do_GET(self):
                if not self._gate():
                    return
                url = urlparse(self.path)
                outer.calls.append(("GET", url.path, time.monotonic()))
                if url.path == "/system_stats":
                    self._json({"system": {"argv": []}, "devices": [{"name": outer.name}]})
                elif url.path.startswith("/history/"):
                    jid = url.path.rsplit("/", 1)[-1]
                    with outer.lock:
                        entry = outer.history.get(jid)
                    self._json({jid: entry} if entry else {})
                elif url.path == "/queue":
                    with outer.lock:
                        run = [[0, outer.running, {}, {}, []]] if outer.running else []
                        pend = [[i, j, {}, {}, []] for i, j in enumerate(outer.pending, 1)]
                    self._json({"queue_running": run, "queue_pending": pend})
                elif url.path == "/view":
                    name = (parse_qs(url.query).get("filename") or [""])[0]
                    data = b"fLaC" + b"\0" * 64 if name.endswith(".flac") else outer.png
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif url.path.startswith("/object_info"):
                    self._json({})
                else:
                    self._json({})

            def do_POST(self):
                if not self._gate():
                    return
                raw = self._body()
                url = urlparse(self.path)
                outer.calls.append(("POST", url.path, time.monotonic()))
                if url.path == "/prompt":
                    try:
                        wf = json.loads(raw)["prompt"]
                    except Exception:
                        self._json({"error": "bad request"}, 400)
                        return
                    text = outer.reject(wf) if outer.reject else None
                    if text is None and outer.check_inputs:
                        for node in wf.values():
                            if node.get("class_type") == "LoadImage":
                                image = (node.get("inputs") or {}).get("image")
                                if image not in outer.inputs:
                                    text = f"Invalid image file: {image}"
                    if text is not None:
                        self._json({"error": {"message": text}, "node_errors": {}}, 400)
                        return
                    with outer.lock:
                        outer.counter += 1
                        jid = str(uuid.uuid4())
                        outer.jobs[jid] = {
                            "wf": wf,
                            "number": outer.counter,
                            "start": None,
                            "end": None,
                            "state": "pending",
                            "stop": False,
                        }
                        outer.pending.append(jid)
                        outer.lock.notify_all()
                        number = outer.counter
                    if outer.prompt_delay:
                        time.sleep(outer.prompt_delay)
                    try:
                        self._json({"prompt_id": jid, "number": number, "node_errors": {}})
                    except OSError:
                        pass  # the client went away meanwhile
                elif url.path == "/queue":
                    try:
                        delete = json.loads(raw).get("delete") or []
                    except Exception:
                        delete = []
                    with outer.lock:
                        for jid in delete:
                            if jid in outer.pending:
                                outer.pending.remove(jid)
                                outer.jobs[jid]["state"] = "deleted"
                    self._json({})
                elif url.path == "/interrupt":
                    with outer.lock:
                        if outer.running:
                            outer.jobs[outer.running]["stop"] = True
                    self._json({})
                elif url.path == "/upload/image":
                    m = re.search(rb'filename="([^"]+)"', raw)
                    name = m.group(1).decode() if m else "upload.png"
                    outer.inputs.add(name)
                    self._json({"name": name, "subfolder": "", "type": "input"})
                else:  # /free and anything else
                    self._json({})

        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        """The instance dies: no new connections, open ones end, the
        running job is lost."""
        self.dead = True
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def close(self):
        self.stop()
        self._alive = False

    # -- what the tests ask --------------------------------------------

    def count(self, method, path) -> int:
        return sum(1 for c in self.calls if c[0] == method and c[1] == path)

    def reset(self):
        with self.lock:
            self.calls.clear()
            self.jobs.clear()
            self.history.clear()
            self.pending.clear()
            self.counter = 0
            self.saves.clear()
        self.slow_jobs = {}
        self.prompt_delay = 0.0
        self.fail_exec = None
        self.reject = None
        self.check_inputs = True

    def states(self) -> list:
        return [j["state"] for j in sorted(self.jobs.values(), key=lambda j: j["number"])]

    def done(self) -> int:
        return sum(1 for j in self.jobs.values() if j["state"] == "done")

    def intervals(self) -> list:
        return [
            (j["start"], j["end"])
            for j in self.jobs.values()
            if j["start"] is not None and j["end"] is not None
        ]

    def prefixes(self) -> list:
        """filename_prefix of the save nodes of all accepted jobs, in order."""
        out = []
        for j in sorted(self.jobs.values(), key=lambda j: j["number"]):
            for node in j["wf"].values():
                if node.get("class_type") in ("SaveImage", "SaveAudio"):
                    out.append((node.get("inputs") or {}).get("filename_prefix"))
        return out

    def prompts(self) -> list:
        """The prompt texts of all accepted jobs, in order."""
        out = []
        for j in sorted(self.jobs.values(), key=lambda j: j["number"]):
            for node in j["wf"].values():
                if node.get("class_type") == "CLIPTextEncode":
                    out.append(str((node.get("inputs") or {}).get("text")))
                    break
        return out


class SimOllama:
    """plan: rules for the next requests that carry a prompt, used up in
    order - {"status": 500, "error": "..."} answers with that HTTP error
    (a crashed model load), {"garbage": True} answers 200 with a text
    that is of no use (no JSON for a list, empty for a translation).
    no_think: every request with a think field gets Ollama's HTTP 400
    '"model" does not support thinking' (does not use up the plan)."""

    def __init__(self, port=11436):
        self.port = port
        self.calls = []  # (path, body, time)
        self.plan = []
        self.no_think = False
        outer = self

        class H(_Handler):
            def do_GET(self):
                self._json({"models": []})

            def do_POST(self):
                try:
                    body = json.loads(self._body() or b"{}")
                except Exception:
                    body = {}
                outer.calls.append((self.path, body, time.monotonic()))
                model = body.get("model")
                if self.path.startswith("/api/show"):
                    self._json({"capabilities": ["completion", "vision"]})
                    return
                if (
                    body.get("keep_alive") == 0
                    and not body.get("prompt")
                    and not body.get("messages")
                ):
                    self._json({"model": model, "done": True, "done_reason": "unload"})
                    return
                if outer.no_think and "think" in body:
                    self._json({"error": f'"{model}" does not support thinking'}, 400)
                    return
                rule = outer.plan.pop(0) if outer.plan else {}
                if rule.get("status"):
                    time.sleep(float(rule.get("seconds", 0.2)))
                    self._json({"error": rule.get("error", "boom")}, int(rule["status"]))
                    return
                garbage = bool(rule.get("garbage"))
                seconds = float((body.get("options") or {}).get("fake_seconds", 0.3))
                if body.get("stream") is False:
                    time.sleep(seconds)
                    prompt = str(body.get("prompt") or "")
                    m = re.search(r"Text:\n(.*?)\n\nEnglish:", prompt, re.S)
                    text = "" if garbage else "EN " + (m.group(1) if m else prompt)
                    self._json({"model": model, "response": text, "done": True})
                    return
                # streamed: a prompt list if a JSON schema asks for one
                fmt = body.get("format")
                if garbage:
                    text = "this is not the JSON that was asked for"
                elif isinstance(fmt, dict):
                    n = int(
                        ((fmt.get("properties") or {}).get("prompts") or {}).get("minItems")
                        or 3
                    )
                    text = json.dumps(
                        {"prompts": [{"prompt": f"scene number {i} of a cat"} for i in range(1, n + 1)]}
                    )
                else:
                    text = "hello from the simulated model"
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Connection", "close")
                self.end_headers()
                key = "message" if self.path.startswith("/api/chat") else "response"
                pieces = [text[i : i + 24] for i in range(0, len(text), 24)] or [""]
                try:
                    for piece in pieces:
                        time.sleep(seconds / len(pieces))
                        value = {"role": "assistant", "content": piece} if key == "message" else piece
                        line = {"model": model, key: value, "done": False}
                        self.wfile.write((json.dumps(line) + "\n").encode())
                        self.wfile.flush()
                    self.wfile.write(
                        (json.dumps({"model": model, "done": True, "done_reason": "stop"}) + "\n").encode()
                    )
                    self.wfile.flush()
                except Exception:
                    pass
                self.close_connection = True

        self.server = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def count(self, path) -> int:
        return sum(1 for c in self.calls if c[0].startswith(path))

    def reset(self, plan=None, no_think=False):
        self.calls.clear()
        self.plan[:] = list(plan or [])
        self.no_think = no_think

    def prompts(self, stream: bool) -> list:
        """Bodies of the requests that carried a prompt: the streamed
        ones (prompt list) or the others (translation)."""
        return [
            b for _, b, _ in self.calls
            if b.get("prompt") and (b.get("stream") is not False) == stream
        ]
