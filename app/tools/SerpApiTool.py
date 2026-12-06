import ast
import json
import os
from typing import Any, Dict, Optional, Type, Union
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pydantic import BaseModel, Field

try:
    from crewai.tools import BaseTool as _CrewBaseTool
except ImportError:
    try:
        from crewai_tools import BaseTool as _CrewBaseTool
    except ImportError:
        _CrewBaseTool = None


def _parse_optional_mapping(raw: Optional[Union[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """Wandelt JSON- oder Python-Dict-Strings sicher in ein Dict um."""
    if not raw:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            try:
                parsed = ast.literal_eval(text)
            except (SyntaxError, ValueError) as exc:
                raise ValueError(
                    "extra_params muss ein gültiges JSON-Objekt oder Python-Dictionary sein."
                ) from exc
        if not isinstance(parsed, dict):
            raise ValueError("extra_params muss ein Dictionary/Objekt sein.")
        return parsed
    raise ValueError("extra_params hat einen ungültigen Typ.")


class SerpApiToolInput(BaseModel):
    q: str = Field(..., description="Suchanfrage / Query-String für die gewählte SerpApi-Engine")
    engine: str = Field(
        default="google",
        description="SerpApi-Engine, z. B. 'google', 'google_jobs', 'google_news', 'google_scholar'",
    )
    location: Optional[str] = Field(default=None, description="Optionaler Ort / Standort")
    hl: Optional[str] = Field(default=None, description="Optionaler Sprachcode (z. B. 'de', 'en')")
    gl: Optional[str] = Field(default=None, description="Optionaler Ländercode (z. B. 'de', 'us')")
    extra_params: Optional[Union[str, Dict[str, Any]]] = Field(
        default=None,
        description="Optionale zusätzliche Query-Parameter als JSON-String oder Dict (z. B. '{\"tbm\": \"nws\"}')",
    )
    max_chars: int = Field(
        default=12000,
        ge=500,
        le=100000,
        description="Maximale Zeichenlänge der zurückgegebenen JSON-Antwort",
    )


def _execute_serpapi_request(
    api_key: Optional[str],
    default_engine: str,
    default_location: Optional[str],
    default_hl: Optional[str],
    default_gl: Optional[str],
    default_extra_params: Optional[Union[str, Dict[str, Any]]],
    q: str,
    engine: Optional[str] = None,
    location: Optional[str] = None,
    hl: Optional[str] = None,
    gl: Optional[str] = None,
    extra_params: Optional[Union[str, Dict[str, Any]]] = None,
    max_chars: int = 12000,
) -> str:
    resolved_key = (api_key or os.getenv("SERPAPI_API_KEY") or "").strip()
    if not resolved_key:
        raise ValueError("Kein SERPAPI_API_KEY gesetzt (weder im Tool noch als Umgebungsvariable).")

    params: Dict[str, Any] = _parse_optional_mapping(default_extra_params)
    params.update(_parse_optional_mapping(extra_params))

    effective_engine = (engine or default_engine or "google").strip()
    effective_location = location if location is not None else default_location
    effective_hl = hl if hl is not None else default_hl
    effective_gl = gl if gl is not None else default_gl

    params["api_key"] = resolved_key
    params["engine"] = effective_engine
    params["q"] = q.strip()

    if effective_location:
        params["location"] = effective_location
    if effective_hl:
        params["hl"] = effective_hl
    if effective_gl:
        params["gl"] = effective_gl

    # None-Werte entfernen, damit keine leeren Parameter gesendet werden
    cleaned_params = {k: v for k, v in params.items() if v is not None}

    url = f"https://serpapi.com/search.json?{urlencode(cleaned_params)}"
    req = Request(url, headers={"User-Agent": "CrewAI-Studio-Universal-SerpApiTool/1.0"})

    try:
        with urlopen(req, timeout=25) as resp:
            raw_body = resp.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        raise RuntimeError(f"SerpApi HTTP-Fehler {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"SerpApi Netzwerkfehler: {exc.reason}") from exc

    try:
        parsed_json = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Ungültige JSON-Antwort von SerpApi: {raw_body[:500]}") from exc

    if isinstance(parsed_json, dict) and "error" in parsed_json:
        raise RuntimeError(f"SerpApi Fehler: {parsed_json['error']}")

    formatted = json.dumps(parsed_json, ensure_ascii=False, indent=2)
    if len(formatted) > max_chars:
        return formatted[:max_chars] + "\n... [gekürzt wegen max_chars]"
    return formatted


if _CrewBaseTool is not None:
    class SerpApiTool(_CrewBaseTool):
        name: str = "SerpApi Universal Search Tool"
        description: str = (
            "Universelles Such-Tool für SerpApi. Unterstützt beliebige Engines (z. B. 'google', "
            "'google_jobs', 'google_news') sowie q, location, hl, gl und beliebige extra_params."
        )
        args_schema: Type[BaseModel] = SerpApiToolInput

        api_key: Optional[str] = None
        default_engine: str = "google"
        default_location: Optional[str] = None
        default_hl: Optional[str] = None
        default_gl: Optional[str] = None
        default_extra_params: Optional[Union[str, Dict[str, Any]]] = None

        def _run(
            self,
            q: str,
            engine: Optional[str] = None,
            location: Optional[str] = None,
            hl: Optional[str] = None,
            gl: Optional[str] = None,
            extra_params: Optional[Union[str, Dict[str, Any]]] = None,
            max_chars: int = 12000,
        ) -> str:
            return _execute_serpapi_request(
                api_key=self.api_key,
                default_engine=self.default_engine,
                default_location=self.default_location,
                default_hl=self.default_hl,
                default_gl=self.default_gl,
                default_extra_params=self.default_extra_params,
                q=q,
                engine=engine,
                location=location,
                hl=hl,
                gl=gl,
                extra_params=extra_params,
                max_chars=max_chars,
            )
else:
    class SerpApiTool:
        def __init__(
            self,
            api_key: Optional[str] = None,
            default_engine: str = "google",
            default_location: Optional[str] = None,
            default_hl: Optional[str] = None,
            default_gl: Optional[str] = None,
            default_extra_params: Optional[Union[str, Dict[str, Any]]] = None,
        ):
            self.api_key = api_key
            self.default_engine = default_engine
            self.default_location = default_location
            self.default_hl = default_hl
            self.default_gl = default_gl
            self.default_extra_params = default_extra_params

        def run(self, q: str, **kwargs: Any) -> str:
            return _execute_serpapi_request(
                api_key=self.api_key,
                default_engine=self.default_engine,
                default_location=self.default_location,
                default_hl=self.default_hl,
                default_gl=self.default_gl,
                default_extra_params=self.default_extra_params,
                q=q,
                **kwargs,
            )