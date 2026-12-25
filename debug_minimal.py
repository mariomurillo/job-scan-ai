#!/usr/bin/env python3

import os
import sys
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

# Cargar vars de entorno del .env
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    with open(env_path) as f:
        for line in f:
            if line.startswith("RESUMATCH_OPENROUTER_API_KEY="):
                os.environ["RESUMATCH_OPENROUTER_API_KEY"] = line.split("=", 1)[1].strip()

from app.llm.openai_compat import OpenAICompatExtractor
from app.llm.registry import ProviderInfo

API_KEY = os.getenv("RESUMATCH_OPENROUTER_API_KEY", "").strip()
MODEL = "mistralai/mistral-5-flash"
BASE_URL = "https://openrouter.ai/api/v1"

# JD minimalista
jd_simple = "Looking for a Java developer with Spring experience."

def main():
    print(f"Usando API key: {API_KEY[:10]}...{API_KEY[-4:] if API_KEY else '(ninguna)'}")
    
    info = ProviderInfo(
        id="openrouter",
        label="OpenRouter",
        adapter="openai_compat",
        locality="remote",
        needs_key="required",
        key_env="RESUMATCH_OPENROUTER_API_KEY",
        default_model=None,
        default_base_url="https://openrouter.ai/api/v1",
        base_url_editable=False,
        json_mode="schema",
        extra_fields=[],
        privacy_note="",
        key_help_url=""
    )
    
    try:
        extractor = OpenAICompatExtractor(
            info=info,
            model=MODEL,
            base_url=BASE_URL,
            api_key=API_KEY,
            extra={},
            is_local=False
        )
        
        print("\nEnviando JD simple...")
        skills = extractor.extract(jd_simple)
        print("✅ Éxito. Skills extraídos:")
        for s in skills:
            print(f"  - {s.name} ({s.category})")
        return 0
        
    except Exception as e:
        print(f"❌ Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())