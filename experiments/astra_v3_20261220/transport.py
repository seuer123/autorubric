"""The same prompt, model, ChatGPT sign-in and official destination, directly over HTTPS.
Avoid WebSocket fallback delays. No API keys or destination overrides.
"""
from inference import request as _original
from pathlib import Path
import inference
# Transport choices are supplied only at process launch. Retain the frozen original.
def request(text,schema=None,model=inference.MODEL,effort='medium',limit=540):
 return _original(text,schema,model,effort,limit,https=True)
