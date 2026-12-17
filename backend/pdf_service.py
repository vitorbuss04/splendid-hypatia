import io
import re
import html
import math
import datetime
from typing import Optional
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm

def extract_clean_material(p: dict) -> str:
    """Extracts pure material name (e.g. PLA, PETG, TPU, ABS, Resina) without extra descriptions."""
    mat = p.get("filament_material") or p.get("material") or ""
    mat = str(mat).strip()
    if mat and mat.lower() not in ("personalizado", "padrao", "padrão", "outro", "custom", "none", ""):
        first = mat.split()[0].split('(')[0].strip()
        if first.upper() in ("PLA", "PETG", "ABS", "TPU", "ASA", "PC", "NYLON", "PA", "HIPS", "PVA", "RESINA"):
            return first.upper()
        return first.upper() if len(first) <= 6 else mat
    fname = str(p.get("filament_name", "")).upper()
    for known in ("PLA", "PETG", "ABS", "TPU", "ASA", "PC", "NYLON", "PA", "HIPS", "PVA", "RESINA"):
        if re.search(rf"\b{known}\b", fname):
            return known
    return "PLA"


def _resolve_client_pdf_options(user_data: dict, pdf_options: Optional[dict] = None) -> dict:
    """Resolves commercial PDF display options with anti-questioning defaults."""
    opts = pdf_options or {}

    def _pick_bool(opt_key: str, user_key: str, default: bool = False) -> bool:
        if opt_key in opts and opts[opt_key] is not None:
            return bool(opts[opt_key])
        if user_data and user_key in user_data and user_data[user_key] is not None:
            return bool(user_data[user_key])
        return default

    def _pick_mode(opt_key: str, user_key: str, default: str = "hidden") -> str:
        val = opts.get(opt_key)
        if val is None and user_data:
            val = user_data.get(user_key)
        val_str = str(val or default).strip().lower()
        return val_str if val_str in ("hidden", "included", "priced") else default

    return {
        "show_item_prices": _pick_bool("show_item_prices", "pdf_show_item_prices", False),
        "show_material": _pick_bool("show_material", "pdf_show_material", False),
        "show_print_time": _pick_bool("show_print_time", "pdf_show_print_time", False),
        "bom_display": _pick_mode("bom_display", "pdf_bom_display", "hidden"),
        "labor_display": _pick_mode("labor_display", "pdf_labor_display", "hidden"),
    }


def _allocate_cents(weights: list, total_amount: float) -> list:
    """Allocates total_amount across weights in exact cents without rounding drift."""
    if not weights:
        return []
    target_cents = max(0, int(round(float(total_amount or 0.0) * 100)))
    if target_cents == 0:
        return [0.0] * len(weights)

    clean_weights = [max(0.0, float(w or 0.0)) for w in weights]
    total_w = sum(clean_weights)
    if total_w <= 0:
        clean_weights = [1.0] * len(weights)
        total_w = float(len(weights))

    exact_cents = [(w / total_w) * target_cents for w in clean_weights]
    floored = [int(math.floor(c)) for c in exact_cents]
    remainder = target_cents - sum(floored)
    if remainder > 0:
        order = sorted(
            range(len(exact_cents)),
            key=lambda idx: (exact_cents[idx] - floored[idx], clean_weights[idx]),
            reverse=True,
        )
        for idx in order[:remainder]:
            floored[idx] += 1
    return [c / 100.0 for c in floored]


def _compute_commercial_line_prices(summary: dict, opts: dict) -> dict:
    """
    Computes commercial selling prices (including margin, taxes, overhead, and
    diluted hidden costs) for visible priced lines on the client PDF.
    Never exposes raw internal costs or hours.
    """
    plates_details = summary.get("plates_details", []) or []
    bom_details = summary.get("bom_details", []) or []
    cad_hours = float(summary.get("cad_hours", 0.0) or 0.0)
    post_hours = float(summary.get("post_hours", 0.0) or 0.0)
    cad_cost = max(0.0, float(summary.get("cad_labor_cost", 0.0) or 0.0))
    post_cost = max(0.0, float(summary.get("post_labor_cost", 0.0) or 0.0))
    suggested_price = max(0.0, float(summary.get("suggested_price", 0.0) or 0.0))
    base_cost = max(0.0, float(summary.get("base_cost", 0.0) or 0.0))

    show_item_prices = opts["show_item_prices"]
    bom_priced = (opts["bom_display"] == "priced") and bool(bom_details)
    labor_rows = []
    if cad_hours > 0:
        labor_rows.append(("Modelagem CAD / Ajuste 3D", "Desenvolvimento e otimização geométrica para manufatura", cad_cost))
    if post_hours > 0:
        labor_rows.append(("Acabamento e Pós-processamento", "Preparação superficial, remoção de suportes e acabamento", post_cost))
    labor_priced = (opts["labor_display"] == "priced") and bool(labor_rows)

    plate_subtotals = [0.0] * len(plates_details)
    bom_subtotals = [0.0] * len(bom_details)
    labor_subtotals = [0.0] * len(labor_rows)

    if suggested_price <= 0:
        return {
            "plate_subtotals": plate_subtotals,
            "bom_subtotals": bom_subtotals,
            "labor_subtotals": labor_subtotals,
            "labor_rows": labor_rows,
        }

    # If item prices are shown, prorate suggested_price cleanly across all visible priced lines
    # so their sum matches suggested_price to the exact cent (absorbing overhead & hidden sections).
    if show_item_prices:
        weights = []
        slots = []
        for idx, p in enumerate(plates_details):
            weights.append(max(0.0, float(p.get("total_cost", 0.0) or 0.0)))
            slots.append(("plate", idx))
        if bom_priced:
            for idx, b in enumerate(bom_details):
                weights.append(max(0.0, float(b.get("subtotal", 0.0) or 0.0)))
                slots.append(("bom", idx))
        if labor_priced:
            for idx, l in enumerate(labor_rows):
                weights.append(max(0.0, float(l[2] or 0.0)))
                slots.append(("labor", idx))

        allocated = _allocate_cents(weights, suggested_price)
        for (kind, idx), val in zip(slots, allocated):
            if kind == "plate":
                plate_subtotals[idx] = val
            elif kind == "bom":
                bom_subtotals[idx] = val
            elif kind == "labor":
                labor_subtotals[idx] = val
    else:
        # Package mode for plates, but if BOM or Labor was explicitly set to 'priced',
        # apply commercial markup factor (suggested_price / base_cost) so raw cost is never leaked.
        factor = (suggested_price / base_cost) if base_cost > 0 else 1.0
        if bom_priced:
            bom_subtotals = [round(max(0.0, float(b.get("subtotal", 0.0) or 0.0)) * factor, 2) for b in bom_details]
        if labor_priced:
            labor_subtotals = [round(max(0.0, float(l[2] or 0.0)) * factor, 2) for l in labor_rows]

    return {
        "plate_subtotals": plate_subtotals,
        "bom_subtotals": bom_subtotals,
        "labor_subtotals": labor_subtotals,
        "labor_rows": labor_rows,
    }


def build_pdf_document(
    project_data: dict,
    user_data: dict,
    doc_type: str = "client",
    pdf_options: Optional[dict] = None,
) -> io.BytesIO:
    """
    Builds a professional PDF document.
    doc_type:
      - 'client': Commercial quote for the customer
      - 'technical': Internal production worksheet
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )

    styles = getSampleStyleSheet()
    
    # Custom color palette: Modern Slate & Vibrant Blue
    PRIMARY = colors.HexColor("#1e293b")  # Dark Slate
    ACCENT = colors.HexColor("#2563eb")   # Royal Blue
    ACCENT_LIGHT = colors.HexColor("#eff6ff")
    TEXT_MUTED = colors.HexColor("#64748b")
    BORDER_COLOR = colors.HexColor("#e2e8f0")
    BG_LIGHT = colors.HexColor("#f8fafc")
    SUCCESS = colors.HexColor("#059669")

    # Typography styles
    style_header_company = ParagraphStyle(
        "HeaderCompany",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=PRIMARY,
    )
    style_header_sub = ParagraphStyle(
        "HeaderSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=TEXT_MUTED,
    )
    style_doc_title = ParagraphStyle(
        "DocTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        alignment=2,  # Right
        textColor=ACCENT,
    )
    style_doc_num = ParagraphStyle(
        "DocNum",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        alignment=2,  # Right
        textColor=TEXT_MUTED,
    )
    style_section_title = ParagraphStyle(
        "SectionTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=PRIMARY,
        spaceBefore=8,
        spaceAfter=4,
    )
    style_cell = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=PRIMARY,
    )
    style_cell_bold = ParagraphStyle(
        "TableCellBold",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=PRIMARY,
    )
    style_cell_right = ParagraphStyle(
        "TableCellRight",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        alignment=2,
        textColor=PRIMARY,
    )
    style_cell_header = ParagraphStyle(
        "TableHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=colors.white,
    )
    style_cell_header_right = ParagraphStyle(
        "TableHeaderRight",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        alignment=2,
        textColor=colors.white,
    )

    story = []

    # 1. Header with Company & Document Info
    company_name = user_data.get("company_name") or user_data.get("full_name") or "Serviços de Impressão 3D"
    contact_parts = []
    if user_data.get("phone"):
        contact_parts.append(f"Tel: {user_data['phone']}")
    if user_data.get("email"):
        contact_parts.append(f"E-mail: {user_data['email']}")
    contact_text = " | ".join(contact_parts) if contact_parts else "Projetos e Prototipagem Rápida em Manufatura Aditiva"

    doc_name = "ORÇAMENTO COMERCIAL" if doc_type == "client" else "FICHA TÉCNICA DE PRODUÇÃO"
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_str = now_utc.strftime("%d/%m/%Y")
    valid_str = (now_utc + datetime.timedelta(days=15)).strftime("%d/%m/%Y")
    quote_code = f"#{int(project_data.get('id', 1) or 1):04d}"

    header_table_data = [
        [
            Paragraph(html.escape(str(company_name)), style_header_company),
            Paragraph(doc_name, style_doc_title),
        ],
        [
            Paragraph(html.escape(str(contact_text)), style_header_sub),
            Paragraph(f"Orçamento: <b>{quote_code}</b> | Emissão: {now_str}", style_doc_num),
        ],
    ]
    if doc_type == "client":
        header_table_data.append([
            Paragraph("", style_header_sub),
            Paragraph(f"Validade da Proposta: {valid_str}", style_doc_num),
        ])

    header_table = Table(header_table_data, colWidths=[110 * mm, 72 * mm])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 4 * mm))
    story.append(HRFlowable(width="100%", thickness=1.5, color=ACCENT, spaceAfter=8))

    # 2. Client & Project Details Box
    client_name = html.escape(str(project_data.get("client_name") or "Cliente não informado"))
    client_email = html.escape(str(project_data.get("client_email") or "—"))
    client_phone = html.escape(str(project_data.get("client_phone") or "—"))
    project_title = html.escape(str(project_data.get("name") or "Projeto sem título"))
    status_label = html.escape(str(project_data.get("status", "draft")).upper())

    info_data = [
        [
            Paragraph(f"<b>Projeto:</b> {project_title}", style_cell),
            Paragraph(f"<b>Cliente:</b> {client_name}", style_cell),
        ],
        [
            Paragraph(f"<b>Status:</b> {status_label}", style_cell),
            Paragraph(f"<b>Contato:</b> {client_phone} | {client_email}", style_cell),
        ]
    ]
    info_table = Table(info_data, colWidths=[91 * mm, 91 * mm])
    info_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), BG_LIGHT),
        ('BOX', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 4 * mm))

    summary = project_data.get("summary", {})
    plates_details = summary.get("plates_details", [])
    bom_details = summary.get("bom_details", [])

    # 3. Content depending on Document Type
    if doc_type == "client":
        # CLIENT QUOTE VIEW (respecting anti-questioning defaults & customizations)
        opts = _resolve_client_pdf_options(user_data, pdf_options)
        show_item_prices = opts["show_item_prices"]
        show_material = opts["show_material"]
        show_print_time = opts["show_print_time"]
        bom_display = opts["bom_display"]
        labor_display = opts["labor_display"]

        pricing = _compute_commercial_line_prices(summary, opts)
        sec_num = 1

        story.append(Paragraph(f"{sec_num}. ITENS DO ORÇAMENTO", style_section_title))

        w_mat = 26 * mm if show_material else 0
        w_time = 26 * mm if show_print_time else 0
        w_unit = 28 * mm if show_item_prices else 0
        w_sub = 28 * mm if show_item_prices else 0
        w_qty = 16 * mm if (show_material or show_print_time or show_item_prices) else 24 * mm
        w_desc = 182 * mm - (w_mat + w_time + w_unit + w_sub + w_qty)

        header_row = [Paragraph("Item / Descrição", style_cell_header)]
        col_widths = [w_desc]
        if show_material:
            header_row.append(Paragraph("Material", style_cell_header))
            col_widths.append(w_mat)
        header_row.append(Paragraph("Qtd", style_cell_header_right))
        col_widths.append(w_qty)
        if show_print_time:
            header_row.append(Paragraph("Tempo Est.", style_cell_header_right))
            col_widths.append(w_time)
        if show_item_prices:
            header_row.append(Paragraph("Valor Unit.", style_cell_header_right))
            header_row.append(Paragraph("Subtotal", style_cell_header_right))
            col_widths.extend([w_unit, w_sub])

        plate_table_data = [header_row]

        suggested_price_val = float(summary.get("suggested_price", 0.0) or 0.0)
        if not plates_details:
            if suggested_price_val > 0 and bom_display != "priced" and labor_display != "priced":
                empty_row = [Paragraph("<b>Serviço de Projeto / Manufatura Aditiva</b>", style_cell)]
                if show_material:
                    empty_row.append(Paragraph("—", style_cell))
                empty_row.append(Paragraph("1", style_cell_right))
                if show_print_time:
                    empty_row.append(Paragraph("—", style_cell_right))
                if show_item_prices:
                    empty_row.append(Paragraph(f"R$ {suggested_price_val:.2f}", style_cell_right))
                    empty_row.append(Paragraph(f"R$ {suggested_price_val:.2f}", style_cell_right))
                plate_table_data.append(empty_row)
            else:
                empty_row = [Paragraph("Nenhuma peça impressa configurada", style_cell)]
                if show_material:
                    empty_row.append(Paragraph("—", style_cell))
                empty_row.append(Paragraph("0", style_cell_right))
                if show_print_time:
                    empty_row.append(Paragraph("—", style_cell_right))
                if show_item_prices:
                    empty_row.append(Paragraph("—", style_cell_right))
                    empty_row.append(Paragraph("—", style_cell_right))
                plate_table_data.append(empty_row)
        else:
            for idx, p in enumerate(plates_details):
                qty = max(1, int(p.get("quantity", 1) or 1))
                row = [Paragraph(f"<b>{html.escape(str(p.get('name', 'Placa')))}</b>", style_cell)]
                if show_material:
                    mat_name = html.escape(extract_clean_material(p))
                    row.append(Paragraph(mat_name, style_cell))
                row.append(Paragraph(str(qty), style_cell_right))
                if show_print_time:
                    row.append(Paragraph(f"{float(p.get('total_time_hours', 0.0) or 0.0):.1f} h", style_cell_right))
                if show_item_prices:
                    line_sub = pricing["plate_subtotals"][idx]
                    unit_val = line_sub / qty
                    row.append(Paragraph(f"R$ {unit_val:.2f}", style_cell_right))
                    row.append(Paragraph(f"R$ {line_sub:.2f}", style_cell_right))
                plate_table_data.append(row)

        plate_table = Table(plate_table_data, colWidths=col_widths)
        plate_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), PRIMARY),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (-1, -1), 5),
            ('RIGHTPADDING', (0, 0), (-1, -1), 5),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
            ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ]))
        story.append(plate_table)
        story.append(Spacer(1, 4 * mm))

        # BOM Items (hidden / included without price / commercial price)
        if bom_details and bom_display in ("included", "priced"):
            sec_num += 1
            bom_title = (
                f"{sec_num}. COMPONENTES E ACESSÓRIOS INCLUSOS"
                if bom_display == "included"
                else f"{sec_num}. COMPONENTES E ACESSÓRIOS ADICIONAIS"
            )
            story.append(Paragraph(bom_title, style_section_title))
            last_col_label = "Situação" if bom_display == "included" else "Subtotal"
            bom_table_data = [[
                Paragraph("Componente", style_cell_header),
                Paragraph("Categoria", style_cell_header),
                Paragraph("Qtd", style_cell_header_right),
                Paragraph(last_col_label, style_cell_header_right),
            ]]
            for idx, b in enumerate(bom_details):
                last_cell_txt = "Incluso" if bom_display == "included" else f"R$ {pricing['bom_subtotals'][idx]:.2f}"
                bom_table_data.append([
                    Paragraph(html.escape(str(b.get("name", "Componente"))), style_cell),
                    Paragraph(html.escape(str(b.get("category", "Geral"))), style_cell),
                    Paragraph(str(b.get("quantity", 1)), style_cell_right),
                    Paragraph(last_cell_txt, style_cell_right),
                ])
            bom_table = Table(bom_table_data, colWidths=[80 * mm, 42 * mm, 22 * mm, 38 * mm])
            bom_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), PRIMARY),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('LEFTPADDING', (0, 0), (-1, -1), 5),
                ('RIGHTPADDING', (0, 0), (-1, -1), 5),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
                ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ]))
            story.append(bom_table)
            story.append(Spacer(1, 4 * mm))

        # Services / Labor (never exposes hours to client; hidden / included / commercial price)
        labor_rows = pricing["labor_rows"]
        if labor_rows and labor_display in ("included", "priced"):
            sec_num += 1
            story.append(Paragraph(f"{sec_num}. SERVIÇOS TÉCNICOS E ACABAMENTO", style_section_title))
            last_srv_label = "Situação" if labor_display == "included" else "Valor"
            srv_table_data = [[
                Paragraph("Serviço", style_cell_header),
                Paragraph("Descrição", style_cell_header),
                Paragraph(last_srv_label, style_cell_header_right),
            ]]
            for idx, (srv_title, srv_desc, _) in enumerate(labor_rows):
                last_srv_txt = "Incluso" if labor_display == "included" else f"R$ {pricing['labor_subtotals'][idx]:.2f}"
                srv_table_data.append([
                    Paragraph(html.escape(srv_title), style_cell_bold),
                    Paragraph(html.escape(srv_desc), style_cell),
                    Paragraph(last_srv_txt, style_cell_right),
                ])
            srv_table = Table(srv_table_data, colWidths=[58 * mm, 86 * mm, 38 * mm])
            srv_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), PRIMARY),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('LEFTPADDING', (0, 0), (-1, -1), 5),
                ('RIGHTPADDING', (0, 0), (-1, -1), 5),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
                ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ]))
            story.append(srv_table)
            story.append(Spacer(1, 4 * mm))

        # 4. Financial Summary & Total Box
        story.append(Paragraph("RESUMO FINANCEIRO DA PROPOSTA", style_section_title))

        subtotal_price = float(summary.get("suggested_price", 0.0) or 0.0)
        discount_amount = float(summary.get("discount_amount", 0.0) or 0.0)
        discount_percent = float(summary.get("discount_percent", 0.0) or 0.0)
        shipping_cost = float(summary.get("shipping_cost", 0.0) or 0.0)
        final_price = float(summary.get("final_price_to_client", 0.0) or 0.0)

        has_bom_priced = (bom_display == "priced") and bool(bom_details)
        has_labor_priced = (labor_display == "priced") and bool(labor_rows)
        show_subtotal_row = (
            discount_amount > 0
            or shipping_cost > 0
            or show_item_prices
            or has_bom_priced
            or has_labor_priced
        )

        fin_rows = []
        if show_subtotal_row:
            fin_rows.append([
                Paragraph("Subtotal dos Itens e Serviços:", style_cell_bold),
                Paragraph(f"R$ {subtotal_price:.2f}", style_cell_right),
            ])
        if discount_amount > 0:
            fin_rows.append([
                Paragraph(f"Desconto Comercial ({discount_percent:.1f}%):", style_cell),
                Paragraph(f"- R$ {discount_amount:.2f}", style_cell_right)
            ])
        if shipping_cost > 0:
            fin_rows.append([
                Paragraph("Frete / Envio:", style_cell),
                Paragraph(f"+ R$ {shipping_cost:.2f}", style_cell_right)
            ])
        fin_rows.append([
            Paragraph("<b>TOTAL GERAL DA PROPOSTA:</b>", ParagraphStyle("BigTot", parent=style_cell_bold, fontSize=12, leading=15, textColor=ACCENT)),
            Paragraph(f"<b>R$ {final_price:.2f}</b>", ParagraphStyle("BigTotVal", parent=style_cell_right, fontSize=13, leading=15, textColor=ACCENT)),
        ])

        fin_table = Table(fin_rows, colWidths=[120 * mm, 62 * mm])
        fin_table.setStyle(TableStyle([
            ('BACKGROUND', (0, -1), (-1, -1), ACCENT_LIGHT),
            ('BOX', (0, 0), (-1, -1), 1, ACCENT),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(fin_table)
        story.append(Spacer(1, 5 * mm))

        # 5. Terms & Payment Info Box
        pix_info = user_data.get("pix_key")
        delivery_days_raw = project_data.get("delivery_days")
        try:
            delivery_days = int(delivery_days_raw) if delivery_days_raw is not None else None
        except (ValueError, TypeError):
            delivery_days = None

        if delivery_days is None or delivery_days < 0:
            calc_days = max(1, int(summary.get('total_print_time_hours', 1) / 8) + 1)
            unit_days = "dia útil" if calc_days == 1 else "dias úteis"
            delivery_phrase = f"Estimado em até {calc_days} {unit_days} após aprovação."
        elif delivery_days == 0:
            delivery_phrase = "Pronta entrega / Retirada imediata (0 dias úteis)."
        else:
            unit_days = "dia útil" if delivery_days == 1 else "dias úteis"
            delivery_phrase = f"Estimado em até {delivery_days} {unit_days} após aprovação."

        payment_terms = (
            (project_data.get("payment_terms") or "").strip()
            or (user_data.get("default_payment_terms") or "").strip()
            or "A combinar / 50% na aprovação e 50% na entrega."
        )
        warranty_terms = (
            (project_data.get("warranty_terms") or "").strip()
            or (user_data.get("default_warranty_terms") or "").strip()
            or "Garantia de fabricação contra defeitos dimensionais ou delaminação de camadas conforme especificações acordadas."
        )

        safe_payment_terms = html.escape(payment_terms)
        safe_warranty_terms = html.escape(warranty_terms)
        safe_pix_info = html.escape(str(pix_info)) if pix_info else None

        terms_text = f"""<b>Condições de Pagamento:</b> {safe_payment_terms}<br/>
{f'<b>Chave PIX:</b> {safe_pix_info}<br/>' if safe_pix_info else ''}
<b>Prazo de Produção:</b> {delivery_phrase}<br/>
<b>Garantia:</b> {safe_warranty_terms}"""
        
        terms_p = Paragraph(terms_text, ParagraphStyle("Terms", parent=styles["Normal"], fontSize=8.5, leading=12, textColor=PRIMARY))
        terms_table = Table([[terms_p]], colWidths=[182 * mm])
        terms_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), BG_LIGHT),
            ('BOX', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(terms_table)

    else:
        # TECHNICAL PRODUCTION WORKSHEET VIEW
        story.append(Paragraph("1. PARÂMETROS OPERACIONAIS DE PRODUÇÃO (PLACAS)", style_section_title))

        tech_table_data = [[
            Paragraph("Placa", style_cell_header),
            Paragraph("Impressora", style_cell_header),
            Paragraph("Material", style_cell_header),
            Paragraph("Tempo Unit.", style_cell_header_right),
            Paragraph("Peso Peça", style_cell_header_right),
            Paragraph("Purga", style_cell_header_right),
            Paragraph("Qtd", style_cell_header_right),
            Paragraph("Tempo Total", style_cell_header_right),
        ]]

        for p in plates_details:
            mat_name = html.escape(extract_clean_material(p))
            tech_table_data.append([
                Paragraph(f"<b>{html.escape(str(p.get('name', 'Placa')))}</b>", style_cell),
                Paragraph(html.escape(str(p.get("printer_name", "Padrão"))), style_cell),
                Paragraph(mat_name, style_cell),
                Paragraph(f"{p.get('unit_print_time_hours', 0.0):.1f} h", style_cell_right),
                Paragraph(f"{p.get('part_weight_g', p.get('unit_raw_weight_g', 0.0)):.1f} g", style_cell_right),
                Paragraph(f"{p.get('purge_weight_g', 0.0):.1f} g", style_cell_right),
                Paragraph(str(p.get("quantity", 1)), style_cell_right),
                Paragraph(f"{p.get('total_time_hours', 0.0):.1f} h", style_cell_right),
            ])

        tech_table = Table(tech_table_data, colWidths=[36*mm, 28*mm, 28*mm, 18*mm, 18*mm, 16*mm, 14*mm, 24*mm])
        tech_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), PRIMARY),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
            ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ]))
        story.append(tech_table)
        story.append(Spacer(1, 4 * mm))

        # Checklist BOM
        if bom_details:
            story.append(Paragraph("2. CHECKLIST DE MONTAGEM E INSUMOS (BOM)", style_section_title))
            chk_table_data = [[
                Paragraph("Item Insumo", style_cell_header),
                Paragraph("Categoria", style_cell_header),
                Paragraph("Qtd Requerida", style_cell_header_right),
                Paragraph("Conferência [ OK ]", style_cell_header_right),
            ]]
            for b in bom_details:
                chk_table_data.append([
                    Paragraph(html.escape(str(b.get("name", "Item"))), style_cell),
                    Paragraph(html.escape(str(b.get("category", "Geral"))), style_cell),
                    Paragraph(str(b.get("quantity", 1)), style_cell_right),
                    Paragraph("[  ] Conferido", style_cell_right),
                ])
            chk_table = Table(chk_table_data, colWidths=[70 * mm, 45 * mm, 32 * mm, 35 * mm])
            chk_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), PRIMARY),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('LEFTPADDING', (0, 0), (-1, -1), 5),
                ('RIGHTPADDING', (0, 0), (-1, -1), 5),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
                ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ]))
            story.append(chk_table)
            story.append(Spacer(1, 4 * mm))

        # Internal Cost breakdown for Owner/Operator
        story.append(Paragraph("3. DEMONSTRATIVO DE CUSTOS INTERNOS E MARGENS", style_section_title))
        raw_w = summary.get('total_filament_weight_g', 0.0)
        eff_w = summary.get('total_effective_filament_weight_g', raw_w)
        weight_label = f"{raw_w:.1f} g ({eff_w:.1f} g c/ falha)" if eff_w != raw_w else f"{raw_w:.1f} g"
        cost_breakdown_data = [
            [Paragraph("Consumo Total de Filamento:", style_cell), Paragraph(f"{weight_label} (R$ {summary.get('total_material_cost', 0.0):.2f})", style_cell_right)],
            [Paragraph("Tempo Total de Máquina:", style_cell), Paragraph(f"{summary.get('total_print_time_hours', 0.0):.1f} h (R$ {summary.get('total_machine_cost', 0.0):.2f})", style_cell_right)],
            [Paragraph("Energia Elétrica Estimada:", style_cell), Paragraph(f"R$ {summary.get('total_energy_cost', 0.0):.2f}", style_cell_right)],
            [Paragraph("Depreciação de Máquina:", style_cell), Paragraph(f"R$ {summary.get('total_depreciation_cost', 0.0):.2f}", style_cell_right)],
            [Paragraph("Reserva de Manutenção:", style_cell), Paragraph(f"R$ {summary.get('total_maintenance_cost', 0.0):.2f}", style_cell_right)],
            [Paragraph("Custo Total BOM / Insumos:", style_cell), Paragraph(f"R$ {summary.get('total_bom_cost', 0.0):.2f}", style_cell_right)],
            [Paragraph("Mão de Obra (CAD + Pós):", style_cell), Paragraph(f"R$ {summary.get('total_labor_cost', 0.0):.2f}", style_cell_right)],
            [Paragraph("Custos Indiretos / Overhead:", style_cell), Paragraph(f"R$ {summary.get('overhead_cost', 0.0):.2f}", style_cell_right)],
            [Paragraph("<b>Custo Base Total:</b>", style_cell_bold), Paragraph(f"<b>R$ {summary.get('base_cost', 0.0):.2f}</b>", style_cell_right)],
            [Paragraph("Margem de Lucro Alvo:", style_cell), Paragraph(f"{summary.get('profit_margin_percent', 0.0):.1f}%", style_cell_right)],
            [Paragraph("Alíquota Impostos / Taxas:", style_cell), Paragraph(f"{summary.get('tax_rate_percent', 0.0):.1f}% (R$ {summary.get('tax_amount', 0.0):.2f})", style_cell_right)],
            [Paragraph("<b>Preço Final de Venda Sugerido:</b>", ParagraphStyle("PB", parent=style_cell_bold, textColor=ACCENT)), Paragraph(f"<b>R$ {summary.get('final_price_to_client', 0.0):.2f}</b>", ParagraphStyle("PR", parent=style_cell_right, textColor=ACCENT))],
            [Paragraph("<b>Lucro Líquido Real Estimado:</b>", ParagraphStyle("LB", parent=style_cell_bold, textColor=SUCCESS)), Paragraph(f"<b>R$ {summary.get('net_profit', 0.0):.2f} ({summary.get('effective_profit_margin_percent', 0.0):.1f}%)</b>", ParagraphStyle("LR", parent=style_cell_right, textColor=SUCCESS))],
        ]
        cost_table = Table(cost_breakdown_data, colWidths=[110 * mm, 72 * mm])
        cost_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), BG_LIGHT),
            ('BOX', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(cost_table)

    # Footer note
    story.append(Spacer(1, 6 * mm))
    notes_txt = project_data.get("notes")
    if notes_txt:
        safe_notes = html.escape(str(notes_txt)).replace("\n", "<br/>")
        notes_p = Paragraph(f"<b>Observações do Projeto:</b><br/>{safe_notes}", style_cell)
        story.append(notes_p)
        story.append(Spacer(1, 3 * mm))

    footer_time = datetime.datetime.now(datetime.timezone.utc).strftime('%d/%m/%Y %H:%M UTC')
    footer_p = Paragraph(f"Documento gerado automaticamente pelo Sistema de Gestao e Precificacao 3D em {footer_time}", style_header_sub)
    story.append(footer_p)

    doc.build(story)
    buffer.seek(0)
    return buffer
