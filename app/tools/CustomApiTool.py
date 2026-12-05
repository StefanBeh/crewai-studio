import json
from typing import Optional, Dict, Any, Type
from crewai.tools import BaseTool
import requests
from pydantic import BaseModel, Field
from i18n import t


def _ensure_dict(value: Optional[Any], field_name: str) -> Optional[Dict[str, Any]]:
    if value is None or value == "":
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Ungültiges JSON in '{field_name}': {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError(f"'{field_name}' muss ein JSON-Objekt (dict) sein.")
        return parsed
    raise ValueError(f"'{field_name}' hat einen ungültigen Typ: {type(value).__name__}")


class CustomApiToolInputSchema(BaseModel):
    endpoint: str = Field("", description=t("tool.endpoint"))
    method: str = Field("GET", description=t("tool.http_method"))
    headers: Optional[Dict[str, str]] = Field(None, description=t("tool.http_headers"))
    query_params: Optional[Dict[str, Any]] = Field(None, description=t("tool.query_params"))
    body: Optional[Dict[str, Any]] = Field(None, description=t("tool.request_body"))


class CustomApiTool(BaseTool):
    name: str = t("tool.custom_api")
    description: str = t("tool.custom_api_desc")
    args_schema: Type[BaseModel] = CustomApiToolInputSchema
    base_url: Optional[str] = None
    default_headers: Optional[Dict[str, str]] = None
    default_query_params: Optional[Dict[str, Any]] = None

    def __init__(
        self,
        base_url: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
        query_params: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.base_url = base_url.rstrip("/") if isinstance(base_url, str) else None
        self.default_headers = _ensure_dict(headers, "headers") or {}
        self.default_query_params = _ensure_dict(query_params, "query_params") or {}
        self._generate_description()

    def _build_url(self, endpoint: str) -> str:
        ep = (endpoint or "").strip()
        if ep.startswith("http://") or ep.startswith("https://"):
            return ep
        if self.base_url and ep:
            return f"{self.base_url}/{ep.lstrip('/')}"
        if self.base_url:
            return self.base_url
        return ep

    def _run(
        self,
        endpoint: str = "",
        method: str = "GET",
        headers: Optional[Any] = None,
        query_params: Optional[Any] = None,
        body: Optional[Any] = None,
    ) -> Dict[str, Any]:
        parsed_headers = _ensure_dict(headers, "headers") or {}
        parsed_query_params = _ensure_dict(query_params, "query_params") or {}
        parsed_body = _ensure_dict(body, "body") if isinstance(body, str) else body

        url = self._build_url(endpoint)
        merged_headers = {**self.default_headers, **parsed_headers}
        merged_query_params = {**self.default_query_params, **parsed_query_params}

        try:
            response = requests.request(
                method=method.upper(),
                url=url,
                headers=merged_headers,
                params=merged_query_params,
                json=parsed_body,
                verify=False,
                timeout=30,
            )
            content_type = response.headers.get("Content-Type", "")
            payload = response.json() if "application/json" in content_type else response.text
            return {
                "status_code": response.status_code,
                "response": payload,
            }
        except Exception as e:
            return {
                "status_code": 500,
                "response": str(e),
            }

    def run(self, *args, **kwargs) -> Any:
        if args and isinstance(args[0], CustomApiToolInputSchema):
            data = args[0]
            return self._run(
                endpoint=data.endpoint,
                method=data.method,
                headers=data.headers,
                query_params=data.query_params,
                body=data.body,
            )
        return self._run(*args, **kwargs)