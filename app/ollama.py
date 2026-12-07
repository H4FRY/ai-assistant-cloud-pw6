import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
MOCK = os.getenv("OLLAMA_MOCK", "false").lower() == "true"
TIMEOUT = 90


class GenerationError(Exception):
    pass


def generate(message: str) -> str:
    if MOCK:
        return f"Local backup exercise response: {message}"
    request = Request(
        f"{OLLAMA_URL}/api/generate",
        data=json.dumps(
            {
                "model": MODEL,
                "prompt": message,
                "stream": False,
                "options": {"num_predict": 256},
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            result = json.load(response)
    except (URLError, OSError, ValueError) as exc:
        raise GenerationError("Ollama request failed") from exc
    if isinstance(result, dict) and result.get("done") is True:
        answer = result.get("response")
        if isinstance(answer, str) and answer.strip():
            return answer.strip()
    raise GenerationError("Ollama returned an incomplete or empty response")
