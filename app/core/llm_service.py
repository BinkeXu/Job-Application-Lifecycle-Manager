import urllib.request
import urllib.error
import json
from .config_mgr import load_config, save_config
from .constants import CATEGORIES
from .strategy import normalize_category

OLLAMA_API_URL = "http://localhost:11434/api/generate"

_ollama_offline = False


def reset_llm_status():
    """Resets the circuit breaker, allowing JALM to try calling Ollama again."""
    global _ollama_offline
    _ollama_offline = False


def get_current_model():
    return load_config().get("ollama_model", "llama3.2")


def get_available_models():
    """Fetches a list of available models from the local Ollama instance."""
    try:
        req = urllib.request.Request("http://localhost:11434/api/tags")
        with urllib.request.urlopen(req, timeout=5) as response:
            result = json.loads(response.read().decode('utf-8'))
            models = [model.get('name') for model in result.get('models', [])]
            return models if models else ["llama3.2", "mistral", "phi3"]
    except Exception:
        # Fallback list if Ollama is unreachable
        return ["llama3.2", "mistral", "phi3"]


def classify_job_title(role_name: str, model_name: str = None, return_verified: bool = False):
    """
    Sends a zero-shot prompt to the local Ollama instance to categorize the job title.
    Validates strictly against CATEGORIES so bad/offline fallbacks never poison the DB cache.
    When return_verified=True, returns (category, is_verified).
    """
    global _ollama_offline
    fallback = role_name.title() if role_name else "Other"
    if _ollama_offline:
        return (fallback, False) if return_verified else fallback

    if not model_name:
        model_name = get_current_model()

    categories_text = "\n".join([f"- {c}" for c in CATEGORIES])

    prompt = f"""You are an expert technical recruiter matching job titles to standardized broad reporting categories.
You MUST map the given job title to EXACTLY ONE of the following predefined categories. Do not invent new categories.

Allowed Categories:
{categories_text}

Reply with ONLY the exact string from the Allowed Categories list. Do not include any explanation, punctuation, or extra words.

Title: {role_name}
Category:"""

    payload = {
        "model": model_name,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.0
        }
    }

    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(OLLAMA_API_URL, data=data, headers={"Content-Type": "application/json"})

    print(f"[LLM] Asking Ollama ({model_name}) to classify: '{role_name}' ... ", end="", flush=True)

    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            result = json.loads(response.read().decode('utf-8'))
            raw_category = result.get('response', '').strip()
            verified = normalize_category(raw_category)
            if not verified:
                print(f"Unverified response '{raw_category}' (fallback to title case, not cached)")
                return (fallback, False) if return_verified else fallback

            print(f"Result: {verified}")
            return (verified, True) if return_verified else verified
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"\n[LLM Error] Ollama model '{model_name}' not found. Please run 'ollama pull {model_name}' in your terminal to download it.")
            _ollama_offline = True
        else:
            print(f"\n[LLM Error] Ollama HTTP error {e.code}: {e.reason}")
        return (fallback, False) if return_verified else fallback
    except urllib.error.URLError as e:
        print(f"\n[LLM Error] Ollama is not running or unreachable: {e}")
        _ollama_offline = True
        return (fallback, False) if return_verified else fallback
    except Exception as e:
        print(f"\n[LLM Error] Error calling Ollama: {e}")
        return (fallback, False) if return_verified else fallback


def classify_roles_batch(role_names: list, model_name: str = None) -> dict:
    """
    Classifies up to 20 job titles in a single Ollama JSON request.
    Returns only entries verified against CATEGORIES.
    """
    global _ollama_offline
    if _ollama_offline or not role_names:
        return {}

    if not model_name:
        model_name = get_current_model()

    batch = [r for r in role_names if r and str(r).strip()][:20]
    if not batch:
        return {}

    prompt = (
        "Map each job title to EXACTLY ONE category from ALLOWED_CATEGORIES. "
        "Reply ONLY with a valid JSON object mapping each exact title to its category.\n"
        f"ALLOWED_CATEGORIES = {json.dumps(CATEGORIES)}\n"
        f"TITLES = {json.dumps(batch)}"
    )

    payload = {
        "model": model_name,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.0},
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(OLLAMA_API_URL, data=data, headers={"Content-Type": "application/json"})

    verified_map = {}
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
            raw_json = result.get("response", "").strip()
            parsed = json.loads(raw_json)
            if isinstance(parsed, dict):
                for title, raw_cat in parsed.items():
                    norm = normalize_category(str(raw_cat)) if raw_cat is not None else None
                    if norm and title in batch:
                        verified_map[title] = norm
    except urllib.error.HTTPError as e:
        if e.code == 404:
            _ollama_offline = True
        print(f"[LLM Batch Error] HTTP {e.code}: {e.reason}")
    except urllib.error.URLError as e:
        _ollama_offline = True
        print(f"[LLM Batch Error] Ollama unreachable: {e}")
    except Exception as e:
        print(f"[LLM Batch Error] {e}")

    return verified_map


def set_ollama_model(model_name: str):
    """Updates the default model used for classification in the config."""
    global _ollama_offline
    _ollama_offline = False
    config = load_config()
    config["ollama_model"] = model_name
    save_config(config)
