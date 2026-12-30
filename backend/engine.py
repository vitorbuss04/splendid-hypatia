from typing import Dict, Any, List, Optional

def calculate_printer_hourly_rate(
    acquisition_cost: float = 0.0,
    lifespan_hours: float = 5000.0,
    avg_power_watts: float = 150.0,
    energy_rate_kwh: float = 0.85,
    maintenance_cost_per_hour: float = 1.0,
) -> Dict[str, float]:
    """
    Calculates detailed printer operational rates:
    - Deprecation per hour: acquisition_cost / lifespan_hours
    - Energy cost per hour: (avg_power_watts / 1000) * energy_rate_kwh
    - Maintenance reserve per hour
    - Total machine hourly rate
    """
    acquisition_cost = max(0.0, float(acquisition_cost or 0.0))
    lifespan_hours = float(lifespan_hours or 0.0)
    avg_power_watts = max(0.0, float(avg_power_watts or 0.0))
    energy_rate_kwh = max(0.0, float(energy_rate_kwh or 0.0))
    maintenance_cost_per_hour = max(0.0, float(maintenance_cost_per_hour or 0.0))

    depreciation_per_hour = (acquisition_cost / lifespan_hours) if lifespan_hours > 0 else 0.0
    energy_cost_per_hour = (avg_power_watts / 1000.0) * energy_rate_kwh
    total_hourly_rate = depreciation_per_hour + maintenance_cost_per_hour + energy_cost_per_hour

    return {
        "depreciation_per_hour": round(depreciation_per_hour, 4),
        "energy_cost_per_hour": round(energy_cost_per_hour, 4),
        "maintenance_cost_per_hour": round(maintenance_cost_per_hour, 4),
        "machine_hourly_rate": round(total_hourly_rate, 4),
    }


def calculate_plate_cost(
    plate: Any,
    printer: Optional[Any] = None,
    filament: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Calculates detailed cost for a single plate (multiplied by its quantity).
    Accepts SQLAlchemy models, dataclasses, or dicts.
    """
    def get_attr(obj, attr, default=0.0):
        if obj is None:
            return default
        if isinstance(obj, dict):
            return obj.get(attr, default)
        return getattr(obj, attr, default)

    name = str(get_attr(plate, "name", "Placa"))
    print_time_hours = max(0.0, float(get_attr(plate, "print_time_hours", 0.0) or 0.0))
    part_weight_g = max(0.0, float(get_attr(plate, "part_weight_g", 0.0) or 0.0))
    purge_weight_g = max(0.0, float(get_attr(plate, "purge_weight_g", 0.0) or 0.0))
    failure_margin_percent = max(0.0, float(get_attr(plate, "failure_margin_percent", 0.0) or 0.0))
    quantity = max(1, int(get_attr(plate, "quantity", 1) or 1))

    # Calculate filament cost per gram
    cost_per_gram = 0.0
    filament_name = "Filamento padrão"
    filament_material = "PLA"
    if filament is not None:
        spool_price = max(0.0, float(get_attr(filament, "spool_price", 0.0) or 0.0))
        spool_weight_g = float(get_attr(filament, "spool_weight_g", 1000.0) or 1000.0)
        cost_per_gram = (spool_price / spool_weight_g) if spool_weight_g > 0 else 0.0
        filament_name = str(get_attr(filament, "name", "Filamento"))
        filament_material = str(get_attr(filament, "material", "PLA"))
    else:
        custom_g = get_attr(plate, "custom_filament_cost_per_g", None)
        if custom_g is not None:
            cost_per_gram = max(0.0, float(custom_g or 0.0))
            filament_name = "Personalizado"
            filament_material = "Personalizado"

    # Total filament weight per unit and failure multiplier
    unit_raw_weight = part_weight_g + purge_weight_g
    failure_factor = 1.0 + (failure_margin_percent / 100.0)
    unit_effective_weight = unit_raw_weight * failure_factor
    unit_material_cost = unit_effective_weight * cost_per_gram

    # Calculate printer hourly rate
    machine_rate_details = {
        "depreciation_per_hour": 0.0,
        "energy_cost_per_hour": 0.0,
        "maintenance_cost_per_hour": 0.0,
        "machine_hourly_rate": 0.0,
    }
    printer_name = "Impressora padrão"
    if printer is not None:
        machine_rate_details = calculate_printer_hourly_rate(
            acquisition_cost=get_attr(printer, "acquisition_cost", 0.0),
            lifespan_hours=get_attr(printer, "lifespan_hours", 5000.0),
            avg_power_watts=get_attr(printer, "avg_power_watts", 150.0),
            energy_rate_kwh=get_attr(printer, "energy_rate_kwh", 0.85),
            maintenance_cost_per_hour=get_attr(printer, "maintenance_cost_per_hour", 1.0),
        )
        printer_name = str(get_attr(printer, "name", "Impressora"))
    else:
        custom_hr = get_attr(plate, "custom_printer_hourly_rate", None)
        if custom_hr is not None:
            rate = max(0.0, float(custom_hr or 0.0))
            machine_rate_details["machine_hourly_rate"] = rate
            printer_name = "Personalizada"

    machine_hourly_rate = machine_rate_details["machine_hourly_rate"]
    unit_machine_cost = print_time_hours * machine_hourly_rate
    unit_total_cost = unit_material_cost + unit_machine_cost

    # Multiplied by quantity
    total_material_cost = unit_material_cost * quantity
    total_machine_cost = unit_machine_cost * quantity
    total_cost = unit_total_cost * quantity
    total_time_hours = print_time_hours * quantity
    total_weight_g = unit_raw_weight * quantity
    total_effective_weight_g = unit_effective_weight * quantity

    # Energy, depreciation, maintenance breakdown totals
    total_energy_cost = (print_time_hours * machine_rate_details["energy_cost_per_hour"]) * quantity
    total_depreciation_cost = (print_time_hours * machine_rate_details["depreciation_per_hour"]) * quantity
    total_maintenance_cost = (print_time_hours * machine_rate_details["maintenance_cost_per_hour"]) * quantity

    return {
        "plate_id": get_attr(plate, "id", None),
        "name": name,
        "quantity": quantity,
        "parts_per_plate": max(1, int(get_attr(plate, "parts_per_plate", 1) or 1)),
        "total_parts_produced": quantity * max(1, int(get_attr(plate, "parts_per_plate", 1) or 1)),
        "printer_name": printer_name,
        "filament_name": filament_name,
        "filament_material": filament_material,
        "slicer_filament_profile": str(get_attr(plate, "slicer_filament_profile", "") or "") or None,
        "cost_per_gram": round(cost_per_gram, 4),
        "machine_hourly_rate": round(machine_hourly_rate, 4),
        "unit_print_time_hours": round(print_time_hours, 2),
        "part_weight_g": round(part_weight_g, 2),
        "purge_weight_g": round(purge_weight_g, 2),
        "failure_margin_percent": round(failure_margin_percent, 2),
        "unit_raw_weight_g": round(unit_raw_weight, 2),
        "unit_material_cost": round(unit_material_cost, 2),
        "unit_machine_cost": round(unit_machine_cost, 2),
        "unit_total_cost": round(unit_total_cost, 2),
        "total_time_hours": round(total_time_hours, 2),
        "total_weight_g": round(total_weight_g, 2),
        "total_effective_weight_g": round(total_effective_weight_g, 2),
        "total_material_cost": round(total_material_cost, 2),
        "total_machine_cost": round(total_machine_cost, 2),
        "total_energy_cost": round(total_energy_cost, 2),
        "total_depreciation_cost": round(total_depreciation_cost, 2),
        "total_maintenance_cost": round(total_maintenance_cost, 2),
        "total_cost": round(total_cost, 2),
    }


def calculate_failure_cost(
    log: Any,
    plate: Optional[Any] = None,
    printer: Optional[Any] = None,
    filament: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Calculates the financial loss of a failed print run (Scrap Cost):
    - Material wasted: lost_filament_weight_g * cost_per_gram
    - Machine & energy wasted: lost_time_hours * machine_hourly_rate
    """
    def get_attr(obj, attr, default=0.0):
        if obj is None:
            return default
        if isinstance(obj, dict):
            return obj.get(attr, default)
        return getattr(obj, attr, default)

    lost_time_hours = max(0.0, float(get_attr(log, "lost_time_hours", 0.0) or 0.0))
    lost_filament_weight_g = max(0.0, float(get_attr(log, "lost_filament_weight_g", 0.0) or 0.0))
    charged_to_client = bool(get_attr(log, "charged_to_client", False))
    reprinted = bool(get_attr(log, "reprinted", True))
    reason = str(get_attr(log, "reason", "other") or "other")
    reason_notes = str(get_attr(log, "reason_notes", "") or "")

    cost_per_gram = 0.09
    if filament is not None:
        spool_price = max(0.0, float(get_attr(filament, "spool_price", 0.0) or 0.0))
        spool_weight_g = float(get_attr(filament, "spool_weight_g", 1000.0) or 1000.0)
        cost_per_gram = (spool_price / spool_weight_g) if spool_weight_g > 0 else 0.0
    elif plate is not None:
        custom_g = get_attr(plate, "custom_filament_cost_per_g", None)
        if custom_g is not None:
            cost_per_gram = max(0.0, float(custom_g or 0.0))

    machine_hourly_rate = 2.0
    if printer is not None:
        rates = calculate_printer_hourly_rate(
            acquisition_cost=get_attr(printer, "acquisition_cost", 0.0),
            lifespan_hours=get_attr(printer, "lifespan_hours", 5000.0),
            avg_power_watts=get_attr(printer, "avg_power_watts", 150.0),
            energy_rate_kwh=get_attr(printer, "energy_rate_kwh", 0.85),
            maintenance_cost_per_hour=get_attr(printer, "maintenance_cost_per_hour", 1.0),
        )
        machine_hourly_rate = rates["machine_hourly_rate"]
    elif plate is not None:
        custom_hr = get_attr(plate, "custom_printer_hourly_rate", None)
        if custom_hr is not None:
            machine_hourly_rate = max(0.0, float(custom_hr or 0.0))

    calculated_material_cost = round(lost_filament_weight_g * cost_per_gram, 2)
    calculated_machine_cost = round(lost_time_hours * machine_hourly_rate, 2)
    calculated_cost = round(calculated_material_cost + calculated_machine_cost, 2)

    return {
        "id": get_attr(log, "id", None),
        "plate_id": get_attr(log, "plate_id", None),
        "lost_time_hours": round(lost_time_hours, 2),
        "lost_filament_weight_g": round(lost_filament_weight_g, 2),
        "reason": reason,
        "reason_notes": reason_notes,
        "reprinted": reprinted,
        "charged_to_client": charged_to_client,
        "calculated_material_cost": calculated_material_cost,
        "calculated_machine_cost": calculated_machine_cost,
        "calculated_cost": calculated_cost,
    }


def calculate_project_summary(
    project: Any,
    plates: List[Any],
    bom_items: List[Any],
    printers_by_id: Optional[Dict[int, Any]] = None,
    filaments_by_id: Optional[Dict[int, Any]] = None,
    failure_logs: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    """
    Computes complete project financials:
    - Plate costs (materials + machine + electricity)
    - BOM items
    - CAD & post-processing labor
    - Overhead
    - Target profit margin & tax deduction
    - Discount & shipping
    - Final selling price and margins
    """
    def get_attr(obj, attr, default=0.0):
        if obj is None:
            return default
        if isinstance(obj, dict):
            return obj.get(attr, default)
        return getattr(obj, attr, default)

    printers_map = printers_by_id or {}
    filaments_map = filaments_by_id or {}

    # 1. Plates calculation
    plates_details = []
    total_plates_cost = 0.0
    total_material_cost = 0.0
    total_machine_cost = 0.0
    total_energy_cost = 0.0
    total_depreciation_cost = 0.0
    total_maintenance_cost = 0.0
    total_print_time_hours = 0.0
    total_filament_weight_g = 0.0
    total_effective_filament_weight_g = 0.0

    for pl in plates:
        p_id = get_attr(pl, "printer_id", None)
        f_id = get_attr(pl, "filament_id", None)
        printer = printers_map.get(p_id) if p_id else getattr(pl, "printer", None)
        filament = filaments_map.get(f_id) if f_id else getattr(pl, "filament", None)

        c = calculate_plate_cost(pl, printer=printer, filament=filament)
        plates_details.append(c)

        total_plates_cost += c["total_cost"]
        total_material_cost += c["total_material_cost"]
        total_machine_cost += c["total_machine_cost"]
        total_energy_cost += c["total_energy_cost"]
        total_depreciation_cost += c["total_depreciation_cost"]
        total_maintenance_cost += c["total_maintenance_cost"]
        total_print_time_hours += c["total_time_hours"]
        total_filament_weight_g += c["total_weight_g"]
        total_effective_filament_weight_g += c["total_effective_weight_g"]

    # 2. BOM Items calculation
    bom_details = []
    total_bom_cost = 0.0
    total_bom_items_count = 0
    for b in bom_items:
        qty = max(0, int(get_attr(b, "quantity", 1) or 0))
        unit_c = max(0.0, float(get_attr(b, "unit_cost", 0.0) or 0.0))
        subtotal = qty * unit_c
        total_bom_cost += subtotal
        total_bom_items_count += qty
        bom_details.append({
            "id": get_attr(b, "id", None),
            "name": str(get_attr(b, "name", "Item BOM")),
            "category": str(get_attr(b, "category", "Fixadores")),
            "quantity": qty,
            "unit_cost": round(unit_c, 2),
            "subtotal": round(subtotal, 2),
            "notes": str(get_attr(b, "notes", "") or ""),
        })

    # 3. Labor & Services
    cad_hours = max(0.0, float(get_attr(project, "cad_hours", 0.0) or 0.0))
    cad_hourly_rate = max(0.0, float(get_attr(project, "cad_hourly_rate", 0.0) or 0.0))
    cad_labor_cost = cad_hours * cad_hourly_rate

    post_hours = max(0.0, float(get_attr(project, "post_process_hours", 0.0) or 0.0))
    post_hourly_rate = max(0.0, float(get_attr(project, "post_process_hourly_rate", 0.0) or 0.0))
    post_labor_cost = post_hours * post_hourly_rate

    total_labor_cost = cad_labor_cost + post_labor_cost

    # 4. Overhead & Base Cost
    overhead_cost = max(0.0, float(get_attr(project, "overhead_cost", 0.0) or 0.0))
    base_cost = total_plates_cost + total_bom_cost + total_labor_cost + overhead_cost

    # 5. Pricing, Margins and Taxes
    def _get_val(attr, default):
        val = get_attr(project, attr, default)
        if val is None:
            return default
        try:
            return float(val)
        except (ValueError, TypeError):
            return default

    pricing_mode_raw = str(get_attr(project, "pricing_mode", "margin") or "margin").strip().lower()
    fixed_price_raw = get_attr(project, "fixed_selling_price", None)
    fixed_selling_price: Optional[float] = None
    if fixed_price_raw is not None:
        try:
            fixed_selling_price = max(0.0, float(fixed_price_raw))
        except (ValueError, TypeError):
            fixed_selling_price = None

    is_fixed_price_mode = (pricing_mode_raw == "fixed_price" and fixed_selling_price is not None)
    pricing_mode = "fixed_price" if is_fixed_price_mode else "margin"

    profit_margin_percent = max(0.0, _get_val("profit_margin_percent", 30.0))
    tax_rate_percent = max(0.0, min(99.0, _get_val("tax_rate_percent", 6.0)))
    discount_percent = max(0.0, min(100.0, _get_val("discount_percent", 0.0)))
    shipping_cost = max(0.0, _get_val("shipping_cost", 0.0))

    # Mathematical formula from user requirement:
    # Margin-based Selling Price = (Base Cost * (1 + profit_margin%)) / (1 - tax_rate%)
    tax_divisor = max(0.01, 1.0 - (tax_rate_percent / 100.0))
    if base_cost > 0:
        margin_based_suggested_price = round((base_cost * (1.0 + (profit_margin_percent / 100.0))) / tax_divisor, 2)
    else:
        margin_based_suggested_price = 0.0

    if is_fixed_price_mode:
        suggested_price = round(fixed_selling_price, 2)
    else:
        suggested_price = margin_based_suggested_price

    discount_amount = round(suggested_price * (discount_percent / 100.0), 2)
    subtotal_after_discount = round(suggested_price - discount_amount, 2)

    # Tax calculated on the charged price
    tax_amount = round(subtotal_after_discount * (tax_rate_percent / 100.0), 2)
    net_revenue = round(subtotal_after_discount - tax_amount, 2)

    # Net profit after base costs and taxes
    net_profit = round(net_revenue - base_cost, 2)
    effective_profit_margin_percent = round((net_profit / base_cost * 100.0), 2) if base_cost > 0 else 0.0

    final_price_to_client = round(subtotal_after_discount + shipping_cost, 2)

    # 5.5 Failure Logs / Scrap Calculation
    failure_details = []
    total_scrap_cost = 0.0
    total_scrap_material_cost = 0.0
    total_scrap_machine_cost = 0.0
    total_scrap_filament_g = 0.0
    total_scrap_time_hours = 0.0
    total_scrap_absorbed = 0.0
    total_scrap_charged = 0.0

    plates_by_id = {}
    for pl in plates:
        pl_id = get_attr(pl, "id", None)
        if pl_id is not None:
            plates_by_id[pl_id] = pl

    raw_failures = failure_logs if failure_logs is not None else (getattr(project, "failure_logs", None) or [])

    for f in raw_failures:
        p_id = get_attr(f, "plate_id", None)
        pl = plates_by_id.get(p_id) if p_id else (plates[0] if plates else None)
        pr = None
        fl = None
        if pl:
            pr_id = get_attr(pl, "printer_id", None)
            fl_id = get_attr(pl, "filament_id", None)
            pr = printers_map.get(pr_id) if pr_id else getattr(pl, "printer", None)
            fl = filaments_map.get(fl_id) if fl_id else getattr(pl, "filament", None)

        f_calc = calculate_failure_cost(f, plate=pl, printer=pr, filament=fl)
        if hasattr(f, "calculated_cost"):
            f.calculated_material_cost = f_calc["calculated_material_cost"]
            f.calculated_machine_cost = f_calc["calculated_machine_cost"]
            f.calculated_cost = f_calc["calculated_cost"]

        failure_details.append(f_calc)
        total_scrap_cost += f_calc["calculated_cost"]
        total_scrap_material_cost += f_calc["calculated_material_cost"]
        total_scrap_machine_cost += f_calc["calculated_machine_cost"]
        total_scrap_filament_g += f_calc["lost_filament_weight_g"]
        total_scrap_time_hours += f_calc["lost_time_hours"]
        if f_calc["charged_to_client"]:
            total_scrap_charged += f_calc["calculated_cost"]
        else:
            total_scrap_absorbed += f_calc["calculated_cost"]

    # Actual costs and real net profit considering real scrap losses
    actual_base_cost = round(base_cost + total_scrap_cost, 2)
    actual_net_profit = round(net_revenue - (base_cost + total_scrap_absorbed), 2)
    actual_profit_margin_percent = round((actual_net_profit / actual_base_cost * 100.0), 2) if actual_base_cost > 0 else 0.0
    scrap_profit_loss = round(total_scrap_absorbed, 2)
    total_all_filament_g = total_filament_weight_g + total_scrap_filament_g
    scrap_rate_percent = round((total_scrap_filament_g / total_all_filament_g * 100.0), 1) if total_all_filament_g > 0 else 0.0

    return {
        "plates_details": plates_details,
        "bom_details": bom_details,
        "total_plates_count": len(plates_details),
        "total_bom_items_count": total_bom_items_count,
        "total_print_time_hours": round(total_print_time_hours, 2),
        "total_filament_weight_g": round(total_filament_weight_g, 2),
        "total_effective_filament_weight_g": round(total_effective_filament_weight_g, 2),
        # Costs breakdown
        "total_material_cost": round(total_material_cost, 2),
        "total_machine_cost": round(total_machine_cost, 2),
        "total_energy_cost": round(total_energy_cost, 2),
        "total_depreciation_cost": round(total_depreciation_cost, 2),
        "total_maintenance_cost": round(total_maintenance_cost, 2),
        "total_plates_cost": round(total_plates_cost, 2),
        "total_bom_cost": round(total_bom_cost, 2),
        # Labor
        "cad_hours": round(cad_hours, 2),
        "cad_hourly_rate": round(cad_hourly_rate, 2),
        "cad_labor_cost": round(cad_labor_cost, 2),
        "post_hours": round(post_hours, 2),
        "post_hourly_rate": round(post_hourly_rate, 2),
        "post_labor_cost": round(post_labor_cost, 2),
        "total_labor_cost": round(total_labor_cost, 2),
        "overhead_cost": round(overhead_cost, 2),
        # Totals and Pricing
        "base_cost": round(base_cost, 2),
        "pricing_mode": pricing_mode,
        "fixed_selling_price": round(fixed_selling_price, 2) if is_fixed_price_mode else None,
        "margin_based_suggested_price": round(margin_based_suggested_price, 2),
        "profit_margin_percent": round(profit_margin_percent, 2),
        "tax_rate_percent": round(tax_rate_percent, 2),
        "suggested_price": round(suggested_price, 2),
        "discount_percent": round(discount_percent, 2),
        "discount_amount": round(discount_amount, 2),
        "subtotal_after_discount": round(subtotal_after_discount, 2),
        "shipping_cost": round(shipping_cost, 2),
        "final_price_to_client": round(final_price_to_client, 2),
        "tax_amount": round(tax_amount, 2),
        "net_revenue": round(net_revenue, 2),
        "net_profit": round(net_profit, 2),
        "effective_profit_margin_percent": round(effective_profit_margin_percent, 2),
        # Failure / Scrap Breakdown
        "failure_details": failure_details,
        "total_scrap_cost": round(total_scrap_cost, 2),
        "total_scrap_material_cost": round(total_scrap_material_cost, 2),
        "total_scrap_machine_cost": round(total_scrap_machine_cost, 2),
        "total_scrap_filament_g": round(total_scrap_filament_g, 2),
        "total_scrap_time_hours": round(total_scrap_time_hours, 2),
        "total_scrap_absorbed": round(total_scrap_absorbed, 2),
        "total_scrap_charged": round(total_scrap_charged, 2),
        "actual_base_cost": actual_base_cost,
        "actual_net_profit": actual_net_profit,
        "actual_profit_margin_percent": actual_profit_margin_percent,
        "scrap_profit_loss": scrap_profit_loss,
        "scrap_rate_percent": scrap_rate_percent,
    }
