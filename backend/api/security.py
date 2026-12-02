"""Authentication and a process-local budget for expensive agent requests."""

import hmac
import os
import threading
import time
from collections import deque

from fastapi import Header, HTTPException

_requests: deque[float] = deque()
_lock = threading.Lock()
_limit = 10


def require_agent_access(x_internal_api_key: str | None = Header(default=None)) -> None:
    expected = os.getenv("DEEPCLIMATE_INTERNAL_API_KEY", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="El acceso al agente no está configurado.")
    if not x_internal_api_key or not hmac.compare_digest(x_internal_api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Credenciales internas inválidas.")
    now = time.monotonic()
    with _lock:
        while _requests and now - _requests[0] >= 60:
            _requests.popleft()
        if len(_requests) >= _limit:
            raise HTTPException(status_code=429, detail="Límite de consultas al agente alcanzado.", headers={"Retry-After": "60"})
        _requests.append(now)
