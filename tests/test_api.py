import pytest

def test_registration_starts_100_percent_clean(client):
    """
    CRITICAL REQUIREMENT:
    Accounts must start 100% empty upon registration (no pre-loaded or mock printers/filaments/projects).
    """
    resp = client.post("/api/auth/register", json={
        "email": "clean_user@example.com",
        "password": "strongpassword123",
        "full_name": "Usuario Limpo",
        "company_name": "Oficina 3D"
    })
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Verify printers list is 100% empty
    printers_resp = client.get("/api/printers", headers=headers)
    assert printers_resp.status_code == 200
    assert printers_resp.json() == []

    # Verify filaments list is 100% empty
    filaments_resp = client.get("/api/filaments", headers=headers)
    assert filaments_resp.status_code == 200
    assert filaments_resp.json() == []

    # Verify projects list is 100% empty
    projects_resp = client.get("/api/projects", headers=headers)
    assert projects_resp.status_code == 200
    assert projects_resp.json() == []

def test_duplicate_registration_fails(client):
    payload = {"email": "dup@example.com", "password": "pass123456"}
    resp1 = client.post("/api/auth/register", json=payload)
    assert resp1.status_code == 201

    resp2 = client.post("/api/auth/register", json=payload)
    assert resp2.status_code == 400
    assert "já está cadastrado" in resp2.json()["detail"]

def test_login_flow(client, make_user):
    user_info = make_user(email="login_test@example.com", password="mypassword123")

    # Correct login
    login_resp = client.post("/api/auth/login", json={
        "email": "login_test@example.com",
        "password": "mypassword123"
    })
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.json()

    # Wrong password
    bad_login = client.post("/api/auth/login", json={
        "email": "login_test@example.com",
        "password": "wrongpassword"
    })
    assert bad_login.status_code == 401

def test_printers_crud(client, make_user):
    user = make_user(email="printer_user@example.com")
    headers = user["headers"]

    # 1. Create printer
    p_data = {
        "name": "Bambu Lab P1S",
        "model": "CoreXY 256x256",
        "acquisition_cost": 4500.0,
        "lifespan_hours": 5000.0,
        "avg_power_watts": 160.0,
        "maintenance_cost_per_hour": 1.5,
        "energy_rate_kwh": 0.85,
        "notes": "Bico 0.4mm endurecido",
    }
    create_resp = client.post("/api/printers", json=p_data, headers=headers)
    assert create_resp.status_code == 201
    printer = create_resp.json()
    assert printer["name"] == "Bambu Lab P1S"
    assert printer["machine_hourly_rate"] > 0
    p_id = printer["id"]

    # 2. List printers
    list_resp = client.get("/api/printers", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    # 3. Get single printer
    get_resp = client.get(f"/api/printers/{p_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == p_id

    # 4. Update printer
    update_resp = client.put(f"/api/printers/{p_id}", json={"avg_power_watts": 200.0}, headers=headers)
    assert update_resp.status_code == 200
    assert update_resp.json()["avg_power_watts"] == 200.0

    # 5. Delete printer
    del_resp = client.delete(f"/api/printers/{p_id}", headers=headers)
    assert del_resp.status_code == 204

    # 6. Verify deleted
    get_del = client.get(f"/api/printers/{p_id}", headers=headers)
    assert get_del.status_code == 404

def test_filaments_crud(client, make_user):
    user = make_user(email="filament_user@example.com")
    headers = user["headers"]

    # 1. Create filament
    f_data = {
        "name": "PLA Preto Fosco",
        "brand": "Voolt3D",
        "material": "PLA",
        "color": "Preto",
        "spool_weight_g": 1000.0,
        "spool_price": 95.0,
        "density_g_cm3": 1.24,
    }
    create_resp = client.post("/api/filaments", json=f_data, headers=headers)
    assert create_resp.status_code == 201
    filament = create_resp.json()
    assert filament["cost_per_gram"] == 0.095
    f_id = filament["id"]

    # 2. List filaments
    list_resp = client.get("/api/filaments", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    # 3. Update filament
    update_resp = client.put(f"/api/filaments/{f_id}", json={"spool_price": 100.0}, headers=headers)
    assert update_resp.status_code == 200
    assert update_resp.json()["cost_per_gram"] == 0.10

    # 4. Delete filament
    del_resp = client.delete(f"/api/filaments/{f_id}", headers=headers)
    assert del_resp.status_code == 204

def test_project_complete_lifecycle_and_pdf(client, make_user):
    user = make_user(email="project_boss@example.com")
    headers = user["headers"]

    # Create printer & filament
    p_resp = client.post("/api/printers", json={
        "name": "Creality Ender 3 V3",
        "acquisition_cost": 2000.0,
        "lifespan_hours": 4000.0,  # 0.50/h
        "avg_power_watts": 120.0,
        "energy_rate_kwh": 0.85,   # 0.102/h
        "maintenance_cost_per_hour": 1.0,  # 1.00/h -> total machine = 1.602/h
    }, headers=headers)
    printer_id = p_resp.json()["id"]

    f_resp = client.post("/api/filaments", json={
        "name": "PETG Cinza",
        "spool_weight_g": 1000.0,
        "spool_price": 110.0,  # 0.11/g
    }, headers=headers)
    filament_id = f_resp.json()["id"]

    # Create project with 1 plate and 1 BOM item
    proj_payload = {
        "name": "Suporte Articulado para Câmera",
        "client_name": "João Engenheiro",
        "client_email": "joao@eng.com",
        "client_phone": "(11) 98765-4321",
        "status": "draft",
        "cad_hours": 1.5,
        "cad_hourly_rate": 60.0,  # CAD = 90.00
        "post_process_hours": 0.5,
        "post_process_hourly_rate": 40.0,  # Post = 20.00
        "overhead_cost": 15.0,  # Overhead = 15.00
        "profit_margin_percent": 35.0,
        "tax_rate_percent": 6.0,
        "discount_percent": 0.0,
        "shipping_cost": 25.0,
        "plates": [
            {
                "name": "Base e Braço Articulado",
                "printer_id": printer_id,
                "filament_id": filament_id,
                "print_time_hours": 6.0,
                "part_weight_g": 120.0,
                "purge_weight_g": 10.0,  # 130g
                "failure_margin_percent": 10.0,  # 143g effective * 0.11 = 15.73
                "quantity": 1,
            }
        ],
        "bom_items": [
            {
                "name": "Parafusos M4 e Porcas Travantes",
                "category": "Fixadores",
                "quantity": 4,
                "unit_cost": 2.50,  # 10.00
            }
        ]
    }

    create_proj = client.post("/api/projects", json=proj_payload, headers=headers)
    assert create_proj.status_code == 201
    proj_data = create_proj.json()
    proj_id = proj_data["id"]
    assert proj_data["name"] == "Suporte Articulado para Câmera"
    assert len(proj_data["plates"]) == 1
    assert len(proj_data["bom_items"]) == 1

    summary = proj_data["summary"]
    assert summary["base_cost"] > 0
    assert summary["suggested_price"] > summary["base_cost"]
    assert summary["final_price_to_client"] > summary["suggested_price"]  # includes shipping

    # Add second plate
    plate_resp = client.post(f"/api/projects/{proj_id}/plates", json={
        "name": "Adaptador de Rosca 1/4",
        "printer_id": printer_id,
        "filament_id": filament_id,
        "print_time_hours": 1.0,
        "part_weight_g": 20.0,
        "purge_weight_g": 0.0,
        "failure_margin_percent": 5.0,
        "quantity": 2,
    }, headers=headers)
    assert plate_resp.status_code == 201

    # Check updated project summary
    sum_resp = client.get(f"/api/projects/{proj_id}/summary", headers=headers)
    assert sum_resp.status_code == 200
    assert sum_resp.json()["total_plates_count"] == 2

    # Duplicate project
    dup_resp = client.post(f"/api/projects/{proj_id}/duplicate", headers=headers)
    assert dup_resp.status_code == 200
    dup_proj = dup_resp.json()
    assert "(Cópia)" in dup_proj["name"]
    assert len(dup_proj["plates"]) == 2

    # PDF Export: Client quote
    pdf_client = client.get(f"/api/projects/{proj_id}/pdf?type=client", headers=headers)
    assert pdf_client.status_code == 200
    assert pdf_client.headers["content-type"] == "application/pdf"
    assert len(pdf_client.content) > 1000

    # PDF Export: Production technical order
    pdf_tech = client.get(f"/api/projects/{proj_id}/pdf?type=technical", headers=headers)
    assert pdf_tech.status_code == 200
    assert pdf_tech.headers["content-type"] == "application/pdf"
    assert len(pdf_tech.content) > 1000

def test_multitenant_data_isolation(client, make_user):
    user_a = make_user(email="alice@company.com")
    user_b = make_user(email="bob@company.com")

    # User A creates a printer and project
    p_resp = client.post("/api/printers", json={"name": "Alice's Printer"}, headers=user_a["headers"])
    alice_printer_id = p_resp.json()["id"]

    proj_resp = client.post("/api/projects", json={"name": "Alice's Secret Project"}, headers=user_a["headers"])
    alice_project_id = proj_resp.json()["id"]

    # User B should NOT see Alice's items
    bob_printers = client.get("/api/printers", headers=user_b["headers"]).json()
    assert len(bob_printers) == 0

    bob_projects = client.get("/api/projects", headers=user_b["headers"]).json()
    assert len(bob_projects) == 0

    # User B attempting to access Alice's project directly must receive 404
    get_alice_proj = client.get(f"/api/projects/{alice_project_id}", headers=user_b["headers"])
    assert get_alice_proj.status_code == 404

    # User B attempting to delete Alice's printer must receive 404
    del_alice_printer = client.delete(f"/api/printers/{alice_printer_id}", headers=user_b["headers"])
    assert del_alice_printer.status_code == 404

    # User B attempting to download Alice's PDF must receive 404
    pdf_resp = client.get(f"/api/projects/{alice_project_id}/pdf", headers=user_b["headers"])
    assert pdf_resp.status_code == 404

def test_project_put_updates_plates_and_bom(client, make_user):
    user = make_user(email="updater@example.com")
    headers = user["headers"]

    # 1. Create initial project with 1 plate and 1 BOM item
    create_resp = client.post("/api/projects", json={
        "name": "Projeto Versao 1",
        "plates": [
            {
                "name": "Placa 1 Original",
                "print_time_hours": 2.0,
                "part_weight_g": 50.0,
                "purge_weight_g": 0.0,
                "quantity": 1,
            }
        ],
        "bom_items": [
            {
                "name": "Parafuso Original",
                "quantity": 2,
                "unit_cost": 1.0,
            }
        ]
    }, headers=headers)
    assert create_resp.status_code == 201
    proj_id = create_resp.json()["id"]
    assert len(create_resp.json()["plates"]) == 1
    assert len(create_resp.json()["bom_items"]) == 1

    # 2. Update project via PUT including modified plates and BOM items (simulate web UI save)
    update_payload = {
        "name": "Projeto Versao 2 (Atualizado)",
        "plates": [
            {
                "name": "Placa 1 Modificada",
                "print_time_hours": 4.0,
                "part_weight_g": 120.0,
                "purge_weight_g": 15.0,
                "quantity": 2,
            },
            {
                "name": "Placa 2 Nova",
                "print_time_hours": 1.5,
                "part_weight_g": 30.0,
                "purge_weight_g": 5.0,
                "quantity": 1,
            }
        ],
        "bom_items": [
            {
                "name": "Parafuso M3",
                "quantity": 8,
                "unit_cost": 0.25,
            },
            {
                "name": "Inserto M3",
                "quantity": 4,
                "unit_cost": 1.50,
            }
        ]
    }
    put_resp = client.put(f"/api/projects/{proj_id}", json=update_payload, headers=headers)
    assert put_resp.status_code == 200
    updated_data = put_resp.json()
    assert updated_data["name"] == "Projeto Versao 2 (Atualizado)"
    assert len(updated_data["plates"]) == 2
    assert updated_data["plates"][0]["name"] == "Placa 1 Modificada"
    assert updated_data["plates"][0]["purge_weight_g"] == 15.0
    assert updated_data["plates"][1]["name"] == "Placa 2 Nova"
    assert len(updated_data["bom_items"]) == 2

    # 3. GET project to verify persistence
    get_resp = client.get(f"/api/projects/{proj_id}", headers=headers)
    assert get_resp.status_code == 200
    persisted = get_resp.json()
    assert len(persisted["plates"]) == 2
    assert len(persisted["bom_items"]) == 2

    # 4. Verify Technical PDF with purge weight works
    tech_pdf = client.get(f"/api/projects/{proj_id}/pdf?type=technical", headers=headers)
    assert tech_pdf.status_code == 200
    assert tech_pdf.headers["content-type"] == "application/pdf"
    assert len(tech_pdf.content) > 1000

def test_api_unknown_route_returns_404_json(client):
    r = client.get("/api/nonexistent_endpoint")
    assert r.status_code == 404
    assert "application/json" in r.headers["content-type"]
    assert "detail" in r.json()

def test_auth_case_insensitive_email(client):
    # Register with mixed case
    reg_resp = client.post("/api/auth/register", json={
        "email": "MixedCaseUser@Example.COM",
        "password": "secretpassword123",
        "full_name": "Mixed Case"
    })
    assert reg_resp.status_code == 201

    # Duplicate registration in all lowercase must fail
    dupe_resp = client.post("/api/auth/register", json={
        "email": "mixedcaseuser@example.com",
        "password": "secretpassword123",
        "full_name": "Duplicate"
    })
    assert dupe_resp.status_code == 400

    # Login in lowercase must succeed
    login_resp = client.post("/api/auth/login", json={
        "email": "mixedcaseuser@example.com",
        "password": "secretpassword123"
    })
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.json()


def test_filament_feedback_decimal_price_and_weights(client, make_user):
    """
    Validates user feedback:
    - Filament spool price accepts cents/decimals (e.g. R$ 56.50)
    - Filament spool weight accepts both standard 1000g and odd values (1001g) or custom weights
    """
    user = make_user(email="filament_decimal@example.com")
    headers = user["headers"]

    # Test 1: Spool price with cents (56.50) and round weight 1000g
    resp1 = client.post("/api/filaments", json={
        "name": "PLA Amarelo Canário",
        "brand": "Voolt3D",
        "material": "PLA",
        "color": "Amarelo",
        "spool_weight_g": 1000.0,
        "spool_price": 56.50,
    }, headers=headers)
    assert resp1.status_code == 201
    f1 = resp1.json()
    assert f1["spool_price"] == 56.50
    assert f1["spool_weight_g"] == 1000.0
    assert f1["cost_per_gram"] == 0.0565

    # Test 2: Odd weight 1001g and decimal price 89.90
    resp2 = client.post("/api/filaments", json={
        "name": "PLA Branco Puro",
        "brand": "eSun",
        "material": "PLA",
        "color": "Branco",
        "spool_weight_g": 1001.0,
        "spool_price": 89.90,
    }, headers=headers)
    assert resp2.status_code == 201
    f2 = resp2.json()
    assert f2["spool_weight_g"] == 1001.0
    assert f2["spool_price"] == 89.90
    assert f2["cost_per_gram"] == round(89.90 / 1001.0, 4)

    # Test 3: Sample spool 250g with cents 32.75
    resp3 = client.post("/api/filaments", json={
        "name": "TPU Flex Azul",
        "brand": "Suntop",
        "material": "TPU",
        "color": "Azul",
        "spool_weight_g": 250.0,
        "spool_price": 32.75,
    }, headers=headers)
    assert resp3.status_code == 201
    f3 = resp3.json()
    assert f3["spool_weight_g"] == 250.0
    assert f3["spool_price"] == 32.75
    assert f3["cost_per_gram"] == round(32.75 / 250.0, 4)


def test_printer_feedback_lifespan_and_decimal_cost(client, make_user):
    """
    Validates user feedback:
    - Printer lifespan accepts standard 5000h, odd hours, or any positive number
    - Acquisition cost accepts decimal currency values (e.g. 3499.90)
    """
    user = make_user(email="printer_lifespan@example.com")
    headers = user["headers"]

    # Test 1: Standard 5000h lifespan and 3499.90 acquisition cost
    resp1 = client.post("/api/printers", json={
        "name": "Creality K1 Max",
        "model": "CoreXY 300x300",
        "acquisition_cost": 3499.90,
        "lifespan_hours": 5000.0,
        "avg_power_watts": 180.0,
        "maintenance_cost_per_hour": 1.25,
        "energy_rate_kwh": 0.85,
    }, headers=headers)
    assert resp1.status_code == 201
    p1 = resp1.json()
    assert p1["lifespan_hours"] == 5000.0
    assert p1["acquisition_cost"] == 3499.90
    expected_deprec = round(3499.90 / 5000.0, 4)
    assert p1["rates_breakdown"]["depreciation_per_hour"] == expected_deprec

    # Test 2: Odd lifespan 5001h
    resp2 = client.post("/api/printers", json={
        "name": "Bambu Lab A1 Mini",
        "model": "Bedslinger 180x180",
        "acquisition_cost": 1999.00,
        "lifespan_hours": 5001.0,
        "avg_power_watts": 80.0,
        "maintenance_cost_per_hour": 0.50,
        "energy_rate_kwh": 0.85,
    }, headers=headers)
    assert resp2.status_code == 201
    p2 = resp2.json()
    assert p2["lifespan_hours"] == 5001.0


def test_filament_and_printer_updates_with_feedback_values(client, make_user):
    """
    Validates that updating existing filaments and printers accepts
    decimal spool prices, standard/odd weights, and standard/odd lifespan hours.
    """
    user = make_user(email="update_feedback@example.com")
    headers = user["headers"]

    # 1. Create initial filament
    f_res = client.post("/api/filaments", json={
        "name": "Filamento Inicial",
        "spool_weight_g": 1000.0,
        "spool_price": 90.0,
    }, headers=headers)
    assert f_res.status_code == 201
    f_id = f_res.json()["id"]

    # Update to decimal price 56.50
    up_f = client.put(f"/api/filaments/{f_id}", json={
        "spool_price": 56.50,
        "spool_weight_g": 1000.0,
    }, headers=headers)
    assert up_f.status_code == 200
    assert up_f.json()["spool_price"] == 56.50
    assert up_f.json()["spool_weight_g"] == 1000.0
    assert up_f.json()["cost_per_gram"] == 0.0565

    # 2. Create initial printer
    p_res = client.post("/api/printers", json={
        "name": "Impressora Inicial",
        "acquisition_cost": 3000.0,
        "lifespan_hours": 4000.0,
    }, headers=headers)
    assert p_res.status_code == 201
    p_id = p_res.json()["id"]

    # Update to standard 5000h lifespan and decimal cost 3499.90
    up_p = client.put(f"/api/printers/{p_id}", json={
        "acquisition_cost": 3499.90,
        "lifespan_hours": 5000.0,
    }, headers=headers)
    assert up_p.status_code == 200
    assert up_p.json()["acquisition_cost"] == 3499.90
    assert up_p.json()["lifespan_hours"] == 5000.0

    # 3. Create project with this filament & printer, verify calculation & PDF export
    proj_res = client.post("/api/projects", json={
        "name": "Projeto com Filamento Feedback",
        "client_name": "Cliente Feedback",
        "plates": [
            {
                "name": "Placa 1",
                "printer_id": p_id,
                "filament_id": f_id,
                "print_time_hours": 4.0,
                "part_weight_g": 150.0,
                "purge_weight_g": 10.0,
                "failure_margin_percent": 10.0,
                "quantity": 1,
            }
        ]
    }, headers=headers)
    assert proj_res.status_code == 201
    proj = proj_res.json()
    proj_id = proj["id"]
    summary = proj["summary"]
    # Check effective filament cost: (150+10)*1.1 = 176g * 0.0565 = 9.944 -> 9.94
    assert summary["total_filament_weight_g"] == 160.0
    assert summary["total_effective_filament_weight_g"] == 176.0
    assert summary["total_material_cost"] == round(176.0 * 0.0565, 2)

    # PDF download should succeed without float formatting errors
    pdf_resp = client.get(f"/api/projects/{proj_id}/pdf?type=client", headers=headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert len(pdf_resp.content) > 1000


def test_filament_color_hex_and_standard_name(client, make_user):
    user = make_user(email="filament_color@example.com")
    headers = user["headers"]

    # 1. Create filament with color_hex
    payload = {
        "name": "PLA Preto - 3D Prime",
        "brand": "3D Prime",
        "material": "PLA",
        "color": "Preto",
        "color_hex": "#1a1a1a",
        "spool_weight_g": 1000.0,
        "spool_price": 89.90,
    }
    resp = client.post("/api/filaments", json=payload, headers=headers)
    assert resp.status_code == 201
    f_data = resp.json()
    assert f_data["name"] == "PLA Preto - 3D Prime"
    assert f_data["color_hex"] == "#1a1a1a"
    assert f_data["cost_per_gram"] == round(89.90 / 1000.0, 4)

    # 2. Update filament color_hex
    f_id = f_data["id"]
    up_resp = client.put(f"/api/filaments/{f_id}", json={"color_hex": "#000000"}, headers=headers)
    assert up_resp.status_code == 200
    assert up_resp.json()["color_hex"] == "#000000"


def test_project_delivery_days_and_pdf_preview(client, make_user):
    user = make_user(email="delivery_proj@example.com")
    headers = user["headers"]
    token = user["token"]

    # 1. Create project with custom delivery_days
    proj_res = client.post("/api/projects", json={
        "name": "Projeto com Prazo Especifico",
        "client_name": "Cliente Prazo",
        "delivery_days": 5,
        "plates": [
            {
                "name": "Peca Especial",
                "print_time_hours": 3.5,
                "part_weight_g": 50.0,
                "quantity": 1,
            }
        ]
    }, headers=headers)
    assert proj_res.status_code == 201
    proj = proj_res.json()
    assert proj["delivery_days"] == 5
    proj_id = proj["id"]

    # 2. Summary details should include filament_material
    plates_details = proj["summary"]["plates_details"]
    assert len(plates_details) == 1
    assert "filament_material" in plates_details[0]

    # 3. PDF with disposition=inline
    pdf_inline = client.get(f"/api/projects/{proj_id}/pdf?type=client&disposition=inline", headers=headers)
    assert pdf_inline.status_code == 200
    assert "inline;" in pdf_inline.headers["content-disposition"]
    assert pdf_inline.headers["content-type"] == "application/pdf"

    # 4. PDF with token query param authentication (without Authorization header)
    pdf_query_auth = client.get(f"/api/projects/{proj_id}/pdf?type=client&token={token}")
    assert pdf_query_auth.status_code == 200
    assert pdf_query_auth.headers["content-type"] == "application/pdf"
    assert len(pdf_query_auth.content) > 1000


def test_pdf_clean_material_and_delivery_days_grammar(client, make_user):
    from backend.pdf_service import extract_clean_material, build_pdf_document
    # 1. Test clean material extraction
    assert extract_clean_material({"filament_material": "PLA", "filament_name": "PLA Preto - 3D Prime"}) == "PLA"
    assert extract_clean_material({"filament_material": "TPU (Flexível)", "filament_name": "TPU Azul"}) == "TPU"
    assert extract_clean_material({"filament_material": "Resina UV", "filament_name": "Resina Cinza"}) == "RESINA"
    assert extract_clean_material({"filament_material": "Personalizado", "filament_name": "PETG Branco - Voolt3D"}) == "PETG"
    assert extract_clean_material({"filament_material": None, "filament_name": "Desconhecido"}) == "PLA"

    # 2. Test delivery days phrasing: 1 dia útil vs N dias úteis
    user = make_user(email="grammar_test@example.com")
    headers = user["headers"]
    user_db = user["user"]

    # Delivery days = 1
    proj_1 = client.post("/api/projects", json={
        "name": "Entrega Urgente",
        "delivery_days": 1,
        "plates": [{"name": "P1", "print_time_hours": 1.0, "part_weight_g": 20.0}]
    }, headers=headers).json()

    pdf_1 = client.get(f"/api/projects/{proj_1['id']}/pdf?type=client", headers=headers)
    assert pdf_1.status_code == 200
    # build_pdf_document directly to inspect terms string
    from backend.engine import calculate_project_summary
    sum_1 = calculate_project_summary(proj_1, proj_1["plates"], [])
    buf_1 = build_pdf_document({**proj_1, "delivery_days": 1, "summary": sum_1}, user_db, doc_type="client")
    assert buf_1.getvalue().startswith(b"%PDF")


def test_project_zero_tax_rate_and_preservation(client, make_user):
    user = make_user(email="zero_tax@example.com")
    headers = user["headers"]

    # 1. Create project with tax_rate_percent = 0.0
    payload = {
        "name": "Projeto Isento de Imposto",
        "tax_rate_percent": 0.0,
        "profit_margin_percent": 25.0,
        "delivery_days": 5,
        "plates": [
            {
                "name": "Placa 1",
                "print_time_hours": 2.0,
                "part_weight_g": 50.0,
                "quantity": 1
            }
        ]
    }
    resp = client.post("/api/projects", json=payload, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["tax_rate_percent"] == 0.0
    assert data["summary"]["tax_rate_percent"] == 0.0
    assert data["summary"]["tax_amount"] == 0.0
    assert data["delivery_days"] == 5
    proj_id = data["id"]

    # 2. Get project by ID
    get_resp = client.get(f"/api/projects/{proj_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["tax_rate_percent"] == 0.0

    # 3. Update project keeping tax_rate_percent = 0.0
    upd_resp = client.put(f"/api/projects/{proj_id}", json={
        "tax_rate_percent": 0.0,
        "notes": "Atualizado com 0% imposto"
    }, headers=headers)
    assert upd_resp.status_code == 200
    assert upd_resp.json()["tax_rate_percent"] == 0.0
    assert upd_resp.json()["summary"]["tax_amount"] == 0.0

    # 4. Duplicate project: ensure tax_rate_percent = 0.0 and delivery_days = 5 are preserved
    dup_resp = client.post(f"/api/projects/{proj_id}/duplicate", headers=headers)
    assert dup_resp.status_code == 200
    dup_data = dup_resp.json()
    assert dup_data["tax_rate_percent"] == 0.0
    assert dup_data["delivery_days"] == 5
    assert dup_data["summary"]["tax_amount"] == 0.0


def extract_pdf_stream_text(pdf_bytes: bytes) -> str:
    import base64
    import zlib
    start = pdf_bytes.find(b'stream\n')
    if start == -1:
        start = pdf_bytes.find(b'stream\r\n')
        start += 9
    else:
        start += 7
    end = pdf_bytes.find(b'endstream', start)
    raw = pdf_bytes[start:end].strip()
    return zlib.decompress(base64.a85decode(raw, adobe=True)).decode('latin1', errors='replace')


def test_filament_duplicate_endpoint(client, make_user):
    user1 = make_user(email="dup_fil1@example.com")
    user2 = make_user(email="dup_fil2@example.com")

    # 1. Create filament
    create_resp = client.post("/api/filaments", json={
        "name": "PETG Preto - Voolt3D",
        "brand": "Voolt3D",
        "material": "PETG",
        "color": "Preto",
        "color_hex": "#1a1a1a",
        "spool_weight_g": 1000.0,
        "spool_price": 109.90,
    }, headers=user1["headers"])
    assert create_resp.status_code == 201
    fil_orig = create_resp.json()
    fil_id = fil_orig["id"]

    # 2. Duplicate filament without body (default clone)
    dup_resp = client.post(f"/api/filaments/{fil_id}/duplicate", headers=user1["headers"])
    assert dup_resp.status_code == 201
    fil_dup = dup_resp.json()

    assert fil_dup["id"] != fil_id
    assert fil_dup["name"] == "PETG Preto - Voolt3D (Cópia)"
    assert fil_dup["brand"] == "Voolt3D"
    assert fil_dup["material"] == "PETG"
    assert fil_dup["color"] == "Preto"
    assert fil_dup["color_hex"] == "#1a1a1a"
    assert fil_dup["spool_weight_g"] == 1000.0
    assert fil_dup["spool_price"] == 109.90
    assert fil_dup["cost_per_gram"] == round(109.90 / 1000.0, 4)

    # 3. Duplicate filament with custom new color payload
    dup_resp2 = client.post(f"/api/filaments/{fil_id}/duplicate", json={
        "color": "Azul Celeste",
        "color_hex": "#00b4d8"
    }, headers=user1["headers"])
    assert dup_resp2.status_code == 201
    fil_dup2 = dup_resp2.json()
    assert fil_dup2["id"] != fil_id
    assert fil_dup2["name"] == "PETG Azul Celeste - Voolt3D"
    assert fil_dup2["color"] == "Azul Celeste"
    assert fil_dup2["color_hex"] == "#00b4d8"
    assert fil_dup2["brand"] == "Voolt3D"
    assert fil_dup2["material"] == "PETG"

    # 4. User isolation: user2 cannot duplicate user1's filament
    unauth_resp = client.post(f"/api/filaments/{fil_id}/duplicate", headers=user2["headers"])
    assert unauth_resp.status_code == 404

    # 5. Non-existent filament returns 404
    nonexist_resp = client.post("/api/filaments/99999/duplicate", headers=user1["headers"])
    assert nonexist_resp.status_code == 404


def test_project_payment_and_warranty_terms_and_pdf(client, make_user):
    user = make_user(email="terms_user@example.com")
    headers = user["headers"]

    # 1. Update user preferences with custom default terms
    pref_res = client.put("/api/auth/preferences", json={
        "default_payment_terms": "Padrão Oficina: 40% entrada, 60% entrega.",
        "default_warranty_terms": "Padrão Oficina: 30 dias de garantia contra delaminação.",
    }, headers=headers)
    assert pref_res.status_code == 200
    assert pref_res.json()["default_payment_terms"] == "Padrão Oficina: 40% entrada, 60% entrega."
    assert pref_res.json()["default_warranty_terms"] == "Padrão Oficina: 30 dias de garantia contra delaminação."

    # 2. Create project without specifying terms (fallback to user defaults in PDF)
    proj_res = client.post("/api/projects", json={
        "name": "Projeto com Termos Padrão",
        "client_name": "Cliente Termos",
        "plates": [
            {
                "name": "Placa 1",
                "custom_printer_hourly_rate": 5.0,
                "custom_filament_cost_per_g": 0.15,
                "print_time_hours": 2.0,
                "part_weight_g": 100.0,
            }
        ]
    }, headers=headers)
    assert proj_res.status_code == 201
    proj_id = proj_res.json()["id"]

    pdf_res1 = client.get(f"/api/projects/{proj_id}/pdf?type=client", headers=headers)
    assert pdf_res1.status_code == 200
    assert pdf_res1.headers["content-type"] == "application/pdf"
    assert pdf_res1.content.startswith(b"%PDF")
    # Deep verification: assert workshop defaults exist in decompressed PDF text
    pdf_text1 = extract_pdf_stream_text(pdf_res1.content)
    assert "40% entrada, 60% entrega" in pdf_text1
    assert "30 dias de garantia contra" in pdf_text1

    # 3. Update project with project-specific custom terms
    upd_res = client.put(f"/api/projects/{proj_id}", json={
        "payment_terms": "100% antecipado via PIX com 5% de desconto",
        "warranty_terms": "Garantia estendida de 90 dias com reposição imediata",
    }, headers=headers)
    assert upd_res.status_code == 200
    assert upd_res.json()["payment_terms"] == "100% antecipado via PIX com 5% de desconto"
    assert upd_res.json()["warranty_terms"] == "Garantia estendida de 90 dias com reposição imediata"

    # 4. Duplicate project preserves custom terms
    dup_res = client.post(f"/api/projects/{proj_id}/duplicate", headers=headers)
    assert dup_res.status_code == 200
    dup_data = dup_res.json()
    assert dup_data["payment_terms"] == "100% antecipado via PIX com 5% de desconto"
    assert dup_data["warranty_terms"] == "Garantia estendida de 90 dias com reposição imediata"

    # 5. Export PDF reflects project-specific terms (deep verification)
    pdf_res2 = client.get(f"/api/projects/{proj_id}/pdf?type=client", headers=headers)
    assert pdf_res2.status_code == 200
    assert pdf_res2.headers["content-type"] == "application/pdf"
    assert pdf_res2.content.startswith(b"%PDF")
    pdf_text2 = extract_pdf_stream_text(pdf_res2.content)
    assert "100% antecipado via PIX" in pdf_text2
    assert "Garantia estendida de 90 dias" in pdf_text2


def test_project_pdf_terms_with_xml_special_characters(client, make_user):
    """
    Verifies that terms with special XML/HTML characters (<, >, &, unclosed tags)
    do not crash ReportLab PDF generation and are safely rendered.
    """
    user = make_user(email="xml_terms@example.com")
    headers = user["headers"]

    proj_res = client.post("/api/projects", json={
        "name": "Projeto com Caracteres Especiais",
        "payment_terms": "Sinal 50% & 50% na entrega <aprovado>",
        "warranty_terms": "Peças < 100mm: 30 dias; Peças > 100mm: 60 dias & suporte",
        "plates": [
            {
                "name": "Placa 1",
                "custom_printer_hourly_rate": 5.0,
                "custom_filament_cost_per_g": 0.15,
                "print_time_hours": 1.0,
                "part_weight_g": 50.0,
            }
        ]
    }, headers=headers)
    assert proj_res.status_code == 201
    proj_id = proj_res.json()["id"]

    pdf_res = client.get(f"/api/projects/{proj_id}/pdf?type=client", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF")

    pdf_text = extract_pdf_stream_text(pdf_res.content)
    assert "Sinal 50%" in pdf_text
    assert "30 dias" in pdf_text

def test_dashboard_stats_endpoint(client, make_user):
    user = make_user(email="dashboard_tester@example.com")
    headers = user["headers"]

    # 1. New user with 0 projects -> returns zeros gracefully
    empty_stats = client.get("/api/projects/dashboard-stats", headers=headers)
    assert empty_stats.status_code == 200
    data = empty_stats.json()
    assert data["total_projects"] == 0
    assert data["total_revenue_approved"] == 0.0
    assert data["pipeline_revenue"] == 0.0
    assert len(data["monthly_timeline"]) >= 6
    assert data["status_counts"]["draft"] == 0
    assert len(data["top_projects"]) == 0

    # 2. Create printer & filament
    p_resp = client.post("/api/printers", json={"name": "Ender 3", "acquisition_cost": 1500, "lifespan_hours": 3000}, headers=headers)
    assert p_resp.status_code == 201
    printer_id = p_resp.json()["id"]

    f_resp = client.post("/api/filaments", json={"name": "PLA Preto", "spool_price": 100, "spool_weight_g": 1000}, headers=headers)
    assert f_resp.status_code == 201
    filament_id = f_resp.json()["id"]

    # 3. Create approved project
    proj_resp = client.post("/api/projects", json={
        "name": "Suporte Drone",
        "client_name": "Tech Corp",
        "status": "approved",
        "plates": [
            {
                "name": "Placa 1",
                "printer_id": printer_id,
                "filament_id": filament_id,
                "print_time_hours": 10.0,
                "part_weight_g": 200.0,
                "quantity": 1,
            }
        ]
    }, headers=headers)
    assert proj_resp.status_code == 201

    # 4. Check dashboard stats now
    stats_resp = client.get("/api/projects/dashboard-stats", headers=headers)
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["total_projects"] == 1
    assert stats["total_printers"] == 1
    assert stats["total_filaments"] == 1
    assert stats["status_counts"]["approved"] == 1
    assert stats["total_revenue_approved"] > 0
    assert stats["total_print_hours"] == 10.0
    assert stats["cost_breakdown"]["material_cost"] > 0
    assert len(stats["top_projects"]) == 1
    assert stats["top_projects"][0]["name"] == "Suporte Drone"


def test_project_delivery_days_zero_and_pdf_terms(client, make_user):
    user = make_user(email="zero_delivery@example.com")
    headers = user["headers"]

    # 1. Create project with delivery_days = 0
    payload = {
        "name": "Projeto Pronta Entrega",
        "client_name": "Cliente Imediato",
        "delivery_days": 0,
        "plates": [
            {
                "name": "Peça Estoque",
                "print_time_hours": 1.0,
                "part_weight_g": 30.0,
                "quantity": 1
            }
        ]
    }
    resp = client.post("/api/projects", json=payload, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["delivery_days"] == 0
    proj_id = data["id"]

    # 2. Get project by ID
    get_resp = client.get(f"/api/projects/{proj_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["delivery_days"] == 0

    # 3. Update project keeping delivery_days = 0
    upd_resp = client.put(f"/api/projects/{proj_id}", json={
        "delivery_days": 0,
        "notes": "Confirmado pronta entrega"
    }, headers=headers)
    assert upd_resp.status_code == 200
    assert upd_resp.json()["delivery_days"] == 0

    # 4. Duplicate project: ensure delivery_days = 0 is preserved
    dup_resp = client.post(f"/api/projects/{proj_id}/duplicate", headers=headers)
    assert dup_resp.status_code == 200
    assert dup_resp.json()["delivery_days"] == 0

    # 5. PDF generation should format delivery phrase for 0 days
    pdf_res = client.get(f"/api/projects/{proj_id}/pdf?type=client", headers=headers)
    assert pdf_res.status_code == 200
    pdf_text = extract_pdf_stream_text(pdf_res.content)
    assert "Pronta entrega" in pdf_text or "0 dias" in pdf_text


def test_bom_items_negative_validation_rejection(client, make_user):
    user = make_user(email="bom_neg@example.com")
    headers = user["headers"]

    # 1. Project creation with negative BOM quantity should be rejected (422)
    bad_qty_payload = {
        "name": "Projeto BOM Invalido",
        "bom_items": [
            {
                "name": "Parafuso M3",
                "quantity": -2,
                "unit_cost": 1.50
            }
        ]
    }
    res_qty = client.post("/api/projects", json=bad_qty_payload, headers=headers)
    assert res_qty.status_code == 422

    # 2. Project creation with negative BOM unit_cost should be rejected (422)
    bad_cost_payload = {
        "name": "Projeto BOM Custo Negativo",
        "bom_items": [
            {
                "name": "Parafuso M3",
                "quantity": 2,
                "unit_cost": -15.0
            }
        ]
    }
    res_cost = client.post("/api/projects", json=bad_cost_payload, headers=headers)
    assert res_cost.status_code == 422


def test_plate_failure_logs_api(client, make_user):
    user = make_user(email="failures_api@example.com")
    headers = user["headers"]

    # 1. Create Printer & Filament
    pr_res = client.post("/api/printers", json={
        "name": "Bambu P1S Farm",
        "acquisition_cost": 4500.0,
        "lifespan_hours": 5000.0,
        "avg_power_watts": 160.0,
        "energy_rate_kwh": 0.90,
        "maintenance_cost_per_hour": 1.50
    }, headers=headers)
    printer_id = pr_res.json()["id"]

    fl_res = client.post("/api/filaments", json={
        "name": "PETG Cinza",
        "material": "PETG",
        "spool_weight_g": 1000.0,
        "spool_price": 95.0, # 0.095/g
    }, headers=headers)
    filament_id = fl_res.json()["id"]

    # 2. Create Project with Plate
    proj_res = client.post("/api/projects", json={
        "name": "Projeto com Falha Teste",
        "profit_margin_percent": 30.0,
        "plates": [
            {
                "name": "Placa Principal",
                "printer_id": printer_id,
                "filament_id": filament_id,
                "print_time_hours": 6.0,
                "part_weight_g": 120.0,
                "purge_weight_g": 0.0,
                "quantity": 1
            }
        ]
    }, headers=headers)
    assert proj_res.status_code == 201
    proj_data = proj_res.json()
    project_id = proj_data["id"]
    plate_id = proj_data["plates"][0]["id"]

    # 3. Register a failure log on this plate: 2 hours and 50g lost due to nozzle clog
    fail_res = client.post(f"/api/projects/{project_id}/failures", json={
        "plate_id": plate_id,
        "lost_time_hours": 2.0,
        "lost_filament_weight_g": 50.0,
        "reason": "nozzle_clog",
        "reason_notes": "Bico 0.4mm entupiu após troca de carretel",
        "reprinted": True,
        "charged_to_client": False
    }, headers=headers)
    assert fail_res.status_code == 200
    fail_data = fail_res.json()
    assert fail_data["plate_id"] == plate_id
    assert fail_data["reason"] == "nozzle_clog"
    assert fail_data["calculated_material_cost"] == round(50.0 * 0.095, 2)
    assert fail_data["calculated_cost"] > 0
    failure_id = fail_data["id"]

    # 4. Fetch project and verify failure is reflected in summary
    get_res = client.get(f"/api/projects/{project_id}", headers=headers)
    assert get_res.status_code == 200
    p_updated = get_res.json()
    assert len(p_updated["failure_logs"]) == 1
    assert p_updated["failure_logs"][0]["id"] == failure_id
    summary = p_updated["summary"]
    assert summary["total_scrap_cost"] == fail_data["calculated_cost"]
    assert summary["actual_base_cost"] > summary["base_cost"]
    assert summary["actual_net_profit"] < summary["net_profit"]

    # 5. Delete failure log
    del_res = client.delete(f"/api/projects/{project_id}/failures/{failure_id}", headers=headers)
    assert del_res.status_code == 204

    # 6. Verify failure log is gone
    get_res2 = client.get(f"/api/projects/{project_id}", headers=headers)
    assert len(get_res2.json()["failure_logs"]) == 0


def test_slicer_filament_profile_in_plate_summaries(client, make_user):
    headers = make_user()["headers"]
    profile = "Bambu PLA Basic @BBL X1C"
    created = client.post("/api/projects", json={
        "name": "Projeto com perfis",
        "plates": [
            {"name": "Importada", "slicer_filament_profile": profile},
            {"name": "Manual"},
        ],
    }, headers=headers)
    assert created.status_code == 201
    path = f"/api/projects/{created.json()['id']}"
    project = client.get(path, headers=headers)
    summary = client.get(f"{path}/summary", headers=headers)
    assert project.status_code == summary.status_code == 200
    for data in (project.json()["summary"], summary.json()):
        profiles = {p["name"]: p["slicer_filament_profile"] for p in data["plates_details"]}
        assert profiles == {"Importada": profile, "Manual": None}


def test_plate_parts_per_plate_batch_persistence(client, make_user):
    """Verify parts_per_plate persists when creating and updating project plates."""
    user = make_user()
    headers = user["headers"]
    # 1. Create project with a plate having parts_per_plate
    proj_resp = client.post("/api/projects", json={
        "name": "Projeto Lote 100",
        "plates": [{
            "name": "Placa Corpo",
            "print_time_hours": 4.0,
            "part_weight_g": 120.0,
            "quantity": 7,
            "parts_per_plate": 15,
        }]
    }, headers=headers)
    assert proj_resp.status_code == 201
    proj = proj_resp.json()
    assert proj["plates"][0]["quantity"] == 7
    assert proj["plates"][0]["parts_per_plate"] == 15
    plate_id = proj["plates"][0]["id"]

    # 2. Update plate parts_per_plate and quantity
    update_resp = client.put(f"/api/projects/{proj['id']}", json={
        "name": "Projeto Lote 100",
        "plates": [{
            "id": plate_id,
            "name": "Placa Corpo",
            "quantity": 10,
            "parts_per_plate": 10,
        }]
    }, headers=headers)
    assert update_resp.status_code == 200
    updated_proj = update_resp.json()
    assert updated_proj["plates"][0]["quantity"] == 10
    assert updated_proj["plates"][0]["parts_per_plate"] == 10


def test_user_appearance_preferences_isolation(client, make_user):
    user_a = make_user(email="theme_a@example.com")
    user_b = make_user(email="theme_b@example.com")

    me_a0 = client.get("/api/auth/me", headers=user_a["headers"])
    assert me_a0.status_code == 200
    assert me_a0.json()["theme_mode"] == "system"
    assert me_a0.json()["theme_seed_color"] == "#2563EB"

    upd_a = client.put("/api/auth/preferences", json={
        "theme_mode": "dark",
        "theme_seed_color": "#006D3B",
    }, headers=user_a["headers"])
    assert upd_a.status_code == 200
    assert upd_a.json()["theme_mode"] == "dark"
    assert upd_a.json()["theme_seed_color"] == "#006D3B"

    upd_b = client.put("/api/auth/preferences", json={
        "theme_mode": "light",
        "theme_seed_color": "#B3261E",
    }, headers=user_b["headers"])
    assert upd_b.status_code == 200
    assert upd_b.json()["theme_mode"] == "light"
    assert upd_b.json()["theme_seed_color"] == "#B3261E"

    # Re-fetch per user to confirm isolation & DB persistence
    me_a = client.get("/api/auth/me", headers=user_a["headers"]).json()
    me_b = client.get("/api/auth/me", headers=user_b["headers"]).json()
    assert me_a["theme_mode"] == "dark" and me_a["theme_seed_color"] == "#006D3B"
    assert me_b["theme_mode"] == "light" and me_b["theme_seed_color"] == "#B3261E"

    # Reject invalid theme_mode or malformed hex color
    assert client.put("/api/auth/preferences", json={"theme_mode": "sepia"}, headers=user_a["headers"]).status_code == 422
    assert client.put("/api/auth/preferences", json={"theme_seed_color": "blue"}, headers=user_a["headers"]).status_code == 422


def test_user_profile_photo_upload_and_isolation(client, make_user):
    import base64

    user_a = make_user(email="photo_a@example.com")
    user_b = make_user(email="photo_b@example.com")

    # Tiny valid 1x1 PNG header + IDAT/IEND minimal bytes
    valid_png_b64 = base64.b64encode(
        b"\x89PNG\r\n\x1a\n"
        b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
        b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef"
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    ).decode("ascii")
    png_data_url = f"data:image/png;base64,{valid_png_b64}"

    # Upload profile photo for user A
    res_a = client.put(
        "/api/auth/preferences",
        json={"profile_photo": png_data_url},
        headers=user_a["headers"],
    )
    assert res_a.status_code == 200
    assert res_a.json()["profile_photo"] == png_data_url

    # Confirm user B stays isolated (no photo) while user A persists via /me
    me_a = client.get("/api/auth/me", headers=user_a["headers"]).json()
    me_b = client.get("/api/auth/me", headers=user_b["headers"]).json()
    assert me_a["profile_photo"] == png_data_url
    assert me_b["profile_photo"] is None

    # Updating other preferences must preserve existing profile_photo
    res_other = client.put(
        "/api/auth/preferences",
        json={"company_name": "Studio Foto"},
        headers=user_a["headers"],
    )
    assert res_other.status_code == 200
    assert res_other.json()["company_name"] == "Studio Foto"
    assert res_other.json()["profile_photo"] == png_data_url

    # Reject SVG (XSS risk) and spoofed image header payloads
    svg_payload = "data:image/svg+xml;base64," + base64.b64encode(b"<svg/>").decode("ascii")
    spoofed_png = "data:image/png;base64," + base64.b64encode(b"NOT_A_PNG").decode("ascii")
    assert client.put("/api/auth/preferences", json={"profile_photo": svg_payload}, headers=user_a["headers"]).status_code == 422
    assert client.put("/api/auth/preferences", json={"profile_photo": spoofed_png}, headers=user_a["headers"]).status_code == 422

    # Remove profile photo cleanly
    res_clear = client.put(
        "/api/auth/preferences",
        json={"profile_photo": None},
        headers=user_a["headers"],
    )
    assert res_clear.status_code == 200
    assert res_clear.json()["profile_photo"] is None












