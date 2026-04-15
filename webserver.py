"""
localbin.py — A local network pastebin server.
Run with: python localbin.py
Then open http://<your-ip>:5050 on any device on the same network.
"""

import http.server
import socketserver
import json
import uuid
import html
import socket
from urllib.parse import urlparse, parse_qs
from datetime import datetime

# ── Config ────────────────────────────────────────────────────────────────────
PORT = 5050
MAX_LINES = 500
# In-memory store: { paste_id: { "text": str, "created": str, "title": str } }
PASTES = {}

# ── Helper: get local IP ───────────────────────────────────────────────────────
def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "localhost"

# ── HTML pages ────────────────────────────────────────────────────────────────

HOME_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>LocalBin — Share text on your network</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  :root {
    --bg: #0d0d10;
    --surface: #16161c;
    --border: #2a2a35;
    --accent: #e8ff47;
    --accent2: #ff6b6b;
    --text: #e8e8f0;
    --muted: #6b6b80;
    --radius: 12px;
  }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'Syne', sans-serif;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 40px 20px 80px;
  }

  /* noise overlay */
  body::before {
    content: '';
    position: fixed; inset: 0;
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.035'/%3E%3C/svg%3E");
    pointer-events: none; z-index: 0;
  }

  .wrap { position: relative; z-index: 1; width: 100%; max-width: 760px; }

  header { margin-bottom: 48px; }
  .logo {
    display: flex; align-items: baseline; gap: 10px;
    margin-bottom: 6px;
  }
  .logo h1 {
    font-size: clamp(2rem, 5vw, 3.2rem);
    font-weight: 800;
    letter-spacing: -2px;
    color: var(--accent);
    line-height: 1;
  }
  .logo .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--accent2); margin-bottom: 4px; }
  header p { color: var(--muted); font-size: 0.95rem; letter-spacing: 0.02em; }

  /* card */
  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 28px;
    margin-bottom: 28px;
  }

  label {
    display: block;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 8px;
  }

  input[type="text"] {
    width: 100%;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text);
    font-family: 'Syne', sans-serif;
    font-size: 1rem;
    padding: 12px 14px;
    outline: none;
    transition: border-color 0.2s;
    margin-bottom: 20px;
  }
  input[type="text"]:focus { border-color: var(--accent); }

  .textarea-wrap { position: relative; }
  textarea {
    width: 100%;
    height: 340px;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.88rem;
    line-height: 1.65;
    padding: 14px;
    resize: vertical;
    outline: none;
    transition: border-color 0.2s;
  }
  textarea:focus { border-color: var(--accent); }

  .counter {
    position: absolute; bottom: 10px; right: 12px;
    font-size: 0.75rem; color: var(--muted);
    font-family: 'JetBrains Mono', monospace;
    pointer-events: none;
  }
  .counter.warn { color: var(--accent2); }

  .actions { display: flex; gap: 12px; margin-top: 20px; align-items: center; }

  button {
    background: var(--accent);
    color: #0d0d10;
    border: none;
    border-radius: 8px;
    font-family: 'Syne', sans-serif;
    font-size: 0.95rem;
    font-weight: 700;
    padding: 12px 28px;
    cursor: pointer;
    transition: transform 0.12s, opacity 0.12s;
    letter-spacing: 0.02em;
  }
  button:hover { opacity: 0.88; transform: translateY(-1px); }
  button:active { transform: translateY(0); }

  .clear-btn {
    background: transparent;
    color: var(--muted);
    border: 1px solid var(--border);
    font-weight: 600;
  }
  .clear-btn:hover { color: var(--text); opacity: 1; }

  /* result banner */
  #result {
    display: none;
    background: #1a1f0d;
    border: 1px solid var(--accent);
    border-radius: var(--radius);
    padding: 20px 24px;
    margin-bottom: 28px;
    animation: slideIn 0.3s ease;
  }
  @keyframes slideIn { from { opacity:0; transform: translateY(-8px); } to { opacity:1; transform:none; } }
  #result p { font-size: 0.78rem; font-weight: 600; letter-spacing: 0.1em; text-transform: uppercase; color: var(--accent); margin-bottom: 10px; }
  .link-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  #paste-link {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.88rem;
    color: var(--text);
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 9px 12px;
    flex: 1; min-width: 0;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .copy-btn {
    background: transparent; border: 1px solid var(--accent);
    color: var(--accent); padding: 8px 16px; font-size: 0.82rem;
    border-radius: 6px; white-space: nowrap;
  }
  .copy-btn.copied { background: var(--accent); color: #0d0d10; }

  /* recent pastes */
  .section-title {
    font-size: 0.78rem; font-weight: 600; letter-spacing: 0.1em;
    text-transform: uppercase; color: var(--muted); margin-bottom: 14px;
  }
  #paste-list { list-style: none; display: flex; flex-direction: column; gap: 8px; }
  #paste-list li {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 8px; padding: 12px 16px;
    display: flex; align-items: center; justify-content: space-between;
    gap: 12px; transition: border-color 0.2s;
  }
  #paste-list li:hover { border-color: var(--accent); }
  #paste-list a { color: var(--text); text-decoration: none; font-size: 0.92rem; font-weight: 600; flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  #paste-list .meta { font-family: 'JetBrains Mono', monospace; font-size: 0.72rem; color: var(--muted); white-space: nowrap; }
  .empty-state { color: var(--muted); font-size: 0.9rem; text-align: center; padding: 24px 0; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="logo"><h1>LocalBin</h1><div class="dot"></div></div>
    <p>Paste text &amp; share it instantly across your local network.</p>
  </header>

  <div id="result">
    <p>✦ Your paste is ready</p>
    <div class="link-row">
      <span id="paste-link"></span>
      <button class="copy-btn" id="copy-btn" onclick="copyLink()">Copy</button>
    </div>
  </div>

  <div class="card">
    <label for="title">Title (optional)</label>
    <input type="text" id="title" placeholder="Untitled paste" maxlength="80">

    <label for="content">Content <span style="color:var(--accent2)">— max 500 lines</span></label>
    <div class="textarea-wrap">
      <textarea id="content" placeholder="Paste your text here…" spellcheck="false" oninput="updateCounter()"></textarea>
      <span class="counter" id="counter">0 / 500 lines</span>
    </div>

    <div class="actions">
      <button onclick="submitPaste()">Create Paste →</button>
      <button class="clear-btn" onclick="clearForm()">Clear</button>
    </div>
  </div>

  <p class="section-title">Recent pastes (this session)</p>
  <ul id="paste-list"><li><p class="empty-state">No pastes yet.</p></li></ul>
</div>

<script>
  let recentPastes = [];

  function updateCounter() {
    const ta = document.getElementById('content');
    const lines = ta.value === '' ? 0 : ta.value.split('\\n').length;
    const c = document.getElementById('counter');
    c.textContent = lines + ' / 500 lines';
    c.className = 'counter' + (lines >= 450 ? ' warn' : '');
    // hard cap
    if (lines > 500) {
      const trimmed = ta.value.split('\\n').slice(0, 500).join('\\n');
      ta.value = trimmed;
      c.textContent = '500 / 500 lines';
    }
  }

  async function submitPaste() {
    const text = document.getElementById('content').value.trim();
    if (!text) { alert('Please enter some content.'); return; }
    const title = document.getElementById('title').value.trim() || 'Untitled paste';

    const res = await fetch('/api/paste', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, title })
    });
    const data = await res.json();
    if (!data.id) { alert('Something went wrong.'); return; }

    const url = window.location.origin + '/p/' + data.id;
    document.getElementById('paste-link').textContent = url;
    const resultEl = document.getElementById('result');
    resultEl.style.display = 'block';
    resultEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' });

    // update recent list
    recentPastes.unshift({ id: data.id, title, url, created: data.created });
    if (recentPastes.length > 8) recentPastes.pop();
    renderList();
  }

  function renderList() {
    const ul = document.getElementById('paste-list');
    if (!recentPastes.length) {
      ul.innerHTML = '<li><p class="empty-state">No pastes yet.</p></li>';
      return;
    }
    ul.innerHTML = recentPastes.map(p => `
      <li>
        <a href="${p.url}" target="_blank">${escHtml(p.title)}</a>
        <span class="meta">${p.created}</span>
      </li>`).join('');
  }

  function copyLink() {
    const link = document.getElementById('paste-link').textContent;
    navigator.clipboard.writeText(link).then(() => {
      const btn = document.getElementById('copy-btn');
      btn.textContent = 'Copied!';
      btn.classList.add('copied');
      setTimeout(() => { btn.textContent = 'Copy'; btn.classList.remove('copied'); }, 1800);
    });
  }

  function clearForm() {
    document.getElementById('content').value = '';
    document.getElementById('title').value = '';
    document.getElementById('result').style.display = 'none';
    updateCounter();
  }

  function escHtml(s) {
    return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }
</script>
</body>
</html>
"""

def paste_page(paste_id, paste):
    safe_text = html.escape(paste["text"])
    safe_title = html.escape(paste["title"])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{safe_title} — LocalBin</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
  :root {{
    --bg: #0d0d10; --surface: #16161c; --border: #2a2a35;
    --accent: #e8ff47; --accent2: #ff6b6b;
    --text: #e8e8f0; --muted: #6b6b80; --radius: 12px;
  }}
  body {{
    background: var(--bg); color: var(--text);
    font-family: 'Syne', sans-serif;
    min-height: 100vh; display: flex; flex-direction: column;
    align-items: center; padding: 40px 20px 80px;
  }}
  body::before {{
    content: ''; position: fixed; inset: 0;
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.035'/%3E%3C/svg%3E");
    pointer-events: none; z-index: 0;
  }}
  .wrap {{ position: relative; z-index: 1; width: 100%; max-width: 760px; }}
  .topbar {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 32px; flex-wrap: wrap; gap: 12px; }}
  .logo {{ font-size: 1.5rem; font-weight: 800; letter-spacing: -1px; color: var(--accent); text-decoration: none; }}
  .back-btn {{
    background: transparent; border: 1px solid var(--border);
    color: var(--muted); font-family: 'Syne', sans-serif;
    font-size: 0.85rem; font-weight: 600; padding: 8px 16px;
    border-radius: 8px; cursor: pointer; text-decoration: none;
    transition: color 0.2s, border-color 0.2s;
  }}
  .back-btn:hover {{ color: var(--text); border-color: var(--text); }}
  .meta-bar {{
    display: flex; align-items: baseline; gap: 14px;
    margin-bottom: 20px; flex-wrap: wrap;
  }}
  h1 {{ font-size: clamp(1.4rem, 4vw, 2rem); font-weight: 800; letter-spacing: -1px; }}
  .meta {{ font-family: 'JetBrains Mono', monospace; font-size: 0.75rem; color: var(--muted); }}
  .card {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: var(--radius); overflow: hidden;
  }}
  .card-header {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 12px 16px; border-bottom: 1px solid var(--border);
  }}
  .card-header span {{ font-size: 0.75rem; color: var(--muted); font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; }}
  .copy-all {{
    background: transparent; border: 1px solid var(--border);
    color: var(--muted); font-family: 'Syne', sans-serif;
    font-size: 0.78rem; font-weight: 600; padding: 6px 12px;
    border-radius: 6px; cursor: pointer;
    transition: color 0.15s, border-color 0.15s;
  }}
  .copy-all:hover {{ color: var(--accent); border-color: var(--accent); }}
  .copy-all.copied {{ color: var(--accent); border-color: var(--accent); }}
  pre {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.875rem; line-height: 1.7;
    padding: 20px; white-space: pre-wrap; word-break: break-word;
    color: var(--text); overflow-x: auto;
    counter-reset: line;
  }}
  .line-count {{ margin-top: 16px; font-size: 0.78rem; color: var(--muted); font-family: 'JetBrains Mono', monospace; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <a class="logo" href="/">LocalBin</a>
    <a class="back-btn" href="/">← New paste</a>
  </div>

  <div class="meta-bar">
    <h1>{safe_title}</h1>
    <span class="meta">Created {paste["created"]}</span>
  </div>

  <div class="card">
    <div class="card-header">
      <span>Plain text</span>
      <button class="copy-all" id="copy-all-btn" onclick="copyAll()">Copy all</button>
    </div>
    <pre id="paste-content">{safe_text}</pre>
  </div>

  <p class="line-count">{len(paste["text"].splitlines())} lines</p>
</div>
<script>
  function copyAll() {{
    const text = document.getElementById('paste-content').innerText;
    navigator.clipboard.writeText(text).then(() => {{
      const btn = document.getElementById('copy-all-btn');
      btn.textContent = 'Copied!'; btn.classList.add('copied');
      setTimeout(() => {{ btn.textContent = 'Copy all'; btn.classList.remove('copied'); }}, 1800);
    }});
  }}
</script>
</body>
</html>"""

NOT_FOUND_PAGE = """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Not Found — LocalBin</title>
<link href="https://fonts.googleapis.com/css2?family=Syne:wght@800&display=swap" rel="stylesheet">
<style>
  body { background:#0d0d10; color:#e8e8f0; font-family:'Syne',sans-serif;
    display:flex; flex-direction:column; align-items:center; justify-content:center; min-height:100vh; }
  h1 { font-size:5rem; color:#e8ff47; margin-bottom:12px; }
  p { color:#6b6b80; margin-bottom:24px; }
  a { color:#e8ff47; font-weight:700; }
</style></head>
<body><h1>404</h1><p>Paste not found or expired.</p><a href="/">← Back to LocalBin</a></body></html>"""

# ── Request handler ────────────────────────────────────────────────────────────

class Handler(http.server.BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        # Clean log output
        print(f"  {self.address_string()}  {fmt % args}")

    def send_html(self, code, body):
        encoded = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", len(encoded))
        self.end_headers()
        self.wfile.write(encoded)

    def send_json(self, code, obj):
        encoded = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(encoded))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/":
            self.send_html(200, HOME_PAGE)

        elif path.startswith("/p/"):
            paste_id = path[3:]
            paste = PASTES.get(paste_id)
            if paste:
                self.send_html(200, paste_page(paste_id, paste))
            else:
                self.send_html(404, NOT_FOUND_PAGE)

        else:
            self.send_html(404, NOT_FOUND_PAGE)

    def do_POST(self):
        if self.path == "/api/paste":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                data = json.loads(body)
            except Exception:
                self.send_json(400, {"error": "Invalid JSON"})
                return

            text = data.get("text", "").strip()
            title = data.get("title", "Untitled paste").strip() or "Untitled paste"

            if not text:
                self.send_json(400, {"error": "Empty content"})
                return

            # Enforce 500-line limit
            lines = text.splitlines()
            if len(lines) > MAX_LINES:
                lines = lines[:MAX_LINES]
                text = "\n".join(lines)

            paste_id = uuid.uuid4().hex[:10]
            created = datetime.now().strftime("%d %b %Y, %H:%M")
            PASTES[paste_id] = {"text": text, "title": title, "created": created}

            self.send_json(200, {"id": paste_id, "created": created})
        else:
            self.send_json(404, {"error": "Not found"})


# ── Main ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    local_ip = get_local_ip()

    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        httpd.allow_reuse_address = True
        print()
        print("  ██╗      ██████╗  ██████╗ █████╗ ██╗     ██████╗ ██╗███╗  ██╗")
        print("  ██║     ██╔═══██╗██╔════╝██╔══██╗██║     ██╔══██╗██║████╗ ██║")
        print("  ██║     ██║   ██║██║     ███████║██║     ██████╔╝██║██╔██╗██║")
        print("  ██║     ██║   ██║██║     ██╔══██║██║     ██╔══██╗██║██║╚████║")
        print("  ███████╗╚██████╔╝╚██████╗██║  ██║███████╗██████╔╝██║██║ ╚███║")
        print("  ╚══════╝ ╚═════╝  ╚═════╝╚═╝  ╚═╝╚══════╝╚═════╝ ╚═╝╚═╝  ╚══╝")
        print()
        print(f"  🟢  Server running!")
        print(f"  🌐  Network:  http://{local_ip}:{PORT}   ← share this with devices on your WiFi")
        print()
        print("  Pastes are stored in memory — they will clear when you stop the server.")
        print("  Press Ctrl+C to stop.")
        print()
        httpd.serve_forever()