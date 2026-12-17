import io
import json
from typing import List, Optional, Tuple

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field

from backend.config import get_gemini_model, get_server_gemini_api_key
from backend.schemas import ParsePlateImageResponse, ParsedAIPlateItem

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
MIN_IMAGE_DIMENSION = 16
Image.MAX_IMAGE_PIXELS = 40_000_000

DIRECT_MIME_BY_FORMAT = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
    "GIF": "image/gif",
}


class AIImageError(Exception):
    """Base error for AI slicer image analysis."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class AIConfigurationError(AIImageError):
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


class AIInvalidImageError(AIImageError):
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


class AIUnrelatedImageError(AIImageError):
    def __init__(self, message: str):
        super().__init__(message, status_code=422)


class AIServiceError(AIImageError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message, status_code=status_code)


class _GeminiSlicerPlate(BaseModel):
    plate_name: Optional[str] = Field(
        None,
        description="Nome da placa ou projeto se claramente visível, senão null.",
    )
    total_filament_g: Optional[float] = Field(
        None,
        description=(
            "Peso TOTAL de filamento em gramas (ex: 'Total Filament: 75.74 m 225.90g' -> 225.90). "
            "Se só houver peso único ou do modelo, informe esse valor em gramas. Nunca confunda metros (m) ou custo (Cost) com gramas."
        ),
    )
    model_filament_g: Optional[float] = Field(
        None,
        description="Peso apenas do modelo em gramas se listado separadamente (ex: 'Model Filament: 196.22g' -> 196.22).",
    )
    total_time_hours: Optional[int] = Field(
        None,
        description="Horas inteiras do tempo total de impressão (ex: 'Total time: 12h20m' -> 12; converta dias '1d 2h' para 26). 0 se houver só minutos.",
    )
    total_time_minutes: Optional[int] = Field(
        None,
        description="Minutos do tempo total de impressão (ex: 'Total time: 12h20m' -> 20; '6m19s' -> 6).",
    )
    total_time_seconds: Optional[int] = Field(
        None,
        description="Segundos adicionais se exibidos (ex: '6m19s' -> 19), senão 0.",
    )
    filament_material: Optional[str] = Field(
        None,
        description="Tipo do material se visível (ex: PLA, PETG, ABS, TPU, ASA, Resina), senão null.",
    )
    filament_name_or_profile: Optional[str] = Field(
        None,
        description="Nome, marca ou cor do filamento se visível na imagem, senão null.",
    )
    printer_name: Optional[str] = Field(
        None,
        description="Nome ou modelo da impressora 3D se visível na imagem, senão null.",
    )
    plate_quantity: Optional[int] = Field(
        None,
        description="Quantidade/cópias da placa se explicitamente visível, senão null.",
    )


class _GeminiSlicerExtraction(BaseModel):
    is_valid_slicer_image: bool = Field(
        ...,
        description=(
            "true SOMENTE se a imagem mostrar uma captura de fatiador 3D ou estimativa de impressão 3D "
            "(ex: Bambu Studio, OrcaSlicer, PrusaSlicer, Cura, Creality Print, Anycubic, Chitubox, Lychee) "
            "com dados de tempo e/ou filamento/resina. "
            "false para fotos, memes, documentos comuns, telas sem relação com impressão 3D ou imagens ilegíveis."
        ),
    )
    rejection_reason: Optional[str] = Field(
        None,
        description="Se is_valid_slicer_image for false, motivo curto e claro em português para exibir ao usuário.",
    )
    detected_slicer: Optional[str] = Field(
        None,
        description="Nome do fatiador identificado (ex: Bambu Studio, OrcaSlicer, PrusaSlicer, Cura), ou null.",
    )
    plates: List[_GeminiSlicerPlate] = Field(
        default_factory=list,
        description="Lista de placas detectadas (normalmente 1 para o painel Total estimation).",
    )


SLICER_VISION_PROMPT = """Você é um especialista em extrair dados de capturas de tela de fatiadores de impressão 3D (Bambu Studio, OrcaSlicer, PrusaSlicer, SuperSlicer, Creality Print, UltiMaker Cura, Anycubic Slicer, QIDI Studio, Chitubox, Lychee Slicer, etc.).

Analise a imagem enviada e siga estas regras estritas:

1. VALIDAÇÃO DE RELEVÂNCIA:
- Defina `is_valid_slicer_image = true` APENAS se a imagem for claramente uma tela, painel ou caixa de estimativa de impressão 3D / fatiador contendo informações como tempo de impressão e/ou consumo de filamento/resina (ex: "Total estimation", "Total Filament", "Model Filament", "Total time", "Estimated printing time", "Filament used", etc.).
- Se a imagem NÃO tiver relação com impressão 3D / fatiador (por exemplo: foto de pessoa, animal, objeto aleatório, meme, nota fiscal, conversa, código, gráfico comum, tela em branco ou texto ilegível), defina `is_valid_slicer_image = false`, deixe `plates = []`, e preencha `rejection_reason` em português explicando que a imagem não é uma captura válida de fatiador 3D.

2. EXTRAÇÃO QUANDO FOR VÁLIDA:
- Para peso de filamento (`total_filament_g`):
  - Dê prioridade ao peso TOTAL em gramas (`g`), por exemplo: em `Total Filament: 75.74 m  225.90g`, extraia `total_filament_g = 225.90`.
  - Se houver também `Model Filament: 196.22g`, guarde `196.22` em `model_filament_g`, mas mantenha `225.90` em `total_filament_g`.
  - NUNCA confunda comprimento em metros (`75.74 m`) com gramas (`225.90g`). Só converta metros para gramas (`m * 2.98`) se não existir nenhum valor em gramas (`g`) na imagem.
  - NUNCA confunda `Cost` (ex: `Cost: 4.52`) com peso ou tempo. Ignore `Cost`.
  - Se houver uma tabela com vários filamentos (AMS/multi-cor) e uma linha de total, use o total sem somar duas vezes; se não houver linha de total, some os pesos em gramas.
- Para tempo (`total_time_hours`, `total_time_minutes`, `total_time_seconds`):
  - Dê prioridade ao **Total time** / **Total estimated time** (ex: `Total time: 12h20m` -> `total_time_hours = 12`, `total_time_minutes = 20`, `total_time_seconds = 0`).
  - Use `Model printing time` apenas se `Total time` não existir.
  - Se houver dias (ex: `1d 2h 30m`), some `1 * 24 + 2 = 26` em `total_time_hours`.
- Só preencha `plate_name`, `filament_material`, `filament_name_or_profile`, `printer_name` e `plate_quantity` se estiverem visíveis na imagem; caso contrário, use `null`."""


def resolve_gemini_api_key(user_gemini_api_key: Optional[str] = None) -> str:
    """Resolves user override key first, falling back to server GEMINI_API_KEY."""
    user_key = (user_gemini_api_key or "").strip()
    if user_key:
        return user_key
    return get_server_gemini_api_key()


def validate_and_prepare_image(
    image_bytes: bytes,
    declared_content_type: Optional[str] = None,
) -> Tuple[bytes, str]:
    """Validates raw bytes are a real raster image and returns (bytes, mime_type)."""
    if not image_bytes:
        raise AIInvalidImageError("Nenhuma imagem recebida.")

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise AIInvalidImageError("A imagem excede o limite máximo de 10 MB.")

    ct = (declared_content_type or "").split(";")[0].strip().lower()
    if ct and not ct.startswith("image/") and ct != "application/octet-stream":
        raise AIInvalidImageError("Só é possível enviar ou colar arquivos de imagem (PNG, JPG, WebP).")

    try:
        with Image.open(io.BytesIO(image_bytes)) as probe:
            probe.verify()

        with Image.open(io.BytesIO(image_bytes)) as img:
            width, height = img.size
            fmt = (img.format or "").upper()
            if width < MIN_IMAGE_DIMENSION or height < MIN_IMAGE_DIMENSION:
                raise AIInvalidImageError("A imagem é muito pequena ou ilegível.")

            if fmt in DIRECT_MIME_BY_FORMAT:
                return image_bytes, DIRECT_MIME_BY_FORMAT[fmt]

            # Convert uncommon formats (e.g. BMP, TIFF) to PNG for Gemini
            buf = io.BytesIO()
            converted = img.convert("RGBA") if img.mode in ("RGBA", "LA", "PA") else img.convert("RGB")
            converted.save(buf, format="PNG")
            return buf.getvalue(), "image/png"
    except AIImageError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise AIInvalidImageError("O conteúdo colado ou enviado não é uma imagem válida.") from exc


def _call_gemini_vision(
    api_key: str,
    model_name: str,
    image_bytes: bytes,
    mime_type: str,
) -> _GeminiSlicerExtraction:
    """Invokes Google Gemini multimodal structured output."""
    from google import genai
    from google.genai import errors as genai_errors
    from google.genai import types

    client = genai.Client(api_key=api_key)
    try:
        response = client.models.generate_content(
            model=model_name,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                SLICER_VISION_PROMPT,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_GeminiSlicerExtraction,
                temperature=0.1,
            ),
        )
    except genai_errors.APIError as exc:
        code = getattr(exc, "code", None)
        msg_lower = str(getattr(exc, "message", "") or exc).lower()
        if code in (400, 401, 403) and ("api key" in msg_lower or "api_key" in msg_lower or "permission" in msg_lower or "unauthenticated" in msg_lower or code in (401, 403)):
            raise AIConfigurationError(
                "Chave da API Gemini inválida ou sem permissão. Verifique sua chave em Configurações."
            ) from exc
        if code == 429:
            raise AIServiceError(
                "Limite de uso da API Gemini atingido no momento. Tente novamente em instantes.",
                status_code=429,
            ) from exc
        raise AIServiceError(
            "Falha ao comunicar com a API do Gemini. Tente novamente em instantes.",
            status_code=502,
        ) from exc
    except Exception as exc:
        raise AIServiceError(
            f"Erro inesperado ao analisar imagem com IA: {exc}",
            status_code=502,
        ) from exc

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, _GeminiSlicerExtraction):
        return parsed
    if isinstance(parsed, dict):
        return _GeminiSlicerExtraction.model_validate(parsed)

    raw_text = (getattr(response, "text", None) or "").strip()
    if not raw_text:
        raise AIServiceError("A IA retornou uma resposta vazia. Tente novamente.", status_code=502)
    try:
        return _GeminiSlicerExtraction.model_validate(json.loads(raw_text))
    except Exception as exc:
        raise AIServiceError("Não foi possível interpretar a resposta da IA.", status_code=502) from exc


def _normalize_extraction(extraction: _GeminiSlicerExtraction) -> ParsePlateImageResponse:
    if not extraction.is_valid_slicer_image:
        reason = (extraction.rejection_reason or "").strip()
        raise AIUnrelatedImageError(
            reason or "A imagem não parece ser uma captura de estimativa do fatiador 3D."
        )

    normalized_plates: List[ParsedAIPlateItem] = []
    for raw in extraction.plates or []:
        raw_h = max(0, int(raw.total_time_hours or 0))
        raw_m = max(0, int(raw.total_time_minutes or 0))
        raw_s = max(0, int(raw.total_time_seconds or 0))

        total_minutes = (raw_h * 60) + raw_m + (round(raw_s / 60.0) if raw_s > 0 else 0)
        if total_minutes == 0 and raw_s > 0:
            total_minutes = 1

        hours = total_minutes // 60
        minutes = total_minutes % 60
        print_time_hours = round(total_minutes / 60.0, 4)

        total_g = float(raw.total_filament_g) if raw.total_filament_g is not None else 0.0
        model_g = float(raw.model_filament_g) if raw.model_filament_g is not None else None
        chosen_weight = total_g if total_g > 0 else (model_g if (model_g is not None and model_g > 0) else 0.0)
        part_weight_g = round(max(0.0, chosen_weight), 2)

        if print_time_hours <= 0 and part_weight_g <= 0:
            continue

        qty = max(1, int(raw.plate_quantity or 1))
        normalized_plates.append(
            ParsedAIPlateItem(
                name=(raw.plate_name or "").strip() or None,
                print_time_hours=print_time_hours,
                hours=hours,
                minutes=minutes,
                part_weight_g=part_weight_g,
                purge_weight_g=0.0,
                model_filament_g=round(model_g, 2) if (model_g is not None and model_g > 0) else None,
                quantity=qty,
                filament_material=(raw.filament_material or "").strip() or None,
                slicer_filament_profile=(raw.filament_name_or_profile or "").strip() or None,
                printer_name=(raw.printer_name or "").strip() or None,
            )
        )

    if not normalized_plates:
        raise AIUnrelatedImageError(
            "Não foi possível extrair tempo de impressão ou peso de filamento desta imagem. "
            "Envie uma captura legível da estimativa do fatiador."
        )

    return ParsePlateImageResponse(
        detected_slicer=(extraction.detected_slicer or "").strip() or None,
        plates=normalized_plates,
    )


def analyze_slicer_plate_image(
    image_bytes: bytes,
    declared_content_type: Optional[str] = None,
    user_gemini_api_key: Optional[str] = None,
) -> ParsePlateImageResponse:
    """Validates image bytes, calls Gemini Vision, and normalizes extracted slicer plates."""
    prepared_bytes, mime_type = validate_and_prepare_image(image_bytes, declared_content_type)

    api_key = resolve_gemini_api_key(user_gemini_api_key)
    if not api_key:
        raise AIConfigurationError(
            "Chave da API do Gemini não configurada. Configure GEMINI_API_KEY no servidor (.env) "
            "ou informe sua chave em Configurações > Inteligência Artificial."
        )

    model_name = get_gemini_model()
    extraction = _call_gemini_vision(
        api_key=api_key,
        model_name=model_name,
        image_bytes=prepared_bytes,
        mime_type=mime_type,
    )
    return _normalize_extraction(extraction)
