"""Recognize explicit local-server model availability errors."""
import json
import re
class NoModelLoaded(RuntimeError):
    pass
def check_model_error(value):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if re.search(r"\bno models? (?:is |are )?(?:currently )?loaded\b", text, re.I):
        raise NoModelLoaded('No model loaded')
def check_response(response):
    if response.status_code >= 400:
        check_model_error(response.text)
    response.raise_for_status()
