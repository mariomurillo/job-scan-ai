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

from app.llm.http import post_json
from app.llm.prompt import build_prompt

API_KEY = os.getenv("RESUMATCH_OPENROUTER_API_KEY", "").strip()
MODEL = "mistralai/mistral-5-flash"
URL = "https://openrouter.ai/api/v1/chat/completions"

jd_simple = "Looking for a Java developer with Spring experience."

def main():
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": build_prompt(jd_simple)}],
        "max_tokens": 2048,
        "response_format": {"type": "json_object"}
    }
    
    print("Headers:", {k: v[:10]+"..." if k=="Authorization" else v for k,v in headers.items()})
    print("Body preview:", json.dumps(body)[:100]+"...")
    
    try:
        response = post_json(URL, headers, body, timeout_s=30, provider="openrouter")
        print("\n✅ Respuesta recibida:")
        print(json.dumps(response, indent=2))
        
        # Intentar parsear skills
        content = response["choices"][0]["message"]["content"]
        print(f"\nContenido: {content}")
        
    except Exception as e:
        print(f"❌ Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())