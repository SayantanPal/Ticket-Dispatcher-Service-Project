import os
from typing import Optional, Dict, Any
import httpx


DEFAULT_BASE_URL = "http://localhost:8000/api"


def get_api_base_url() -> str:
    """
    Retrieve API base URL from the environment, with a sensible default.
    """
    return os.environ.get("API_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def get_auth_headers() -> Dict[str, str]:
    """
    Build Authorization headers if API_TOKEN is provided.
    """
    token = os.environ.get("API_TOKEN")
    headers: Dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def build_client(timeout: Optional[float] = 10.0) -> httpx.AsyncClient:
    """
    Create a configured httpx AsyncClient pointing to the REST API.
    """
    base_url = get_api_base_url()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        **get_auth_headers(),
    }
    return httpx.AsyncClient(base_url=base_url, headers=headers, timeout=timeout)


async def api_get(client: httpx.AsyncClient, path: str, params: Optional[Dict[str, Any]] = None) -> httpx.Response:
    """
    Perform a GET request against the API.
    """
    return await client.get(path, params=params or {})


async def api_post(client: httpx.AsyncClient, path: str, json: Optional[Dict[str, Any]] = None) -> httpx.Response:
    """
    Perform a POST request against the API.
    """
    return await client.post(path, json=json or {})


def envelope_success(data: Any, sources: Optional[list] = None, meta_extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Standard response envelope for successes.
    """
    from datetime import datetime
    return {
        "success": True,
        "data": data,
        "error": None,
        "meta": {
            "version": "1.0",
            "correlation_id": "",
            "request_id": "",
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "sources": sources or [],
            **(meta_extra or {}),
        },
    }


def envelope_error(code: str, message: str, violations: Optional[list] = None, sources: Optional[list] = None, hint: Optional[str] = None) -> Dict[str, Any]:
    """
    Standard response envelope for errors.
    """
    from datetime import datetime
    return {
        "success": False,
        "data": None,
        "error": {
            "code": code,
            "message": message,
            "violations": violations or [],
            "retryable": False,
            "hint": hint or "",
        },
        "meta": {
            "version": "1.0",
            "correlation_id": "",
            "request_id": "",
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "sources": sources or [],
        },
    }
