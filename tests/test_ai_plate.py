import io
import json
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from PIL import Image
from sqlalchemy import create_engine, inspect

from backend import ai_service, models
import backend.database as db_mod


ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"


def _make_png_bytes(width: int = 120, height: int = 80, color=(40, 40, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _make_bmp_bytes(width: int = 64, height: int = 64) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(10, 80, 120)).save(buf, format="BMP")
    return buf.getvalue()


def test_parse_plate_image_requires_auth(client):
    png = _make_png_bytes()
    resp = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("slicer.png", png, "image/png")},
    )
    assert resp.status_code == 401


def test_parse_plate_image_rejects_non_image_and_corrupt_files(client, make_user):
    user = make_user("ai_bad_file@example.com")
    headers = user["headers"]

    # 1. Plain text disguised as text/plain
    r_txt = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("notes.txt", b"Total Filament: 225.90g", "text/plain")},
        headers=headers,
    )
    assert r_txt.status_code == 400
    assert "imagem" in r_txt.json()["detail"].lower()

    # 2. Text disguised with image/png mime & .png filename
    r_fake_png = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("fake.png", b"not actually a png", "image/png")},
        headers=headers,
    )
    assert r_fake_png.status_code == 400
    assert "imagem" in r_fake_png.json()["detail"].lower()

    # 3. Empty file
    r_empty = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("empty.png", b"", "image/png")},
        headers=headers,
    )
    assert r_empty.status_code == 400

    # 4. Tiny unreadable image (< 16px)
    r_tiny = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("tiny.png", _make_png_bytes(8, 8), "image/png")},
        headers=headers,
    )
    assert r_tiny.status_code == 400


def test_parse_plate_image_requires_configured_key(client, make_user, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    user = make_user("ai_nokey@example.com")
    headers = user["headers"]

    r = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("slicer.png", _make_png_bytes(), "image/png")},
        headers=headers,
    )
    assert r.status_code == 400
    assert "gemini" in r.json()["detail"].lower()


def test_parse_plate_image_rejects_unrelated_image(client, make_user, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-server-key-12345")
    user = make_user("ai_unrelated@example.com")

    def fake_gemini(api_key, model_name, image_bytes, mime_type):
        assert api_key == "test-server-key-12345"
        assert mime_type == "image/png"
        return ai_service._GeminiSlicerExtraction(
            is_valid_slicer_image=False,
            rejection_reason="A imagem parece ser uma foto comum e não mostra estimativas de impressão 3D.",
            detected_slicer=None,
            plates=[],
        )

    monkeypatch.setattr(ai_service, "_call_gemini_vision", fake_gemini)

    resp = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("cat.png", _make_png_bytes(), "image/png")},
        headers=user["headers"],
    )
    assert resp.status_code == 422
    assert "foto comum" in resp.json()["detail"].lower()


def test_parse_plate_image_rejects_empty_extraction(client, make_user, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-server-key-12345")
    user = make_user("ai_empty_extract@example.com")

    def fake_gemini(api_key, model_name, image_bytes, mime_type):
        return ai_service._GeminiSlicerExtraction(
            is_valid_slicer_image=True,
            detected_slicer="Bambu Studio",
            plates=[
                ai_service._GeminiSlicerPlate(
                    total_filament_g=0.0,
                    total_time_hours=0,
                    total_time_minutes=0,
                    total_time_seconds=0,
                )
            ],
        )

    monkeypatch.setattr(ai_service, "_call_gemini_vision", fake_gemini)

    resp = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("blank_slicer.png", _make_png_bytes(), "image/png")},
        headers=user["headers"],
    )
    assert resp.status_code == 422


def test_parse_plate_image_extracts_bambu_total_estimation(client, make_user, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyServerKey9999")
    user = make_user("ai_bambu@example.com")

    def fake_gemini(api_key, model_name, image_bytes, mime_type):
        assert mime_type == "image/png"
        return ai_service._GeminiSlicerExtraction(
            is_valid_slicer_image=True,
            detected_slicer="Bambu Studio",
            plates=[
                ai_service._GeminiSlicerPlate(
                    plate_name=None,
                    total_filament_g=225.90,
                    model_filament_g=196.22,
                    total_time_hours=12,
                    total_time_minutes=20,
                    total_time_seconds=0,
                    filament_material=None,
                    filament_name_or_profile=None,
                    printer_name=None,
                    plate_quantity=None,
                )
            ],
        )

    monkeypatch.setattr(ai_service, "_call_gemini_vision", fake_gemini)

    # Send BMP to also verify Pillow normalizes non-PNG raster formats to PNG
    resp = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("estimate.bmp", _make_bmp_bytes(), "image/bmp")},
        headers=user["headers"],
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["detected_slicer"] == "Bambu Studio"
    assert len(data["plates"]) == 1
    p = data["plates"][0]
    assert p["part_weight_g"] == 225.9
    assert p["purge_weight_g"] == 0.0
    assert p["model_filament_g"] == 196.22
    assert p["hours"] == 12
    assert p["minutes"] == 20
    assert p["print_time_hours"] == 12.3333
    assert round(p["print_time_hours"] * 60) == 740


def test_user_gemini_api_key_preferences_masking_and_override(client, make_user, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    user = make_user("ai_prefs@example.com")
    headers = user["headers"]

    # Initially unavailable
    st0 = client.get("/api/ai/status", headers=headers).json()
    assert st0["ai_available"] is False
    assert st0["has_user_key"] is False
    assert st0["server_gemini_configured"] is False

    # Save user key
    secret_key = "AIzaSyUserTestKey123456789"
    put_res = client.put(
        "/api/auth/preferences",
        json={"gemini_api_key": secret_key},
        headers=headers,
    )
    assert put_res.status_code == 200
    u_data = put_res.json()
    assert "gemini_api_key" not in u_data
    assert u_data["has_gemini_api_key"] is True
    assert u_data["ai_available"] is True
    assert u_data["gemini_api_key_masked"] == "AIza••••6789"

    # Updating unrelated field without gemini_api_key preserves existing key
    put_other = client.put(
        "/api/auth/preferences",
        json={"company_name": "Oficina Nova"},
        headers=headers,
    )
    assert put_other.status_code == 200
    assert put_other.json()["has_gemini_api_key"] is True
    assert put_other.json()["company_name"] == "Oficina Nova"

    # User key overrides server key
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyServerKeyFallback")
    used_keys = []

    def fake_gemini(api_key, model_name, image_bytes, mime_type):
        used_keys.append(api_key)
        return ai_service._GeminiSlicerExtraction(
            is_valid_slicer_image=True,
            plates=[
                ai_service._GeminiSlicerPlate(
                    total_filament_g=50.0,
                    total_time_hours=1,
                    total_time_minutes=30,
                )
            ],
        )

    monkeypatch.setattr(ai_service, "_call_gemini_vision", fake_gemini)
    r_user = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("ok.png", _make_png_bytes(), "image/png")},
        headers=headers,
    )
    assert r_user.status_code == 200
    assert used_keys[-1] == secret_key

    # Clearing user key falls back to server key
    clear_res = client.put(
        "/api/auth/preferences",
        json={"gemini_api_key": ""},
        headers=headers,
    )
    assert clear_res.status_code == 200
    assert clear_res.json()["has_gemini_api_key"] is False
    assert clear_res.json()["gemini_api_key_masked"] is None
    assert clear_res.json()["ai_available"] is True  # server key still active

    r_server = client.post(
        "/api/ai/parse-plate-image",
        files={"image": ("ok.png", _make_png_bytes(), "image/png")},
        headers=headers,
    )
    assert r_server.status_code == 200
    assert used_keys[-1] == "AIzaSyServerKeyFallback"


def test_sqlite_migration_adds_gemini_api_key_column(tmp_path, monkeypatch):
    legacy_db_path = tmp_path / "legacy_ai.db"
    conn = sqlite3.connect(legacy_db_path)
    conn.execute(
        "CREATE TABLE users ("
        "id INTEGER PRIMARY KEY, email VARCHAR(255) NOT NULL UNIQUE, "
        "password_hash VARCHAR(255) NOT NULL)"
    )
    conn.commit()
    conn.close()

    tmp_engine = create_engine(f"sqlite:///{legacy_db_path}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(db_mod, "engine", tmp_engine)
    monkeypatch.setattr(db_mod, "DB_SCHEMA", "")
    db_mod.init_db()

    cols = {c["name"] for c in inspect(tmp_engine).get_columns("users")}
    tmp_engine.dispose()
    assert "gemini_api_key" in cols


def test_frontend_ai_plate_dom_contracts():
    calc_html = (FRONTEND_DIR / "calculator-m3.html").read_text(encoding="utf-8")
    calc_soup = BeautifulSoup(calc_html, "html.parser")

    ids = [el["id"] for el in calc_soup.find_all(id=True)]
    assert len(ids) == len(set(ids)), f"Duplicate IDs in calculator-m3.html: {[i for i in ids if ids.count(i) > 1]}"

    for expected_id in (
        "btn-create-plate-ai",
        "btn-import-ai-image",
        "dialog-ai-plate",
        "ai-paste-clipboard-btn",
        "ai-paste-dropzone",
        "ai-pick-image-btn",
        "ai-image-file-input",
        "ai-plate-error-box",
        "ai-plate-error-text",
        "ai-preview-card",
        "ai-image-preview",
        "ai-analysis-progress",
        "ai-key-setup-banner",
        "ai-inline-gemini-key",
        "ai-inline-save-key-btn",
    ):
        assert calc_soup.find(id=expected_id) is not None, f"calculator-m3.html missing #{expected_id}"

    settings_html = (FRONTEND_DIR / "settings-m3.html").read_text(encoding="utf-8")
    settings_soup = BeautifulSoup(settings_html, "html.parser")
    s_ids = [el["id"] for el in settings_soup.find_all(id=True)]
    assert len(s_ids) == len(set(s_ids)), "Duplicate IDs in settings-m3.html"

    for expected_id in (
        "pref-gemini-key",
        "btn-toggle-gemini-key",
        "btn-clear-gemini-key",
        "pref-ai-status-pill",
    ):
        assert settings_soup.find(id=expected_id) is not None, f"settings-m3.html missing #{expected_id}"

    api_js = (FRONTEND_DIR / "js" / "api.js").read_text(encoding="utf-8")
    assert "parsePlateImage" in api_js
    assert "instanceof FormData" in api_js


def test_browser_headless_ai_plate_clipboard_flow(tmp_path):
    """
    Loads the real calculator-m3.html in headless Chrome/Edge with mocked API & clipboard
    to verify:
    1. Clicking 'Criar Placa com IA' opens #dialog-ai-plate.
    2. Clicking 'Colar da Área de Transferência' when clipboard only has text shows error and does NOT call AI endpoint.
    3. Ctrl+V paste with non-image text shows error and does NOT call AI endpoint.
    4. Clicking 'Colar da Área de Transferência' with an image that returns 422 displays error and keeps dialog open.
    5. Clicking 'Colar da Área de Transferência' with a valid Bambu Studio image fills plate with 12h 20m and 225.90g (purge 0g).
    """
    chrome_candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chrome"),
    ]
    browser = next((c for c in chrome_candidates if c and Path(c).exists()), None)
    if not browser:
        pytest.skip("No Chrome or Edge executable available for headless browser verification")

    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    api_calls = {"count": 0, "mode": "unrelated"}
    png_bytes = _make_png_bytes(100, 60)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/calculator":
                content = (FRONTEND_DIR / "calculator-m3.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(content)
                return
            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                fpath = (FRONTEND_DIR / rel).resolve()
                if fpath.is_file() and fpath.is_relative_to(FRONTEND_DIR.resolve()):
                    ctype = "application/javascript" if fpath.suffix == ".js" else "text/css" if fpath.suffix == ".css" else "application/octet-stream"
                    self.send_response(200)
                    self.send_header("Content-Type", f"{ctype}; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(fpath.read_bytes())
                    return
            if path == "/api/auth/me":
                self._json(200, {
                    "id": 1,
                    "email": "tester@example.com",
                    "full_name": "Tester",
                    "company_name": "Lab 3D",
                    "default_energy_rate": 0.85,
                    "default_failure_rate": 10.0,
                    "default_profit_margin": 30.0,
                    "default_tax_rate": 6.0,
                    "default_cad_rate": 50.0,
                    "default_post_rate": 30.0,
                    "ai_available": True,
                    "has_gemini_api_key": False,
                    "server_gemini_configured": True,
                })
                return
            if path == "/api/printers":
                self._json(200, [{"id": 1, "name": "Bambu Lab P1S", "machine_hourly_rate": 4.0}])
                return
            if path == "/api/filaments":
                self._json(200, [{"id": 1, "name": "PLA Preto - 3D Prime", "material": "PLA", "color_hex": "#111111", "spool_weight_g": 1000.0, "spool_price": 100.0}])
                return
            if path == "/api/projects":
                self._json(200, [])
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            path = self.path.split("?")[0]
            if path == "/api/ai/parse-plate-image":
                length = int(self.headers.get("Content-Length", "0") or 0)
                _ = self.rfile.read(length)
                api_calls["count"] += 1
                if api_calls["mode"] == "unrelated":
                    self._json(422, {"detail": "A imagem não parece ser uma captura de fatiador 3D."})
                else:
                    self._json(200, {
                        "detected_slicer": "Bambu Studio",
                        "plates": [{
                            "name": None,
                            "print_time_hours": 12.3333,
                            "hours": 12,
                            "minutes": 20,
                            "part_weight_g": 225.9,
                            "purge_weight_g": 0.0,
                            "model_filament_g": 196.22,
                            "quantity": 1,
                        }],
                    })
                return
            self.send_response(404)
            self.end_headers()

        def _json(self, code, payload):
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        # Serve a tiny runner page on /test-runner or test directly? Better: inject via URL or wrap?
        # Wait: let's add a tiny static test harness HTML served by Handler on /runner
        runner_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"></head><body>
<iframe id="calc-frame" src="http://127.0.0.1:{port}/calculator" style="width:1280px;height:900px;"></iframe>
<pre id="test-output">PENDING</pre>
<script>
const frame = document.getElementById('calc-frame');
frame.contentWindow?.localStorage?.setItem('auth_token', 'fake-jwt-token');
window.addEventListener('load', async () => {{
    const win = frame.contentWindow;
    win.localStorage.setItem('auth_token', 'fake-jwt-token');
    win.location.reload();
    await new Promise(r => frame.addEventListener('load', r, {{ once: true }}));
    const doc = frame.contentDocument;

    // Wait for initial plate render
    for (let i = 0; i < 60; i++) {{
        if (doc.querySelector('[data-plate-card="0"]')) break;
        await new Promise(r => setTimeout(r, 100));
    }}

    const out = {{}};
    // 1. Open AI dialog
    const aiDlg = doc.getElementById('dialog-ai-plate');
    aiDlg.quick = true;
    doc.getElementById('btn-create-plate-ai').click();
    await new Promise(r => setTimeout(r, 100));
    out.dialogOpened = Boolean(aiDlg.open);

    // 2. Mock clipboard with text/plain only -> must reject locally with 0 API calls
    Object.defineProperty(win.navigator, 'clipboard', {{
        configurable: true,
        value: {{
            read: async () => [{{
                types: ['text/plain'],
                getType: async () => new Blob(['apenas texto'], {{ type: 'text/plain' }})
            }}]
        }}
    }});
    doc.getElementById('ai-paste-clipboard-btn').click();
    await new Promise(r => setTimeout(r, 150));
    out.textClipboardErrorHidden = doc.getElementById('ai-plate-error-box').hidden;
    out.textClipboardErrorMsg = doc.getElementById('ai-plate-error-text').textContent;

    // 3. Simulate Ctrl+V paste event with text/plain only
    const dtText = new DataTransfer();
    dtText.setData('text/plain', 'https://example.com');
    const pasteEvt = new ClipboardEvent('paste', {{ clipboardData: dtText, bubbles: true, cancelable: true }});
    doc.dispatchEvent(pasteEvt);
    await new Promise(r => setTimeout(r, 100));
    out.ctrlVTextErrorHidden = doc.getElementById('ai-plate-error-box').hidden;

    // 4. Mock clipboard with PNG image -> backend returns 422 unrelated image
    const pngArray = new Uint8Array({list(png_bytes)});
    Object.defineProperty(win.navigator, 'clipboard', {{
        configurable: true,
        value: {{
            read: async () => [{{
                types: ['text/html', 'image/png'],
                getType: async (t) => new Blob([pngArray], {{ type: t }})
            }}]
        }}
    }});
    doc.getElementById('ai-paste-clipboard-btn').click();
    await new Promise(r => setTimeout(r, 300));
    out.unrelatedDialogStillOpen = Boolean(doc.getElementById('dialog-ai-plate').open);
    out.unrelatedErrorMsg = doc.getElementById('ai-plate-error-text').textContent;

    // 5. Switch backend mock to valid Bambu Studio response & click paste again
    await fetch('http://127.0.0.1:{port}/_set_mode_valid');
    doc.getElementById('ai-paste-clipboard-btn').click();
    for (let i = 0; i < 40; i++) {{
        if (!doc.getElementById('dialog-ai-plate').open) break;
        await new Promise(r => setTimeout(r, 100));
    }}

    out.validDialogClosed = !doc.getElementById('dialog-ai-plate').open;
    out.step5ErrorMsg = doc.getElementById('ai-plate-error-box').hidden ? null : doc.getElementById('ai-plate-error-text').textContent;
    out.plateHours = doc.getElementById('plate-time-h-0')?.value;
    out.plateMinutes = doc.getElementById('plate-time-m-0')?.value;
    out.plateWeight = doc.querySelector('[data-plate-role="part-weight"]')?.value;
    out.platePurge = doc.querySelector('[data-plate-role="purge-weight"]')?.value;
    out.liveWeight = doc.getElementById('live-weight')?.textContent;
    out.liveTime = doc.getElementById('live-time')?.textContent;

    document.getElementById('test-output').textContent = JSON.stringify(out);
}});
</script></body></html>"""

        orig_do_get = Handler.do_GET

        def patched_do_get(self):
            path = self.path.split("?")[0]
            if path == "/runner":
                raw = runner_html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/_set_mode_valid":
                api_calls["mode"] = "valid"
                self._json(200, {"ok": True})
                return
            return orig_do_get(self)

        Handler.do_GET = patched_do_get

        proc = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--virtual-time-budget=6000",
                "--dump-dom",
                f"http://127.0.0.1:{port}/runner",
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        assert proc.returncode == 0, proc.stderr
        soup = BeautifulSoup(proc.stdout, "html.parser")
        raw_out = soup.find(id="test-output").text.strip()
        assert raw_out != "PENDING", f"Runner script did not finish. Output: {proc.stdout[:500]}"
        res = json.loads(raw_out)

        assert res["dialogOpened"] is True
        assert res["textClipboardErrorHidden"] is False
        assert "imagem" in res["textClipboardErrorMsg"].lower()
        assert res["ctrlVTextErrorHidden"] is False
        assert res["unrelatedDialogStillOpen"] is True
        assert "fatiador" in res["unrelatedErrorMsg"].lower()
        assert res["validDialogClosed"] is True, f"Dialog stayed open; res={res}"
        assert res["plateHours"] == "12"
        assert res["plateMinutes"] == "20"
        assert res["plateWeight"] == "225.9"
        assert res["platePurge"] == "0"
        assert res["liveWeight"] == "225.9 g"
        assert "12.3" in res["liveTime"]
        # Exactly 2 backend AI calls (text clipboard & Ctrl+V text were rejected client-side!)
        assert api_calls["count"] == 2
    finally:
        server.shutdown()
        server.server_close()
