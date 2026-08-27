from __future__ import annotations

import asyncio

import pytest

from backend.api.routes import scripting
from backend.core.models import PythonExecuteRequest


@pytest.mark.parametrize(
    "code",
    [
        "print('hello')\nresult = 42",
        "import os\nresult = os.environ",
        "while True:\n    pass",
        "result = ().__class__.__base__.__subclasses__()",
    ],
)
def test_execute_python_is_permanently_disabled(code: str) -> None:
    payload = PythonExecuteRequest(code=code, timeout_seconds=1)
    with pytest.raises(Exception) as excinfo:
        asyncio.run(scripting.execute_python(payload))
    assert getattr(excinfo.value, "status_code", None) == 404
    assert "OpenScript" in str(getattr(excinfo.value, "detail", ""))
