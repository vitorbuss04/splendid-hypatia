import base64
import datetime
import re
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator

_PROFILE_PHOTO_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,([A-Za-z0-9+/=]+)$", re.IGNORECASE)
_MAX_PROFILE_PHOTO_CHARS = 700_000


def _validate_profile_photo_data_url(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > _MAX_PROFILE_PHOTO_CHARS:
        raise ValueError("A imagem selecionada excede o limite de tamanho permitido.")
    match = _PROFILE_PHOTO_RE.match(cleaned)
    if not match:
        raise ValueError("Formato de imagem inválido. Envie PNG, JPG, WebP ou GIF.")
    fmt = match.group(1).lower()
    b64_data = match.group(2)
    try:
        raw = base64.b64decode(b64_data, validate=True)
    except Exception as exc:
        raise ValueError("Dados da imagem em base64 inválidos.") from exc
    if not raw:
        raise ValueError("Imagem vazia.")
    valid_header = (
        (fmt == "png" and raw.startswith(b"\x89PNG\r\n\x1a\n"))
        or (fmt in ("jpeg", "jpg") and raw.startswith(b"\xff\xd8\xff"))
        or (fmt == "gif" and raw.startswith((b"GIF87a", b"GIF89a")))
        or (fmt == "webp" and len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
    )
    if not valid_header:
        raise ValueError("O conteúdo do arquivo não corresponde ao formato de imagem declarado.")
    return cleaned

# ----------------- Auth & User Schemas -----------------

class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    full_name: Optional[str] = None
    company_name: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserPreferencesUpdate(BaseModel):
    full_name: Optional[str] = None
    company_name: Optional[str] = None
    phone: Optional[str] = None
    pix_key: Optional[str] = None
    default_energy_rate: Optional[float] = Field(None, ge=0)
    default_failure_rate: Optional[float] = Field(None, ge=0)
    default_profit_margin: Optional[float] = Field(None, ge=0)
    default_tax_rate: Optional[float] = Field(None, ge=0, le=99.0)
    default_cad_rate: Optional[float] = Field(None, ge=0)
    default_post_rate: Optional[float] = Field(None, ge=0)
    default_payment_terms: Optional[str] = None
    default_warranty_terms: Optional[str] = None
    theme_mode: Optional[Literal["system", "light", "dark"]] = None
    theme_seed_color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    profile_photo: Optional[str] = None
    pdf_show_item_prices: Optional[bool] = None
    pdf_show_material: Optional[bool] = None
    pdf_show_print_time: Optional[bool] = None
    pdf_bom_display: Optional[Literal["hidden", "included", "priced"]] = None
    pdf_labor_display: Optional[Literal["hidden", "included", "priced"]] = None
    gemini_api_key: Optional[str] = Field(None, max_length=500)

    @field_validator("profile_photo")
    @classmethod
    def check_profile_photo(cls, v: Optional[str]) -> Optional[str]:
        return _validate_profile_photo_data_url(v)

class UserResponse(BaseModel):
    id: int
    email: str
    full_name: Optional[str] = None
    company_name: Optional[str] = None
    phone: Optional[str] = None
    pix_key: Optional[str] = None
    default_energy_rate: float
    default_failure_rate: float
    default_profit_margin: float
    default_tax_rate: float
    default_cad_rate: float
    default_post_rate: float
    default_payment_terms: Optional[str] = None
    default_warranty_terms: Optional[str] = None
    theme_mode: Optional[str] = "system"
    theme_seed_color: Optional[str] = "#2563EB"
    profile_photo: Optional[str] = None
    pdf_show_item_prices: bool = False
    pdf_show_material: bool = False
    pdf_show_print_time: bool = False
    pdf_bom_display: Literal["hidden", "included", "priced"] = "hidden"
    pdf_labor_display: Literal["hidden", "included", "priced"] = "hidden"
    has_gemini_api_key: bool = False
    gemini_api_key_masked: Optional[str] = None
    server_gemini_configured: bool = False
    ai_available: bool = False
    created_at: Optional[datetime.datetime] = None
    created_at: Optional[datetime.datetime] = None

    model_config = ConfigDict(from_attributes=True)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# ----------------- Printer Schemas -----------------

class PrinterBase(BaseModel):
    name: str
    model: Optional[str] = None
    acquisition_cost: float = Field(0.0, ge=0)
    lifespan_hours: float = Field(5000.0, gt=0)
    avg_power_watts: float = Field(150.0, ge=0)
    maintenance_cost_per_hour: float = Field(1.0, ge=0)
    energy_rate_kwh: float = Field(0.85, ge=0)
    is_active: bool = True
    notes: Optional[str] = None

class PrinterCreate(PrinterBase):
    pass

class PrinterUpdate(BaseModel):
    name: Optional[str] = None
    model: Optional[str] = None
    acquisition_cost: Optional[float] = Field(None, ge=0)
    lifespan_hours: Optional[float] = Field(None, gt=0)
    avg_power_watts: Optional[float] = Field(None, ge=0)
    maintenance_cost_per_hour: Optional[float] = Field(None, ge=0)
    energy_rate_kwh: Optional[float] = Field(None, ge=0)
    is_active: Optional[bool] = None
    notes: Optional[str] = None

class PrinterResponse(PrinterBase):
    id: int
    user_id: int
    created_at: Optional[datetime.datetime] = None
    machine_hourly_rate: float = 0.0
    rates_breakdown: Optional[Dict[str, float]] = None

    model_config = ConfigDict(from_attributes=True)


# ----------------- Filament Schemas -----------------

class FilamentBase(BaseModel):
    name: str
    brand: Optional[str] = None
    material: str = "PLA"
    color: Optional[str] = None
    color_hex: Optional[str] = "#10b981"
    spool_weight_g: float = Field(1000.0, gt=0)
    spool_price: float = Field(90.0, ge=0)
    density_g_cm3: float = Field(1.24, gt=0)
    is_active: bool = True
    notes: Optional[str] = None

class FilamentCreate(FilamentBase):
    pass

class FilamentUpdate(BaseModel):
    name: Optional[str] = None
    brand: Optional[str] = None
    material: Optional[str] = None
    color: Optional[str] = None
    color_hex: Optional[str] = None
    spool_weight_g: Optional[float] = Field(None, gt=0)
    spool_price: Optional[float] = Field(None, ge=0)
    density_g_cm3: Optional[float] = Field(None, gt=0)
    is_active: Optional[bool] = None
    notes: Optional[str] = None

class FilamentDuplicate(BaseModel):
    color: Optional[str] = None
    color_hex: Optional[str] = None

class FilamentResponse(FilamentBase):
    id: int
    user_id: int
    created_at: Optional[datetime.datetime] = None
    cost_per_gram: float = 0.0

    model_config = ConfigDict(from_attributes=True)


# ----------------- Plate Schemas -----------------

class PlateBase(BaseModel):
    id: Optional[int] = None
    name: str = "Placa 1"
    printer_id: Optional[int] = None
    filament_id: Optional[int] = None
    custom_printer_hourly_rate: Optional[float] = None
    custom_filament_cost_per_g: Optional[float] = None
    print_time_hours: float = Field(0.0, ge=0)
    part_weight_g: float = Field(0.0, ge=0)
    purge_weight_g: float = Field(0.0, ge=0)
    failure_margin_percent: float = Field(10.0, ge=0)
    quantity: int = Field(1, ge=1)
    parts_per_plate: Optional[int] = Field(1, ge=1)
    slicer_filament_profile: Optional[str] = None
    notes: Optional[str] = None

class PlateCreate(PlateBase):
    pass

class PlateUpdate(BaseModel):
    id: Optional[int] = None
    name: Optional[str] = None
    printer_id: Optional[int] = None
    filament_id: Optional[int] = None
    custom_printer_hourly_rate: Optional[float] = None
    custom_filament_cost_per_g: Optional[float] = None
    print_time_hours: Optional[float] = Field(None, ge=0)
    part_weight_g: Optional[float] = Field(None, ge=0)
    purge_weight_g: Optional[float] = Field(None, ge=0)
    failure_margin_percent: Optional[float] = Field(None, ge=0)
    quantity: Optional[int] = Field(None, ge=1)
    parts_per_plate: Optional[int] = Field(None, ge=1)
    slicer_filament_profile: Optional[str] = None
    notes: Optional[str] = None

class PlateResponse(PlateBase):
    id: int
    project_id: int
    cost_breakdown: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


# ----------------- BOM Items Schemas -----------------

class BOMItemBase(BaseModel):
    id: Optional[int] = None
    name: str
    category: str = "Fixadores"
    quantity: int = Field(1, ge=1)
    unit_cost: float = Field(0.0, ge=0)
    notes: Optional[str] = None

class BOMItemCreate(BOMItemBase):
    pass

class BOMItemUpdate(BaseModel):
    id: Optional[int] = None
    name: Optional[str] = None
    category: Optional[str] = None
    quantity: Optional[int] = Field(None, ge=1)
    unit_cost: Optional[float] = Field(None, ge=0)
    notes: Optional[str] = None

class BOMItemResponse(BOMItemBase):
    id: int
    project_id: int
    subtotal: float = 0.0

    model_config = ConfigDict(from_attributes=True)


# ----------------- Plate Failure Log Schemas -----------------

class PlateFailureLogBase(BaseModel):
    id: Optional[int] = None
    plate_id: Optional[int] = None
    plate_idx: Optional[int] = None
    lost_time_hours: float = Field(0.0, ge=0)
    lost_filament_weight_g: float = Field(0.0, ge=0)
    reason: str = "other"  # warping, nozzle_clog, filament_runout, layer_shift, spaghetti, power_loss, slicing_error, other
    reason_notes: Optional[str] = None
    reprinted: bool = True
    charged_to_client: bool = False

class PlateFailureLogCreate(PlateFailureLogBase):
    pass

class PlateFailureLogResponse(PlateFailureLogBase):
    id: int
    project_id: int
    calculated_material_cost: float = 0.0
    calculated_machine_cost: float = 0.0
    calculated_cost: float = 0.0
    created_at: Optional[datetime.datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ----------------- Project Schemas -----------------

class ProjectBase(BaseModel):
    name: str
    client_name: Optional[str] = None
    client_email: Optional[str] = None
    client_phone: Optional[str] = None
    status: str = "draft"
    cad_hours: float = Field(0.0, ge=0)
    cad_hourly_rate: float = Field(0.0, ge=0)
    post_process_hours: float = Field(0.0, ge=0)
    post_process_hourly_rate: float = Field(0.0, ge=0)
    overhead_cost: float = Field(0.0, ge=0)
    pricing_mode: Literal["margin", "fixed_price"] = "margin"
    fixed_selling_price: Optional[float] = Field(None, ge=0)
    profit_margin_percent: float = Field(30.0, ge=0)
    tax_rate_percent: float = Field(6.0, ge=0, le=99.0)
    discount_percent: float = Field(0.0, ge=0, le=100.0)
    shipping_cost: float = Field(0.0, ge=0)
    delivery_days: Optional[int] = Field(3, ge=0)
    payment_terms: Optional[str] = None
    warranty_terms: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("pricing_mode", mode="before")
    @classmethod
    def normalize_pricing_mode(cls, v: Any) -> str:
        if v is None or str(v).strip() == "":
            return "margin"
        return str(v).strip().lower()

class ProjectCreate(ProjectBase):
    plates: Optional[List[PlateCreate]] = None
    bom_items: Optional[List[BOMItemCreate]] = None
    failure_logs: Optional[List[PlateFailureLogCreate]] = None

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    client_name: Optional[str] = None
    client_email: Optional[str] = None
    client_phone: Optional[str] = None
    status: Optional[str] = None
    cad_hours: Optional[float] = Field(None, ge=0)
    cad_hourly_rate: Optional[float] = Field(None, ge=0)
    post_process_hours: Optional[float] = Field(None, ge=0)
    post_process_hourly_rate: Optional[float] = Field(None, ge=0)
    overhead_cost: Optional[float] = Field(None, ge=0)
    pricing_mode: Optional[Literal["margin", "fixed_price"]] = None
    fixed_selling_price: Optional[float] = Field(None, ge=0)
    profit_margin_percent: Optional[float] = Field(None, ge=0)
    tax_rate_percent: Optional[float] = Field(None, ge=0, le=99.0)
    discount_percent: Optional[float] = Field(None, ge=0, le=100.0)
    shipping_cost: Optional[float] = Field(None, ge=0)
    delivery_days: Optional[int] = Field(None, ge=0)
    payment_terms: Optional[str] = None
    warranty_terms: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("pricing_mode", mode="before")
    @classmethod
    def normalize_pricing_mode(cls, v: Any) -> Optional[str]:
        if v is None or str(v).strip() == "":
            return None
        return str(v).strip().lower()
    plates: Optional[List[PlateCreate]] = None
    bom_items: Optional[List[BOMItemCreate]] = None
    failure_logs: Optional[List[PlateFailureLogCreate]] = None

class ProjectListItem(BaseModel):
    id: int
    name: str
    client_name: Optional[str] = None
    status: str
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None
    plates_count: int = 0
    total_time_hours: float = 0.0
    total_filament_weight_g: float = 0.0
    base_cost: float = 0.0
    final_price_to_client: float = 0.0

class ProjectResponse(ProjectBase):
    id: int
    user_id: int
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None
    plates: List[PlateResponse] = []
    bom_items: List[BOMItemResponse] = []
    failure_logs: List[PlateFailureLogResponse] = []
    summary: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


# ----------------- Dashboard Analytics Schemas -----------------

class MonthlyTimelineItem(BaseModel):
    month_key: str
    month_label: str
    revenue: float = 0.0
    base_cost: float = 0.0
    net_profit: float = 0.0
    print_hours: float = 0.0
    projects_count: int = 0

class TopProjectItem(BaseModel):
    id: int
    name: str
    client_name: Optional[str] = None
    status: str
    final_price: float = 0.0
    net_profit: float = 0.0
    print_hours: float = 0.0

class CostBreakdownTotals(BaseModel):
    material_cost: float = 0.0
    machine_energy_cost: float = 0.0
    labor_cost: float = 0.0
    bom_cost: float = 0.0
    overhead_cost: float = 0.0
    net_profit: float = 0.0

class DashboardStatsResponse(BaseModel):
    total_projects: int = 0
    active_quotes: int = 0
    total_printers: int = 0
    total_filaments: int = 0
    total_revenue_approved: float = 0.0
    pipeline_revenue: float = 0.0
    total_net_profit: float = 0.0
    total_print_hours: float = 0.0
    total_filament_kg: float = 0.0
    avg_profit_margin_percent: float = 0.0
    status_counts: Dict[str, int] = {}
    status_values: Dict[str, float] = {}
    monthly_timeline: List[MonthlyTimelineItem] = []
    cost_breakdown: CostBreakdownTotals = CostBreakdownTotals()
    top_projects: List[TopProjectItem] = []
    total_scrap_cost: float = 0.0
    total_scrap_filament_g: float = 0.0
    scrap_rate_percent: float = 0.0


# ----------------- BI & Detailed Reports Schemas -----------------

class ReportPeriodInfo(BaseModel):
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    preset: Optional[str] = None
    date_field: str = "created_at"

class ReportFinancialSummary(BaseModel):
    total_projects: int = 0
    approved_projects_count: int = 0
    revenue_approved: float = 0.0
    pipeline_revenue: float = 0.0
    total_revenue: float = 0.0
    material_cost: float = 0.0
    machine_cost: float = 0.0
    energy_cost: float = 0.0
    labor_cost: float = 0.0
    bom_cost: float = 0.0
    overhead_cost: float = 0.0
    total_base_cost: float = 0.0
    net_profit: float = 0.0
    avg_profit_margin_percent: float = 0.0
    total_tax: float = 0.0
    total_discount: float = 0.0
    total_shipping: float = 0.0
    avg_ticket: float = 0.0

class ReportPrinterUsageItem(BaseModel):
    printer_id: Optional[int] = None
    name: str
    model: Optional[str] = None
    print_hours: float = 0.0
    plates_count: int = 0
    energy_cost: float = 0.0
    depreciation_cost: float = 0.0
    maintenance_cost: float = 0.0
    total_cost: float = 0.0
    utilization_percent: float = 0.0

class ReportMaterialUsageItem(BaseModel):
    material: str = "PLA"
    filament_id: Optional[int] = None
    filament_name: str
    brand: Optional[str] = None
    color: Optional[str] = None
    color_hex: Optional[str] = "#10b981"
    weight_g: float = 0.0
    weight_kg: float = 0.0
    spools_consumed: float = 0.0
    cost: float = 0.0
    percentage: float = 0.0

class ReportFailureItem(BaseModel):
    reason: str
    reason_label: str
    count: int = 0
    lost_weight_g: float = 0.0
    lost_time_hours: float = 0.0
    total_cost: float = 0.0
    percentage: float = 0.0

class ReportFailureSummary(BaseModel):
    total_scrap_cost: float = 0.0
    total_lost_weight_g: float = 0.0
    total_lost_hours: float = 0.0
    total_failures_count: int = 0
    scrap_rate_percent: float = 0.0
    reasons: List[ReportFailureItem] = []

class ReportClientItem(BaseModel):
    client_name: str
    client_email: Optional[str] = None
    client_phone: Optional[str] = None
    projects_count: int = 0
    approved_projects_count: int = 0
    approved_revenue: float = 0.0
    total_revenue: float = 0.0
    net_profit: float = 0.0
    total_hours: float = 0.0

class ReportDetailedResponse(BaseModel):
    period: ReportPeriodInfo
    financial: ReportFinancialSummary
    printers: List[ReportPrinterUsageItem] = []
    materials: List[ReportMaterialUsageItem] = []
    failures: ReportFailureSummary = ReportFailureSummary()
    clients: List[ReportClientItem] = []
    projects: List[ProjectListItem] = []


# ----------------- AI Slicer Image Parsing Schemas -----------------

class ParsedAIPlateItem(BaseModel):
    name: Optional[str] = None
    print_time_hours: float = 0.0
    hours: int = 0
    minutes: int = 0
    part_weight_g: float = 0.0
    purge_weight_g: float = 0.0
    model_filament_g: Optional[float] = None
    quantity: int = 1
    filament_material: Optional[str] = None
    slicer_filament_profile: Optional[str] = None
    printer_name: Optional[str] = None


class ParsePlateImageResponse(BaseModel):
    detected_slicer: Optional[str] = None
    plates: List[ParsedAIPlateItem] = []


class AIStatusResponse(BaseModel):
    ai_available: bool
    has_user_key: bool
    server_gemini_configured: bool
    gemini_api_key_masked: Optional[str] = None
    model: str

