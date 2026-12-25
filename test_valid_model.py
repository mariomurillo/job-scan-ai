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

API_KEY = os.getenv("RESUMATCH_OPENROUTER_API_KEY", "").strip()
MODEL = "mistralai/mistral-5-flash"  # Modelo que ya probamos que funciona
URL = "https://openrouter.ai/api/v1/chat/completions"

test_prompt = "Extract professional skills from this job description. Respond ONLY with JSON: {\"skills\":[{\"name\":\"exact skill name\",\"category\":\"hard or soft\"}]}. Each skill name must be exactly as written in the text. Hard skills = technical/tools (Java, SQL, etc.). Soft skills = interpersonal (leadership, communication).\n\nJob description:\nLooking for a Java developer with Spring experience."

def main():
    if not API_KEY:
        print("❌ API key no encontrada")
        return 1
        
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": test_prompt}],
        "max_tokens": 1000,
        "temperature": 0.7
    }
    
    print(f"🔍 Probando modelo: {MODEL}")
    print(f"🔑 Key hint: {API_KEY[:8]}..." if API_KEY else "❌ Sin key")
    
    try:
        response = post_json(URL, headers, body, timeout_s=30, provider="openrouter")
        print("✅ Respuesta recibida")
        print(json.dumps(response, indent=2)[:200] + "...")
        return 0
        
    except Exception as e:
        print(f"❌ Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())