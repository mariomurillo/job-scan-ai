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

# Fragmentos del JD original
fragments = [
    "The key to our success is simple; we deliver the highest quality, on time, with passion and commitment...",
    "Responsibilities\nTechnical Ownership & Leadership\nTake end-to-end technical ownership...",
    "Mentorship & Engineering Excellence\nMentor and provide technical guidance...",
    "Backend Engineering\nDesign and implement scalable, secure, maintainable...",
    "Business & Stakeholder Collaboration\nWork directly with product, business...",
    "AI-Enabled Engineering\nEffectively use modern AI-assisted development tools...",
    "Requirements\n7+ years of professional software engineering experience...",
    "Preferred Qualifications\nExperience building or operating high-volume..."
]

def test_fragment(fragment):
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
        skills = extractor.extract(fragment)
        return True, len(skills)
    except Exception as e:
        return False, str(e)

def main():
    print(f"Probando {len(fragments)} fragmentos...")
    for i, frag in enumerate(fragments):
        ok, result = test_fragment(frag)
        status = "✅" if ok else "❌"
        print(f"{status} Fragmento {i+1}: {result}")

if __name__ == "__main__":
    main()