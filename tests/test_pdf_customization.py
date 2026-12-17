import base64
import re
import zlib
from pathlib import Path
from bs4 import BeautifulSoup

from backend.pdf_service import (
    _allocate_cents,
    _compute_commercial_line_prices,
    _resolve_client_pdf_options,
    build_pdf_document,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"


def extract_all_pdf_text(pdf_bytes: bytes) -> str:
    """Decompresses all ReportLab content streams so assertions check every page/section."""
    chunks = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", pdf_bytes, re.DOTALL):
        raw = match.group(1).strip()
        for decoder in (
            lambda b: zlib.decompress(base64.a85decode(b, adobe=True)),
            lambda b: zlib.decompress(b),
        ):
            try:
                chunks.append(decoder(raw).decode("latin1", errors="replace"))
                break
            except Exception:
                continue
    return "\n".join(chunks)


def test_allocate_cents_exact_sum_and_edge_cases():
    # Repeating thirds must still sum to exact 100.00
    alloc = _allocate_cents([10.0, 10.0, 10.0], 100.00)
    assert len(alloc) == 3
    assert round(sum(alloc), 2) == 100.00
    assert sorted(alloc) == [33.33, 33.33, 33.34]

    # Zero weights fallback to equal split
    alloc_zero_w = _allocate_cents([0.0, 0.0], 50.00)
    assert alloc_zero_w == [25.00, 25.00]

    # Zero total amount returns zeros
    assert _allocate_cents([10.0, 20.0], 0.0) == [0.0, 0.0]
    assert _allocate_cents([], 50.0) == []


def test_compute_commercial_line_prices_absorbs_hidden_costs_and_overhead():
    summary = {
        "plates_details": [
            {"name": "Peça A", "quantity": 2, "total_cost": 40.0},
            {"name": "Peça B", "quantity": 1, "total_cost": 20.0},
        ],
        "bom_details": [
            {"name": "Parafuso M3", "category": "Fixadores", "quantity": 4, "subtotal": 10.0},
        ],
        "cad_hours": 2.0,
        "cad_labor_cost": 20.0,
        "post_hours": 0.0,
        "post_labor_cost": 0.0,
        "overhead_cost": 10.0,
        "base_cost": 100.0,
        "suggested_price": 150.0,
    }

    # Case 1: Itemized plates with BOM & labor hidden -> plates absorb all 150.00 (2:1 ratio => 100 & 50)
    opts_plates_only = {
        "show_item_prices": True,
        "show_material": False,
        "show_print_time": False,
        "bom_display": "hidden",
        "labor_display": "hidden",
    }
    res1 = _compute_commercial_line_prices(summary, opts_plates_only)
    assert res1["plate_subtotals"] == [100.0, 50.0]
    assert round(sum(res1["plate_subtotals"]), 2) == 150.0

    # Case 2: Itemized plates + priced BOM + priced labor -> all sum to 150.00, absorbing overhead proportionally
    opts_all_priced = {
        "show_item_prices": True,
        "show_material": False,
        "show_print_time": False,
        "bom_display": "priced",
        "labor_display": "priced",
    }
    res2 = _compute_commercial_line_prices(summary, opts_all_priced)
    total_visible = sum(res2["plate_subtotals"]) + sum(res2["bom_subtotals"]) + sum(res2["labor_subtotals"])
    assert round(total_visible, 2) == 150.0
    # Raw BOM cost was 10.0 -> commercial prorated BOM price must be strictly higher (16.67)
    assert res2["bom_subtotals"][0] > 10.0
    assert res2["labor_subtotals"][0] > 20.0

    # Case 3: Package mode for plates, priced BOM -> BOM still receives commercial markup factor (1.5x)
    opts_pkg_bom = {
        "show_item_prices": False,
        "show_material": False,
        "show_print_time": False,
        "bom_display": "priced",
        "labor_display": "hidden",
    }
    res3 = _compute_commercial_line_prices(summary, opts_pkg_bom)
    assert res3["bom_subtotals"] == [15.0]


def _create_rich_project(client, headers):
    fil = client.post("/api/filaments", json={
        "name": "PETG Azul - 3D Prime",
        "brand": "3D Prime",
        "material": "PETG",
        "color": "Azul",
        "color_hex": "#2563eb",
        "spool_weight_g": 1000.0,
        "spool_price": 100.0,
    }, headers=headers).json()

    pr = client.post("/api/printers", json={
        "name": "Bambu P1S",
        "acquisition_cost": 5000.0,
        "lifespan_hours": 5000.0,
        "avg_power_watts": 150.0,
        "maintenance_cost_per_hour": 1.0,
        "energy_rate_kwh": 1.0,
    }, headers=headers).json()

    proj = client.post("/api/projects", json={
        "name": "Caixa Técnica Blindada",
        "client_name": "Cliente Exigente",
        "cad_hours": 2.5,
        "cad_hourly_rate": 60.0,
        "post_process_hours": 1.5,
        "post_process_hourly_rate": 40.0,
        "overhead_cost": 15.0,
        "profit_margin_percent": 40.0,
        "tax_rate_percent": 10.0,
        "delivery_days": 4,
        "plates": [
            {
                "name": "Suporte Frontal",
                "printer_id": pr["id"],
                "filament_id": fil["id"],
                "print_time_hours": 3.5,
                "part_weight_g": 120.0,
                "purge_weight_g": 5.0,
                "failure_margin_percent": 10.0,
                "quantity": 2,
            },
            {
                "name": "Tampa Traseira",
                "printer_id": pr["id"],
                "filament_id": fil["id"],
                "print_time_hours": 1.5,
                "part_weight_g": 45.0,
                "purge_weight_g": 0.0,
                "failure_margin_percent": 10.0,
                "quantity": 1,
            },
        ],
        "bom_items": [
            {
                "name": "Parafuso M3x12 Inox",
                "category": "Fixadores",
                "quantity": 4,
                "unit_cost": 0.50,
            }
        ],
    }, headers=headers)
    assert proj.status_code == 201
    return proj.json()


def test_default_anti_questioning_client_pdf_and_technical_sheet(client, make_user):
    user_info = make_user(email="shield_default@example.com")
    headers = user_info["headers"]
    user = user_info["user"]

    # Verify new user starts with anti-questioning defaults
    assert user["pdf_show_item_prices"] is False
    assert user["pdf_show_material"] is False
    assert user["pdf_show_print_time"] is False
    assert user["pdf_bom_display"] == "hidden"
    assert user["pdf_labor_display"] == "hidden"

    proj = _create_rich_project(client, headers)
    proj_id = proj["id"]
    final_price = proj["summary"]["final_price_to_client"]

    # 1. Default Client PDF: hides print time, material, unit prices, BOM, and CAD/post hours
    res_client = client.get(f"/api/projects/{proj_id}/pdf?type=client", headers=headers)
    assert res_client.status_code == 200
    assert res_client.content.startswith(b"%PDF")
    txt_client = extract_all_pdf_text(res_client.content)

    assert "Suporte Frontal" in txt_client
    assert "Tampa Traseira" in txt_client
    assert f"R$ {final_price:.2f}" in txt_client
    assert "TOTAL GERAL DA PROPOSTA" in txt_client

    # Sensitive details must NOT appear on default shielded client PDF
    assert "PETG" not in txt_client
    assert "Tempo Est." not in txt_client
    assert "Valor Unit." not in txt_client
    assert "Parafuso M3x12 Inox" not in txt_client
    assert "2.00" not in txt_client  # raw BOM subtotal R$ 2.00 must not appear
    assert "Modelagem CAD" not in txt_client
    assert "2.5 h" not in txt_client
    assert "1.5 h" not in txt_client
    assert "7.0 h" not in txt_client  # 2 * 3.5h total print time

    # 2. Technical sheet ALWAYS preserves all operational & cost details
    res_tech = client.get(f"/api/projects/{proj_id}/pdf?type=technical", headers=headers)
    assert res_tech.status_code == 200
    txt_tech = extract_all_pdf_text(res_tech.content)
    assert "PETG" in txt_tech
    assert "7.0 h" in txt_tech
    assert "Parafuso M3x12 Inox" in txt_tech
    assert "Custo Base Total" in txt_tech


def test_client_pdf_query_overrides_and_user_preferences_persistence(client, make_user):
    user_info = make_user(email="pdf_overrides@example.com")
    headers = user_info["headers"]
    proj = _create_rich_project(client, headers)
    proj_id = proj["id"]
    suggested = proj["summary"]["suggested_price"]

    # 1. Query override: Itemized + Material + Print Time + BOM included (no prices) + Labor included (no hours)
    res_custom = client.get(
        f"/api/projects/{proj_id}/pdf?type=client"
        "&show_item_prices=true&show_material=true&show_print_time=true"
        "&bom_display=included&labor_display=included",
        headers=headers,
    )
    assert res_custom.status_code == 200
    txt = extract_all_pdf_text(res_custom.content)
    assert "PETG" in txt
    assert "Tempo Est." in txt
    assert "Valor Unit." in txt
    assert "Subtotal" in txt
    assert "7.0 h" in txt
    assert "Parafuso M3x12 Inox" in txt
    assert "Incluso" in txt
    assert "2.00" not in txt  # BOM included mode never exposes R$ 2.00 raw cost
    assert "Modelagem CAD" in txt
    assert "2.5 h" not in txt  # Labor never exposes hours on client PDF

    # 2. Query override: BOM priced & Labor priced -> commercial values (never raw costs or hours)
    res_priced = client.get(
        f"/api/projects/{proj_id}/pdf?type=client"
        "&show_item_prices=true&bom_display=priced&labor_display=priced",
        headers=headers,
    )
    assert res_priced.status_code == 200
    txt_priced = extract_all_pdf_text(res_priced.content)
    assert "COMPONENTES E ACESS" in txt_priced
    assert "SERVI" in txt_priced
    assert f"R$ {suggested:.2f}" in txt_priced
    assert "2.5 h" not in txt_priced
    assert "R$ 2.00" not in txt_priced  # Raw BOM cost must never appear

    # 3. Exhaustive 8 combinations of booleans must render without ReportLab layout errors
    for p_item in ("false", "true"):
        for p_mat in ("false", "true"):
            for p_time in ("false", "true"):
                r = client.get(
                    f"/api/projects/{proj_id}/pdf?type=client"
                    f"&show_item_prices={p_item}&show_material={p_mat}&show_print_time={p_time}",
                    headers=headers,
                )
                assert r.status_code == 200
                assert r.content.startswith(b"%PDF")

    # 4. Persist preferences via PUT /api/auth/preferences and verify GET /api/auth/me & default PDF
    pref_resp = client.put("/api/auth/preferences", json={
        "pdf_show_item_prices": True,
        "pdf_show_material": True,
        "pdf_show_print_time": False,
        "pdf_bom_display": "included",
        "pdf_labor_display": "priced",
    }, headers=headers)
    assert pref_resp.status_code == 200
    pref_data = pref_resp.json()
    assert pref_data["pdf_show_item_prices"] is True
    assert pref_data["pdf_show_material"] is True
    assert pref_data["pdf_show_print_time"] is False
    assert pref_data["pdf_bom_display"] == "included"
    assert pref_data["pdf_labor_display"] == "priced"

    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["pdf_bom_display"] == "included"

    # Without query params, PDF now uses saved user preferences
    res_saved = client.get(f"/api/projects/{proj_id}/pdf?type=client", headers=headers)
    assert res_saved.status_code == 200
    txt_saved = extract_all_pdf_text(res_saved.content)
    assert "PETG" in txt_saved
    assert "Valor Unit." in txt_saved
    assert "Tempo Est." not in txt_saved
    assert "Parafuso M3x12 Inox" in txt_saved
    assert "Incluso" in txt_saved
    assert "Modelagem CAD" in txt_saved

    # 5. Invalid enum value rejected with 422
    bad_pref = client.put("/api/auth/preferences", json={"pdf_bom_display": "invalid_mode"}, headers=headers)
    assert bad_pref.status_code == 422


def test_cad_only_project_without_plates_renders_clean_client_pdf(client, make_user):
    user_info = make_user(email="cad_only@example.com")
    headers = user_info["headers"]

    proj = client.post("/api/projects", json={
        "name": "Modelagem Mecânica Sob Medida",
        "client_name": "Indústria Beta",
        "cad_hours": 4.0,
        "cad_hourly_rate": 100.0,
        "profit_margin_percent": 25.0,
        "tax_rate_percent": 0.0,
        "plates": [],
    }, headers=headers).json()

    buf = build_pdf_document(proj, user_info["user"], doc_type="client", pdf_options={"show_item_prices": True})
    pdf_bytes = buf.getvalue()
    assert pdf_bytes.startswith(b"%PDF")
    txt = extract_all_pdf_text(pdf_bytes)
    assert "500.00" in txt
    assert "4.0 h" not in txt


def test_frontend_pdf_customization_contracts():
    # 1. settings-m3.html controls
    settings_soup = BeautifulSoup((FRONTEND_DIR / "settings-m3.html").read_text(encoding="utf-8"), "html.parser")
    for fid in (
        "pref-pdf-show-item-prices",
        "pref-pdf-show-material",
        "pref-pdf-show-print-time",
        "pref-pdf-bom-display",
        "pref-pdf-labor-display",
    ):
        assert settings_soup.find(id=fid) is not None, f"settings-m3.html missing #{fid}"

    # 2. Classic index.html & app.js parity
    index_soup = BeautifulSoup((FRONTEND_DIR / "index.html").read_text(encoding="utf-8"), "html.parser")
    for fid in (
        "pref-pdf-show-item-prices",
        "pref-pdf-show-material",
        "pref-pdf-show-print-time",
        "pref-pdf-bom-display",
        "pref-pdf-labor-display",
    ):
        assert index_soup.find(id=fid) is not None, f"index.html missing #{fid}"

    app_js = (FRONTEND_DIR / "js" / "app.js").read_text(encoding="utf-8")
    assert "pdf_show_item_prices" in app_js
    assert "pdf_bom_display" in app_js
    assert "pdf_labor_display" in app_js

    # 3. preview.html quick toggles and no hidden+flex CSS collision
    preview_text = (FRONTEND_DIR / "preview.html").read_text(encoding="utf-8")
    preview_soup = BeautifulSoup(preview_text, "html.parser")
    bar = preview_soup.find(id="client-pdf-options-bar")
    assert bar is not None
    assert "hidden" not in (bar.get("class") or []), "Do not combine Tailwind hidden + flex on #client-pdf-options-bar"
    for oid in (
        "opt-show-item-prices",
        "opt-show-material",
        "opt-show-print-time",
        "opt-bom-display",
        "opt-labor-display",
        "btn-shield-preset",
        "btn-save-pdf-defaults",
    ):
        assert preview_soup.find(id=oid) is not None, f"preview.html missing #{oid}"


def test_preview_route_serves_updated_customization_bar(client):
    resp = client.get("/preview")
    assert resp.status_code == 200
    assert "client-pdf-options-bar" in resp.text
    assert "opt-show-item-prices" in resp.text
    assert "btn-shield-preset" in resp.text


def test_sqlite_migration_adds_pdf_columns_on_legacy_users_table(tmp_path, monkeypatch):
    import sqlite3
    from sqlalchemy import create_engine, inspect
    import backend.database as db_mod

    legacy_db_path = tmp_path / "legacy_upgrade.db"
    conn = sqlite3.connect(legacy_db_path)
    conn.execute(
        "CREATE TABLE users ("
        "id INTEGER PRIMARY KEY, email VARCHAR(255) NOT NULL UNIQUE, "
        "password_hash VARCHAR(255) NOT NULL, theme_mode VARCHAR(20), theme_seed_color VARCHAR(20))"
    )
    conn.execute(
        "INSERT INTO users (id, email, password_hash) VALUES (1, 'old@example.com', 'hash')"
    )
    conn.commit()
    conn.close()

    tmp_engine = create_engine(f"sqlite:///{legacy_db_path}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(db_mod, "engine", tmp_engine)
    monkeypatch.setattr(db_mod, "DB_SCHEMA", "")
    db_mod.init_db()

    cols = {c["name"] for c in inspect(tmp_engine).get_columns("users")}
    for col in (
        "pdf_show_item_prices",
        "pdf_show_material",
        "pdf_show_print_time",
        "pdf_bom_display",
        "pdf_labor_display",
    ):
        assert col in cols, f"Migration did not add column {col}"

    verify_conn = sqlite3.connect(legacy_db_path)
    row = verify_conn.execute(
        "SELECT pdf_show_item_prices, pdf_show_material, pdf_show_print_time, pdf_bom_display, pdf_labor_display "
        "FROM users WHERE id = 1"
    ).fetchone()
    verify_conn.close()
    tmp_engine.dispose()

    assert row == (0, 0, 0, "hidden", "hidden")
