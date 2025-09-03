"""LLM service for processing text with various AI providers."""

import json
import logging
from typing import Optional, Tuple

from ..db import Database

logger = logging.getLogger(__name__)


class LLMService:
    """Service for interacting with LLM providers."""
    
    def __init__(self, database: Database) -> None:
        """Initialize LLM service with database connection."""
        self.db = database
        self._requests_available = True
        
        try:
            import requests
            self._requests = requests
        except ImportError:
            self._requests_available = False
            logger.warning("requests library not available - LLM functionality disabled")
    
    def process_text(self, provider_name: str, prompt: str) -> Tuple[str, str]:
        """Process text with specified LLM provider.
        
        Returns:
            Tuple of (provider_model, response_text)
        """
        if not self._requests_available:
            return ("", "[requests library missing] Cannot call LLM providers.")
        
        # Get provider configuration
        provider = self._get_provider(provider_name)
        if not provider:
            return ("", "[No active LLM provider configured in Settings]")
        
        provider_type = provider["type"] or ""
        endpoint = provider["endpoint"] or ""
        api_key = provider["api_key"] or ""
        model = provider["model"] or ""
        
        # Route to appropriate provider
        if provider_type.lower() == "openai":
            response = self._call_openai(endpoint, api_key, model, prompt)
        elif provider_type.lower() == "anthropic":
            response = self._call_anthropic(endpoint, api_key, model, prompt)
        elif provider_type.lower() == "ollama":
            response = self._call_ollama(endpoint, model, prompt)
        else:
            response = f"[Unknown provider type: {provider_type}]"
        
        provider_model = f"{provider['name']}:{model}"
        return (provider_model, response)
    
    def _get_provider(self, provider_name: str) -> Optional[dict]:
        """Get provider configuration by name or return first active provider."""
        if provider_name:
            result = self.db._execute(
                "SELECT * FROM llm_providers WHERE name=?", (provider_name,)
            ).fetchone()
            if result:
                return dict(result)
        
        # Get first active provider
        result = self.db._execute(
            "SELECT * FROM llm_providers WHERE is_active=1 ORDER BY id ASC LIMIT 1"
        ).fetchone()
        
        return dict(result) if result else None
    
    def _call_openai(self, endpoint: str, api_key: str, model: str, prompt: str) -> str:
        """Call OpenAI-compatible API."""
        try:
            url = endpoint or "https://api.openai.com/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            body = {
                "model": model or "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2
            }
            
            response = self._requests.post(url, headers=headers, json=body, timeout=60)
            response.raise_for_status()
            
            data = response.json()
            return data["choices"][0]["message"]["content"]
            
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            return f"[OpenAI error] {e}"
    
    def _call_anthropic(self, endpoint: str, api_key: str, model: str, prompt: str) -> str:
        """Call Anthropic Claude API."""
        try:
            url = endpoint or "https://api.anthropic.com/v1/messages"
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"
            }
            body = {
                "model": model or "claude-3-5-sonnet-20240620",
                "max_tokens": 1000,
                "messages": [{"role": "user", "content": prompt}]
            }
            
            response = self._requests.post(url, headers=headers, json=body, timeout=60)
            response.raise_for_status()
            
            data = response.json()
            content_parts = data.get("content", [])
            
            texts = []
            for part in content_parts:
                if isinstance(part, dict) and part.get("type") == "text":
                    texts.append(part.get("text", ""))
            
            return "\n".join(texts) if texts else json.dumps(data)[:2000]
            
        except Exception as e:
            logger.error(f"Anthropic API error: {e}")
            return f"[Anthropic error] {e}"
    
    def _call_ollama(self, endpoint: str, model: str, prompt: str) -> str:
        """Call Ollama local API."""
        try:
            url = endpoint or "http://localhost:11434/api/generate"
            body = {
                "model": model or "llama3",
                "prompt": prompt,
                "stream": False
            }
            
            response = self._requests.post(url, json=body, timeout=120)
            response.raise_for_status()
            
            data = response.json()
            return data.get("response", "")
            
        except Exception as e:
            logger.error(f"Ollama API error: {e}")
            return f"[Ollama error] {e}"