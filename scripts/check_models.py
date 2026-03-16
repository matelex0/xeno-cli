import os
import sys
import json
from typing import Dict, List, Tuple

repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, repo_root)

from coding_cli.ai_handler import AIHandler


def load_config(path: str) -> Dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(path: str, config: Dict) -> bool:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        return True
    except Exception:
        return False


def categorize_failure(reason: str) -> str:
    r = (reason or "").lower()
    if "queue full" in r or "rate" in r or "429" in r:
        return "rate_limit"
    if "model not found" in r or "legacy api" in r or "not found in any provider" in r:
        return "deprecated"
    if "missing key" in r or "api key" in r or "yupp_api_key" in r:
        return "missing_key"
    return "other"


def check_models(handler: AIHandler) -> Tuple[List[str], List[Tuple[str, str]], Dict[str, List[str]]]:
    working = []
    failed = []
    buckets = {"rate_limit": [], "deprecated": [], "missing_key": [], "other": []}
    deprecated = set(handler.config.get("deprecated_models", []))
    for model_key in handler.list_models_all():
        if model_key in deprecated:
            buckets["deprecated"].append(model_key)
            continue
        provider = handler.required_key_for(model_key)
        if provider and not handler.has_api_key(provider):
            reason = "missing key"
            failed.append((model_key, reason))
            buckets["missing_key"].append(model_key)
            continue
        ok, err = handler.check_model(model_key)
        if ok:
            working.append(model_key)
        else:
            reason = err or "failed"
            failed.append((model_key, reason))
            buckets[categorize_failure(reason)].append(model_key)
    return working, failed, buckets


def main():
    handler = AIHandler()
    config = handler.config
    working, failed, buckets = check_models(handler)
    config["working_models"] = working
    config["deprecated_models"] = sorted(list(set(buckets["deprecated"] + buckets["rate_limit"])))
    config["missing_key_models"] = sorted(buckets["missing_key"])
    if save_config(handler.config_path, config):
        print(f"Saved working_models: {len(working)} ok, {len(failed)} failed")
    else:
        print("Failed to save config")
    if failed:
        print("Failed models:")
        for name, reason in failed:
            print(f"- {name}: {reason}")
    if buckets["missing_key"]:
        print("Models requiring API keys:")
        for name in buckets["missing_key"]:
            print(f"- {name}")


if __name__ == "__main__":
    main()
