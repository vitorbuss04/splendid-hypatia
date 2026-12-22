import json
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import pytest
from bs4 import BeautifulSoup

from backend.engine import calculate_project_summary

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"


# ==============================================================================
# 1. ENGINE UNIT TESTS: FIXED SELLING PRICE vs TARGET MARGIN
# ==============================================================================

def test_engine_marketplace_fixed_price_adjusts_profit_and_taxes():
    """
    User scenario: base_cost = 10.92, target margin = 50%, tax = 6%.
    - In 'margin' mode: suggested_price = (10.92 * 1.5) / 0.94 = 17.43.
    - In 'fixed_price' mode at 19.99:
      * suggested_price = 19.99
      * final_price_to_client = 19.99
      * tax_amount = round(19.99 * 0.06, 2) = 1.20
      * net_revenue = 18.79
      * net_profit = 18.79 - 10.92 = 7.87
      * effective_profit_margin_percent = round(7.87 / 10.92 * 100, 2) = 72.07%
      * margin_based_suggested_price remains 17.43 for reference
    """
    base_plate = {
        "name": "Suporte Marketplace",
        "custom_printer_hourly_rate": 2.0,
        "custom_filament_cost_per_g": 0.10,
        "print_time_hours": 2.96,  # 5.92
        "part_weight_g": 50.0,     # 5.00 -> total plate = 10.92
        "purge_weight_g": 0.0,
        "failure_margin_percent": 0.0,
        "quantity": 1,
    }

    margin_project = {
        "name": "Anúncio Shopee",
        "pricing_mode": "margin",
        "fixed_selling_price": None,
        "profit_margin_percent": 50.0,
        "tax_rate_percent": 6.0,
        "discount_percent": 0.0,
        "shipping_cost": 0.0,
    }
    s_margin = calculate_project_summary(margin_project, [base_plate], [])
    assert s_margin["base_cost"] == 10.92
    assert s_margin["pricing_mode"] == "margin"
    assert s_margin["fixed_selling_price"] is None
    assert s_margin["suggested_price"] == 17.43
    assert s_margin["margin_based_suggested_price"] == 17.43
    assert s_margin["final_price_to_client"] == 17.43
    assert s_margin["effective_profit_margin_percent"] == 50.0

    fixed_project = {
        **margin_project,
        "pricing_mode": "fixed_price",
        "fixed_selling_price": 19.99,
    }
    s_fixed = calculate_project_summary(fixed_project, [base_plate], [])
    assert s_fixed["base_cost"] == 10.92
    assert s_fixed["pricing_mode"] == "fixed_price"
    assert s_fixed["fixed_selling_price"] == 19.99
    assert s_fixed["margin_based_suggested_price"] == 17.43
    assert s_fixed["suggested_price"] == 19.99
    assert s_fixed["final_price_to_client"] == 19.99
    assert s_fixed["tax_amount"] == 1.20
    assert s_fixed["net_revenue"] == 18.79
    assert s_fixed["net_profit"] == 7.87
    assert s_fixed["effective_profit_margin_percent"] == 72.07
    assert s_fixed["profit_margin_percent"] == 50.0


def test_engine_fixed_price_stays_locked_when_costs_increase():
    """In fixed_price mode, rising costs keep selling price constant and reduce profit margin."""
    plate_higher_cost = {
        "name": "Placa Pesada",
        "custom_printer_hourly_rate": 2.0,
        "custom_filament_cost_per_g": 0.10,
        "print_time_hours": 4.0,  # 8.00
        "part_weight_g": 70.0,    # 7.00 -> base_cost = 15.00
        "purge_weight_g": 0.0,
        "failure_margin_percent": 0.0,
        "quantity": 1,
    }
    project = {
        "pricing_mode": "fixed_price",
        "fixed_selling_price": 19.99,
        "profit_margin_percent": 50.0,
        "tax_rate_percent": 6.0,
        "discount_percent": 0.0,
        "shipping_cost": 0.0,
    }
    s = calculate_project_summary(project, [plate_higher_cost], [])
    assert s["base_cost"] == 15.00
    assert s["suggested_price"] == 19.99
    assert s["final_price_to_client"] == 19.99
    assert s["tax_amount"] == 1.20
    assert s["net_revenue"] == 18.79
    assert s["net_profit"] == 3.79
    assert s["effective_profit_margin_percent"] == 25.27


def test_engine_fixed_price_below_cost_yields_negative_profit():
    plate = {
        "name": "Peça Cara",
        "custom_printer_hourly_rate": 5.0,
        "custom_filament_cost_per_g": 0.10,
        "print_time_hours": 4.0,  # 20.00
        "part_weight_g": 100.0,   # 10.00 -> base_cost = 30.00
        "purge_weight_g": 0.0,
        "failure_margin_percent": 0.0,
        "quantity": 1,
    }
    project = {
        "pricing_mode": "fixed_price",
        "fixed_selling_price": 19.99,
        "profit_margin_percent": 30.0,
        "tax_rate_percent": 10.0,
        "discount_percent": 0.0,
        "shipping_cost": 0.0,
    }
    s = calculate_project_summary(project, [plate], [])
    assert s["suggested_price"] == 19.99
    assert s["tax_amount"] == 2.00
    assert s["net_revenue"] == 17.99
    assert s["net_profit"] == -12.01
    assert s["effective_profit_margin_percent"] == -40.03


def test_engine_fixed_price_with_discount_shipping_and_fallbacks():
    plate = {
        "name": "Peça Padrão",
        "custom_printer_hourly_rate": 2.0,
        "custom_filament_cost_per_g": 0.10,
        "print_time_hours": 2.5,  # 5.00
        "part_weight_g": 50.0,    # 5.00 -> base_cost = 10.00
        "purge_weight_g": 0.0,
        "failure_margin_percent": 0.0,
        "quantity": 1,
    }
    # Discount 10% + shipping 12.00 on fixed price 20.00
    s = calculate_project_summary(
        {
            "pricing_mode": "fixed_price",
            "fixed_selling_price": 20.00,
            "profit_margin_percent": 30.0,
            "tax_rate_percent": 10.0,
            "discount_percent": 10.0,
            "shipping_cost": 12.00,
        },
        [plate],
        [],
    )
    assert s["suggested_price"] == 20.00
    assert s["discount_amount"] == 2.00
    assert s["subtotal_after_discount"] == 18.00
    assert s["tax_amount"] == 1.80
    assert s["net_revenue"] == 16.20
    assert s["net_profit"] == 6.20
    assert s["effective_profit_margin_percent"] == 62.0
    assert s["final_price_to_client"] == 30.00  # 18.00 + 12.00

    # Fallback to margin mode if fixed_selling_price is None
    s_fallback = calculate_project_summary(
        {
            "pricing_mode": "fixed_price",
            "fixed_selling_price": None,
            "profit_margin_percent": 50.0,
            "tax_rate_percent": 0.0,
        },
        [plate],
        [],
    )
    assert s_fallback["pricing_mode"] == "margin"
    assert s_fallback["suggested_price"] == 15.00

    # Zero base cost with fixed price should not divide by zero
    s_zero = calculate_project_summary(
        {
            "pricing_mode": "fixed_price",
            "fixed_selling_price": 19.99,
            "profit_margin_percent": 30.0,
            "tax_rate_percent": 10.0,
        },
        [],
        [],
    )
    assert s_zero["base_cost"] == 0.0
    assert s_zero["suggested_price"] == 19.99
    assert s_zero["net_profit"] == 17.99
    assert s_zero["effective_profit_margin_percent"] == 0.0


# ==============================================================================
# 2. API ROUND-TRIP, DUPLICATE & PDF TESTS
# ==============================================================================

def test_api_fixed_price_crud_duplicate_and_pdf(client, make_user):
    user = make_user()
    headers = user["headers"]

    # 1. Create project in fixed_price mode
    create_payload = {
        "name": "Chaveiro Marketplace",
        "pricing_mode": "fixed_price",
        "fixed_selling_price": 19.99,
        "profit_margin_percent": 50.0,
        "tax_rate_percent": 6.0,
        "discount_percent": 0.0,
        "shipping_cost": 0.0,
        "plates": [
            {
                "name": "Placa 1",
                "custom_printer_hourly_rate": 2.0,
                "custom_filament_cost_per_g": 0.10,
                "print_time_hours": 2.96,
                "part_weight_g": 50.0,
                "purge_weight_g": 0.0,
                "failure_margin_percent": 0.0,
                "quantity": 1,
            }
        ],
    }
    resp = client.post("/api/projects", json=create_payload, headers=headers)
    assert resp.status_code == 201, resp.text
    proj = resp.json()
    pid = proj["id"]
    assert proj["pricing_mode"] == "fixed_price"
    assert proj["fixed_selling_price"] == 19.99
    assert proj["summary"]["pricing_mode"] == "fixed_price"
    assert proj["summary"]["final_price_to_client"] == 19.99
    assert proj["summary"]["margin_based_suggested_price"] == 17.43
    assert proj["summary"]["effective_profit_margin_percent"] == 72.07

    # 2. Update overhead cost without changing pricing_mode -> price stays 19.99, margin drops
    upd_resp = client.put(f"/api/projects/{pid}", json={"overhead_cost": 2.0}, headers=headers)
    assert upd_resp.status_code == 200, upd_resp.text
    updated = upd_resp.json()
    assert updated["pricing_mode"] == "fixed_price"
    assert updated["fixed_selling_price"] == 19.99
    assert updated["summary"]["final_price_to_client"] == 19.99
    assert updated["summary"]["base_cost"] == 12.92
    assert updated["summary"]["effective_profit_margin_percent"] < 72.07

    # 3. Duplicate preserves pricing_mode & fixed_selling_price
    dup_resp = client.post(f"/api/projects/{pid}/duplicate", headers=headers)
    assert dup_resp.status_code == 200, dup_resp.text
    dup = dup_resp.json()
    assert dup["pricing_mode"] == "fixed_price"
    assert dup["fixed_selling_price"] == 19.99
    assert dup["summary"]["final_price_to_client"] == 19.99

    # 4. PDF export succeeds in fixed_price mode
    pdf_resp = client.get(f"/api/projects/{pid}/pdf?type=client", headers=headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    # 5. Switch back to margin mode
    back_resp = client.put(
        f"/api/projects/{pid}",
        json={"pricing_mode": "margin", "fixed_selling_price": None},
        headers=headers,
    )
    assert back_resp.status_code == 200, back_resp.text
    back = back_resp.json()
    assert back["pricing_mode"] == "margin"
    assert back["fixed_selling_price"] is None
    # (12.92 * 1.50) / 0.94 = 20.62
    assert back["summary"]["final_price_to_client"] == 20.62


# ==============================================================================
# 3. FRONTEND DOM CONTRACTS & REAL HEADLESS BROWSER E2E VERIFICATION
# ==============================================================================

def test_calculator_m3_pricing_mode_dom_contracts():
    calc_html = (FRONTEND_DIR / "calculator-m3.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(calc_html, "html.parser")

    ids = [el["id"] for el in soup.find_all(id=True)]
    assert len(ids) == len(set(ids)), f"Duplicate IDs in calculator-m3.html: {[i for i in ids if ids.count(i) > 1]}"

    for expected_id in (
        "hero-price-pod",
        "btn-pricing-mode-toggle",
        "hero-mode-icon",
        "hero-mode-label",
        "live-final-price-input",
        "live-final-price",
        "hero-price-subtitle",
        "btn-mode-margin",
        "btn-mode-fixed",
        "pricing-mode-helper",
        "proj-margin",
        "proj-fixed-price",
        "live-suggested-price-label",
        "live-margin-ref-row",
        "live-margin-ref-price",
    ):
        assert soup.find(id=expected_id) is not None, f"Missing #{expected_id} in calculator-m3.html"


def test_browser_headless_fixed_price_marketplace_flow():
    """
    Runs calculator-m3.html in real headless Chrome/Edge with mocked API to verify:
    1. Initial margin mode (50% profit, 6% tax, cost 10.92) -> 17,43.
    2. Editing #live-final-price-input to '19,99' switches to Preço Fixo,
       keeps price at 19,99, recalculates tax (1,20), net profit (7,87),
       and margin (+72.1% / 72.07).
    3. Increasing overhead (+2,00) while in Preço Fixo keeps selling price at 19,99
       and lowers profit & effective margin.
    4. Clicking #btn-mode-margin switches back to Lucro Alvo, restores 50% margin,
       and recalculates selling price for the updated cost.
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
                    "email": "seller@example.com",
                    "full_name": "Seller",
                    "company_name": "Lab 3D",
                    "default_energy_rate": 0.85,
                    "default_failure_rate": 0.0,
                    "default_profit_margin": 50.0,
                    "default_tax_rate": 6.0,
                    "default_cad_rate": 50.0,
                    "default_post_rate": 30.0,
                })
                return
            if path == "/api/printers":
                self._json(200, [{"id": 1, "name": "Printer A", "machine_hourly_rate": 2.0}])
                return
            if path == "/api/filaments":
                self._json(200, [{"id": 1, "name": "PLA", "material": "PLA", "color_hex": "#111111", "spool_weight_g": 1000.0, "spool_price": 100.0}])
                return
            if path == "/api/projects":
                self._json(200, [])
                return
            if path == "/test-harness":
                harness_html = """<!DOCTYPE html>
<html><head><meta charset="utf-8"></head>
<body>
<iframe id="app-frame" style="width:1280px;height:900px;border:0"></iframe>
<pre id="harness-result">PENDING</pre>
<script>
localStorage.setItem('auth_token', 'fake-test-token');
const frame = document.getElementById('app-frame');
const out = document.getElementById('harness-result');

async function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

frame.addEventListener('load', async () => {
    try {
        const doc = frame.contentDocument;
        for (let i = 0; i < 60; i++) {
            if (doc.querySelector('[data-plate-card="0"]') && doc.getElementById('proj-margin')?.value === '50') break;
            await sleep(50);
        }

        // Set plate cost to 10.92: 50g (5.00) + 2h 58m (~2.9667h) OR overhead 10.92 with 0 plate cost
        const overheadEl = doc.getElementById('proj-overhead');
        overheadEl.value = '10.92';
        overheadEl.dispatchEvent(new Event('input', { bubbles: true }));
        await sleep(50);

        const step1 = {
            heroInput: doc.getElementById('live-final-price-input').value,
            modeLabel: doc.getElementById('hero-mode-label').textContent.trim(),
            marginVal: doc.getElementById('proj-margin').value,
            marginPill: doc.querySelector('.profit-margin-pill').textContent.trim(),
            refRowHidden: doc.getElementById('live-margin-ref-row').hidden,
        };

        // 2. Edit hero final price directly to '19,99'
        const heroEl = doc.getElementById('live-final-price-input');
        heroEl.value = '19,99';
        heroEl.dispatchEvent(new Event('input', { bubbles: true }));
        heroEl.dispatchEvent(new Event('blur', { bubbles: true }));
        await sleep(50);

        const step2 = {
            heroInput: heroEl.value,
            fixedField: doc.getElementById('proj-fixed-price').value,
            modeLabel: doc.getElementById('hero-mode-label').textContent.trim(),
            marginVal: doc.getElementById('proj-margin').value,
            marginPill: doc.querySelector('.profit-margin-pill').textContent.trim(),
            taxText: doc.getElementById('live-tax-amount').textContent.trim(),
            netProfitText: doc.getElementById('live-net-profit').textContent.trim(),
            refRowHidden: doc.getElementById('live-margin-ref-row').hidden,
            refPriceText: doc.getElementById('live-margin-ref-price').textContent.trim(),
        };

        // 3. Increase cost while locked in Preço Fixo -> price stays 19,99, profit drops
        overheadEl.value = '12.92';
        overheadEl.dispatchEvent(new Event('input', { bubbles: true }));
        await sleep(50);

        const step3 = {
            heroInput: heroEl.value,
            fixedField: doc.getElementById('proj-fixed-price').value,
            modeLabel: doc.getElementById('hero-mode-label').textContent.trim(),
            marginVal: doc.getElementById('proj-margin').value,
            netProfitText: doc.getElementById('live-net-profit').textContent.trim(),
        };

        // 4. Click 'Lucro Alvo' button -> unlocks fixed price and restores 50% target margin
        doc.getElementById('btn-mode-margin').click();
        await sleep(50);

        const step4 = {
            heroInput: heroEl.value,
            modeLabel: doc.getElementById('hero-mode-label').textContent.trim(),
            marginVal: doc.getElementById('proj-margin').value,
            marginPill: doc.querySelector('.profit-margin-pill').textContent.trim(),
            refRowHidden: doc.getElementById('live-margin-ref-row').hidden,
        };

        out.textContent = 'HARNESS_OK:' + JSON.stringify({ step1, step2, step3, step4 });
    } catch (e) {
        out.textContent = 'HARNESS_ERR:' + (e && e.stack ? e.stack : String(e));
    }
});
frame.src = '/calculator';
</script>
</body></html>"""
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(harness_html.encode("utf-8"))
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
        proc = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--virtual-time-budget=8000",
                "--dump-dom",
                f"http://127.0.0.1:{port}/test-harness",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
    finally:
        server.shutdown()
        server.server_close()

    assert proc.returncode == 0, f"Browser failed: {proc.stderr}"
    soup = BeautifulSoup(proc.stdout, "html.parser")
    res_el = soup.find(id="harness-result")
    assert res_el is not None, "Harness result element missing"
    text = res_el.text.strip()
    assert text.startswith("HARNESS_OK:"), f"Harness failed: {text}"

    data = json.loads(text[len("HARNESS_OK:"):])

    # Step 1: Margin mode (50%, cost 10.92, tax 6%) -> 17,43
    assert data["step1"]["heroInput"] == "17,43"
    assert data["step1"]["modeLabel"] == "Lucro Alvo"
    assert data["step1"]["marginPill"] == "+50.0%"
    assert data["step1"]["refRowHidden"] is True

    # Step 2: Fixed price 19,99 -> Preço Fixo, margin 72.07 (+72.1%), tax 1,20, net profit 7,87
    assert data["step2"]["heroInput"] == "19,99"
    assert data["step2"]["fixedField"] == "19,99"
    assert data["step2"]["modeLabel"] == "Preço Fixo"
    assert data["step2"]["marginVal"] == "72.07"
    assert data["step2"]["marginPill"] == "+72.1%"
    assert "1,20" in data["step2"]["taxText"]
    assert "7,87" in data["step2"]["netProfitText"]
    assert data["step2"]["refRowHidden"] is False
    assert "17,43" in data["step2"]["refPriceText"]

    # Step 3: Cost rises to 12.92 while locked -> price stays 19,99, net profit drops to 5,87
    assert data["step3"]["heroInput"] == "19,99"
    assert data["step3"]["fixedField"] == "19,99"
    assert data["step3"]["modeLabel"] == "Preço Fixo"
    assert data["step3"]["marginVal"] == "45.43"
    assert "5,87" in data["step3"]["netProfitText"]

    # Step 4: Back to Lucro Alvo -> restores 50% target margin -> (12.92 * 1.5) / 0.94 = 20,62
    assert data["step4"]["heroInput"] == "20,62"
    assert data["step4"]["modeLabel"] == "Lucro Alvo"
    assert data["step4"]["marginVal"] == "50"
    assert data["step4"]["marginPill"] == "+50.0%"
    assert data["step4"]["refRowHidden"] is True
