#!/usr/bin/env python3
"""ByteOS OTA-Server.

Ein winziger Update-Server fuer ByteOS-Apps - ohne Fremdbibliotheken, nur
Python-Standardbibliothek, damit er auf jedem Hoster sofort laeuft.

  Website  GET  /            Upload-Seite (APK + Version + Beschreibung)
  Upload   POST /api/upload  APK entgegennehmen (Token noetig)
  Katalog  GET  /api/manifest   Liste aller Apps (die OTA-App fragt das ab)
  Download GET  /api/download/<datei>

Der Upload ist mit einem Token geschuetzt: nur wer BYTEOS_OTA_TOKEN kennt,
kann etwas hochladen. Herunterladen darf jeder - die Geraete brauchen kein
Geheimnis, und die APKs sind ohnehin auf den Geraeten installiert.

Start:
  BYTEOS_OTA_TOKEN=meingeheimnis python3 server.py
  (Port ueber PORT, Standard 8080; bindet auf 0.0.0.0 = von aussen erreichbar)
"""
import hashlib
import html
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
MANIFEST = os.path.join(DATA, "manifest.json")

TOKEN = os.environ.get("BYTEOS_OTA_TOKEN", "").strip()
PORT = int(os.environ.get("PORT", "8080"))
MAX_APK = 200 * 1024 * 1024  # 200 MB Obergrenze pro Upload

os.makedirs(DATA, exist_ok=True)


# ----------------------------------------------------------------- Manifest

def load_manifest():
    try:
        with open(MANIFEST) as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"apps": {}}


def save_manifest(m):
    tmp = MANIFEST + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(m, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, MANIFEST)


def safe_component(value, fallback):
    """Nur harmlose Zeichen zulassen - schuetzt vor Pfad-Tricks."""
    value = (value or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", value or ""):
        return fallback
    return value


# --------------------------------------------------------------- Upload-Seite

PAGE = """<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ByteOS OTA</title>
<style>
 :root {{ color-scheme: dark; }}
 * {{ box-sizing: border-box; }}
 body {{ margin:0; background:#000; color:#fff;
        font-family:-apple-system,Segoe UI,Roboto,sans-serif;
        background:linear-gradient(#000,#0d0d0d 40%,#1f1f1f); min-height:100vh; }}
 .wrap {{ max-width:640px; margin:0 auto; padding:48px 24px 80px; }}
 h1 {{ font-weight:300; font-size:30px; letter-spacing:.5px; }}
 .smile {{ width:96px; height:47px; display:block; margin-bottom:28px; }}
 .sub {{ color:#9e9e9e; margin:-8px 0 32px; }}
 label {{ display:block; margin:18px 0 6px; font-size:13px; color:#9e9e9e;
          text-transform:uppercase; letter-spacing:.08em; }}
 input, textarea {{ width:100%; background:#0b0b0b; border:1px solid #1c1c1c;
   border-radius:12px; color:#fff; padding:14px 16px; font-size:16px; outline:none; }}
 input:focus, textarea:focus {{ border-color:#fff; }}
 textarea {{ min-height:90px; resize:vertical; }}
 .row {{ display:flex; gap:14px; }} .row > div {{ flex:1; }}
 button {{ margin-top:28px; width:100%; background:#fff; color:#000; border:0;
   border-radius:26px; padding:16px; font-size:16px; font-weight:600; cursor:pointer; }}
 button:disabled {{ opacity:.4; }}
 .msg {{ margin-top:20px; padding:14px 16px; border-radius:12px; display:none; }}
 .ok {{ background:#0d1f0d; border:1px solid #2e7d32; }}
 .err {{ background:#1f0d0d; border:1px solid #c62828; }}
 .list {{ margin-top:48px; }}
 .app {{ border:1px solid #1c1c1c; border-radius:14px; padding:16px; margin-bottom:12px;
   background:#0b0b0b; }}
 .app b {{ font-weight:600; }} .app .v {{ color:#9e9e9e; font-size:13px; }}
 .app .d {{ color:#9e9e9e; font-size:14px; margin-top:6px; }}
 code {{ color:#9e9e9e; font-size:12px; }}
</style></head><body><div class="wrap">
 <svg class="smile" viewBox="0 0 241 105"><g fill="#fff">
   <circle cx="64.5" cy="12.5" r="13"/><circle cx="165" cy="12" r="12.5"/>
   <path d="M12 44 Q120 150 229 44 L214 44 Q120 118 27 44 Z"/></g></svg>
 <h1>ByteOS OTA</h1>
 <p class="sub">App hochladen &mdash; die Geräte holen sie sich von selbst.</p>

 <label>APK-Datei</label>
 <input type="file" id="apk" accept=".apk">
 <div class="row">
  <div><label>Paketname</label><input id="pkg" placeholder="org.byteos.beispiel"></div>
  <div><label>App-Name</label><input id="label" placeholder="Beispiel"></div>
 </div>
 <div class="row">
  <div><label>Version (Name)</label><input id="vname" placeholder="1.2"></div>
  <div><label>Version (Code)</label><input id="vcode" type="number" placeholder="12"></div>
 </div>
 <label>Beschreibung</label>
 <textarea id="desc" placeholder="Was ist neu?"></textarea>
 <label>Upload-Token</label>
 <input id="token" type="password" placeholder="Geheim-Token">
 <button id="go">Hochladen</button>
 <div class="msg" id="msg"></div>

 <div class="list" id="list"></div>
</div>
<script>
const $ = id => document.getElementById(id);
function show(txt, ok) {{ const m=$('msg'); m.textContent=txt;
  m.className='msg '+(ok?'ok':'err'); m.style.display='block'; }}
async function refresh() {{
  const r = await fetch('/api/manifest'); const m = await r.json();
  const apps = Object.values(m.apps||{{}}).sort((a,b)=>b.uploaded-a.uploaded);
  $('list').innerHTML = apps.map(a =>
   `<div class="app"><b>${{a.label||a.pkg}}</b> <span class="v">v${{a.version}} (${{a.code}})</span>
    <div class="d">${{a.desc||''}}</div><code>${{a.pkg}} &middot; ${{(a.size/1048576).toFixed(1)}} MB</code></div>`
  ).join('') || '<p class="sub">Noch nichts hochgeladen.</p>';
}}
$('go').onclick = async () => {{
  const f = $('apk').files[0];
  if (!f) return show('Keine APK gewählt.', false);
  const q = new URLSearchParams({{
    pkg: $('pkg').value.trim(), label: $('label').value.trim(),
    version: $('vname').value.trim(), code: $('vcode').value.trim(),
    desc: $('desc').value.trim()
  }});
  $('go').disabled = true; show('Lädt hoch…', true);
  try {{
    const r = await fetch('/api/upload?'+q.toString(), {{
      method:'POST', headers:{{'X-Token':$('token').value, 'Content-Type':'application/octet-stream'}},
      body: await f.arrayBuffer()
    }});
    const t = await r.text();
    if (r.ok) {{ show('Hochgeladen ✓', true); refresh(); }} else show(t, false);
  }} catch(e) {{ show('Fehler: '+e, false); }}
  $('go').disabled = false;
}};
refresh();
</script></body></html>"""


# ------------------------------------------------------------------ Handler

class Handler(BaseHTTPRequestHandler):
    server_version = "ByteOS-OTA/1.0"

    def _send(self, code, body, ctype="text/plain; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if path == "/api/manifest":
            return self._send(200, json.dumps(load_manifest(), ensure_ascii=False),
                              "application/json; charset=utf-8")
        if path.startswith("/api/download/"):
            name = safe_component(path[len("/api/download/"):], None)
            fpath = os.path.join(DATA, name) if name else None
            if not fpath or not os.path.isfile(fpath):
                return self._send(404, "Nicht gefunden")
            with open(fpath, "rb") as fh:
                data = fh.read()
            return self._send(200, data, "application/vnd.android.package-archive",
                              {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/health":
            return self._send(200, "ok")
        return self._send(404, "Nicht gefunden")

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/upload":
            return self._send(404, "Nicht gefunden")

        # --- Token pruefen ---
        if not TOKEN:
            return self._send(503, "Server ohne Token gestartet - Upload gesperrt. "
                                   "BYTEOS_OTA_TOKEN setzen.")
        if self.headers.get("X-Token", "") != TOKEN:
            return self._send(401, "Falsches oder fehlendes Token.")

        q = parse_qs(parsed.query)
        pkg = safe_component((q.get("pkg") or [""])[0], None)
        if not pkg or "." not in pkg:
            return self._send(400, "Gueltigen Paketnamen angeben (pkg=...).")
        try:
            code = int((q.get("code") or ["0"])[0])
        except ValueError:
            return self._send(400, "Version-Code muss eine Zahl sein.")
        version = ((q.get("version") or [""])[0]).strip() or "1.0"
        label = ((q.get("label") or [""])[0]).strip() or pkg
        desc = ((q.get("desc") or [""])[0]).strip()

        # --- APK-Rumpf lesen ---
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return self._send(400, "Leerer Upload.")
        if length > MAX_APK:
            return self._send(413, "APK zu gross (max 200 MB).")
        blob = self.rfile.read(length)
        if blob[:2] != b"PK":
            return self._send(400, "Das ist keine gueltige APK/ZIP-Datei.")

        # --- Speichern ---
        fname = f"{pkg}-{code}.apk"
        with open(os.path.join(DATA, fname), "wb") as fh:
            fh.write(blob)
        digest = hashlib.sha256(blob).hexdigest()

        m = load_manifest()
        m["apps"][pkg] = {
            "pkg": pkg, "label": label, "version": version, "code": code,
            "desc": desc, "file": fname, "sha256": digest,
            "size": len(blob), "uploaded": int(time.time()),
        }
        save_manifest(m)
        self.log_message("Upload: %s v%s (%d) %.1f MB", pkg, version, code,
                         len(blob) / 1048576)
        return self._send(200, json.dumps({"ok": True, "pkg": pkg, "sha256": digest}),
                          "application/json")

    def log_message(self, fmt, *args):
        print(f"[{time.strftime('%H:%M:%S')}] {fmt % args}")


def main():
    if not TOKEN:
        print("!! WARNUNG: BYTEOS_OTA_TOKEN nicht gesetzt - Uploads sind gesperrt.")
        print("   Start z.B.:  BYTEOS_OTA_TOKEN=meingeheimnis python3 server.py")
    else:
        print(f"Upload-Token aktiv ({len(TOKEN)} Zeichen).")
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"ByteOS OTA laeuft auf http://0.0.0.0:{PORT}  (Daten in {DATA})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nGestoppt.")


if __name__ == "__main__":
    main()
