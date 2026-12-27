#!/usr/bin/env python3
"""Render game/test_audio.html?offline in headless Chrome (the real audio.js + real decoding).

Writes <out>.wav and prints peak / clipping / load errors. Usage: audio_render_browser.py out.wav
"""
import base64
import functools
import http.server
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
NODE = r"""
const [port, url] = process.argv.slice(2);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let targets;
for (let i = 0; i < 100; i++) {
  try { targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (targets.some(t => t.type === 'page')) break; } catch {}
  await sleep(100);
}
const ws = new WebSocket(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0; const pending = new Map(); const problems = [];
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.id) pending.get(m.id)?.(m);
  else if (m.method === 'Runtime.exceptionThrown') problems.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  else if (m.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(m.params.type)) problems.push(m.params.args.map((a) => a.value || a.description).join(' '));
};
const send = (method, params = {}) => new Promise((r) => { pending.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
const evaluate = async (expression) => (await send('Runtime.evaluate', { expression, returnByValue: true })).result.result.value;
await send('Runtime.enable'); await send('Page.enable'); await send('Page.navigate', { url });
let result;
for (let i = 0; i < 600 && !result; i++) { await sleep(300); result = await evaluate('window.result'); if (problems.length && i > 100) break; }
const pcm = result ? await evaluate('window.pcm') : '';
process.stdout.write(JSON.stringify({ result, problems, pcm }));
ws.close();
"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main(out):
    handler = functools.partial(Quiet, directory=str(ROOT / "game"))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = 9400 + server.server_port % 500
    with tempfile.TemporaryDirectory() as tmp:
        chrome = subprocess.Popen(
            [CHROME, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={tmp}/p",
             "--no-first-run", "--autoplay-policy=no-user-gesture-required", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            script = Path(tmp) / "cdp.mjs"
            script.write_text(NODE)
            url = f"http://127.0.0.1:{server.server_port}/test_audio.html?offline"
            raw = subprocess.run(["node", str(script), str(port), url], capture_output=True, text=True, timeout=240)
            if raw.returncode:
                sys.exit(raw.stderr)
            data = json.loads(raw.stdout)
        finally:
            chrome.terminate()
            chrome.wait()
            server.shutdown()
    print("result:", data["result"])
    print("page problems:", data["problems"][:10])
    if data["pcm"]:
        pcm = np.frombuffer(base64.b64decode(data["pcm"]), dtype="<i2").reshape(-1, 2)
        sf.write(out, pcm, 44100)


if __name__ == "__main__":
    main(sys.argv[1])
