import os
import json
import urllib.request
import urllib.error
from typing import List, Tuple, Optional

# Attempt imports for providers
try:
    from google import genai
except ImportError:
    genai = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

try:
    from anthropic import Anthropic
except ImportError:
    Anthropic = None

class AIHandler:
    def __init__(self):
        self.config_path = self._get_config_path()
        self.config = self._load_config()
        self._apply_api_keys()

        # Core state
        self.provider = self.config.get("provider", "gemini")
        self.model = self.config.get("model", "gemini-2.0-flash")

        # Models map
        self.provider_models = {
            "gemini": [
                "gemini-2.0-flash",
                "gemini-2.0-flash-lite",
                "gemini-1.5-pro",
                "gemini-1.5-flash",
                "gemini-2.0-pro-exp-02-05",
                "gemini-2.0-flash-thinking-exp-01-21"
            ],
            "openai": [
                "gpt-4o",
                "gpt-4o-mini",
                "o1-preview",
                "o1-mini",
                "gpt-4-turbo",
                "gpt-3.5-turbo"
            ],
            "anthropic": [
                "claude-3-5-sonnet-20241022",
                "claude-3-5-haiku-20241022",
                "claude-3-opus-20240229",
                "claude-3-sonnet-20240229",
                "claude-3-haiku-20240307"
            ],
            "mistral": [
                "mistral-large-latest",
                "mistral-medium",
                "mistral-small-latest",
                "codestral-latest",
                "open-mixtral-8x22b"
            ],
            "groq": [
                "llama-3.3-70b-versatile",
                "llama-3.1-8b-instant",
                "mixtral-8x7b-32768",
                "gemma2-9b-it"
            ],
            "together": [
                "meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo",
                "meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo",
                "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo",
                "Qwen/Qwen2.5-Coder-32B-Instruct",
                "deepseek-ai/DeepSeek-V3",
                "deepseek-ai/DeepSeek-R1"
            ]
        }
        
        # Clients
        self.gemini_client = None
        self.openai_client = None
        self.anthropic_client = None
        
        # History & Context
        self.history = []
        self.last_error = None
        self.last_response = None
        
        # Behaviors
        self.behaviors = {
            "coder": "You are XENO, a senior coding assistant. Provide precise, production-ready code. If you output files, use fenced code blocks with filename=... . Keep answers concise.",
            "assistant": "You are XENO, a helpful assistant. Be clear and structured. When asked to generate code, include filename=... in fenced blocks.",
            "architect": "You are XENO, a software architect. Focus on system design, tradeoffs, and clean structure. Use filename=... in fenced blocks when providing files.",
        }
        self.behavior = self.config.get("default_behavior", "coder")
        if self.behavior not in self.behaviors:
            self.behavior = "coder"
        self.system_prompt = self.behaviors[self.behavior]
        
        # Initialize active client
        self._init_client()

    def _get_config_path(self):
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(repo_root, "xeno.config.json")

    def _load_config(self):
        try:
            if os.path.exists(self.config_path):
                with open(self.config_path, "r", encoding="utf-8") as f:
                    return json.load(f)
        except:
            return {}
        return {}

    def _apply_api_keys(self):
        keys = self.config.get("api_keys", {})
        mapping = {
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "mistral": "MISTRAL_API_KEY",
            "groq": "GROQ_API_KEY",
            "together": "TOGETHER_API_KEY"
        }
        for name, env_key in mapping.items():
            value = keys.get(name)
            if value:
                os.environ[env_key] = value

    def _init_client(self):
        self.last_error = None
        if self.provider == "gemini":
            self._init_gemini()
        elif self.provider == "anthropic":
            self._init_anthropic()
        elif self.provider in ["openai", "groq", "mistral", "together"]:
            self._init_openai_compatible()
        else:
            self.last_error = f"Unknown provider: {self.provider}"

    def _init_gemini(self):
        if not genai:
            self.last_error = "google-genai not installed."
            return
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            self.last_error = "Missing GEMINI_API_KEY."
            return
        try:
            self.gemini_client = genai.Client(api_key=key)
        except Exception as e:
            self.last_error = str(e)

    def _init_anthropic(self):
        if not Anthropic:
            self.last_error = "anthropic library not installed."
            return
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            self.last_error = "Missing ANTHROPIC_API_KEY."
            return
        try:
            self.anthropic_client = Anthropic(api_key=key)
        except Exception as e:
            self.last_error = str(e)

    def _init_openai_compatible(self):
        if not OpenAI:
            self.last_error = "openai library not installed."
            return
        
        base_urls = {
            "openai": "https://api.openai.com/v1",
            "groq": "https://api.groq.com/openai/v1",
            "mistral": "https://api.mistral.ai/v1",
            "together": "https://api.together.xyz/v1"
        }
        env_keys = {
            "openai": "OPENAI_API_KEY",
            "groq": "GROQ_API_KEY",
            "mistral": "MISTRAL_API_KEY",
            "together": "TOGETHER_API_KEY"
        }
        
        base_url = base_urls.get(self.provider)
        api_key = os.environ.get(env_keys.get(self.provider))
        
        if not api_key:
            self.last_error = f"Missing {env_keys.get(self.provider)}."
            return

        try:
            self.openai_client = OpenAI(base_url=base_url, api_key=api_key)
        except Exception as e:
            self.last_error = str(e)

    def reload_config(self):
        self.config = self._load_config()
        self._apply_api_keys()
        
        # Update state if changed
        new_provider = self.config.get("provider", self.provider)
        new_model = self.config.get("model", self.model)
        
        reinit = (new_provider != self.provider)
        self.provider = new_provider
        self.model = new_model
        
        if reinit:
            self._init_client()

    def set_provider(self, provider: str, model: str = None):
        self.provider = provider
        if model:
            self.model = model
        self._init_client()
        # Save to config? Ideally caller does this via config update
        
    def set_model(self, model: str):
        self.model = model

    def list_models(self) -> List[str]:
        return self.provider_models.get(self.provider, [])

    def set_behavior(self, name: str) -> bool:
        if name in self.behaviors:
            self.behavior = name
            self.system_prompt = self.behaviors[name]
            return True
        return False

    def list_behaviors(self) -> List[str]:
        return list(self.behaviors.keys())

    def clear_history(self):
        self.history = []

    def append_history(self, role: str, content: str):
        self.history.append({"role": role, "content": content})

    def chat(self, user_input: str, stream: bool = True):
        self.history.append({"role": "user", "content": user_input})
        
        if self.last_error:
            # Try re-init just in case keys were added
            self._init_client()
            if self.last_error:
                return f"Error: {self.last_error}", self.model

        try:
            if self.provider == "gemini":
                return self._chat_gemini(user_input, stream)
            elif self.provider == "anthropic":
                return self._chat_anthropic(user_input, stream)
            elif self.provider in ["openai", "groq", "mistral", "together"]:
                return self._chat_openai(user_input, stream)
            else:
                return f"Error: Unknown provider {self.provider}", self.model
        except Exception as e:
            self.last_error = str(e)
            return f"Error: {e}", self.model

    def _chat_gemini(self, user_input, stream):
        if not self.gemini_client:
            return "Error: Gemini client not initialized.", self.model
            
        prompt = f"{self.system_prompt}\n\n{user_input}"
        # Gemini history management is stateful in chat sessions, but here we do single turn or append
        # For simplicity and consistency with other APIs, we'll send full context if possible, 
        # but Gemini Python SDK handles history in ChatSession. 
        # Here we just generate content with system prompt prefixed for now (stateless).
        # A better approach for Gemini is using chat = client.chats.create(...)
        
        # Simplified for now:
        response = self.gemini_client.models.generate_content(
            model=self.model,
            contents=prompt
        )
        content = response.text if hasattr(response, "text") else ""
        self.history.append({"role": "assistant", "content": content})
        return content, self.model

    def _chat_anthropic(self, user_input, stream):
        if not self.anthropic_client:
            return "Error: Anthropic client not initialized.", self.model
            
        # Convert history to Anthropic format (system is separate)
        messages = []
        for msg in self.history:
            if msg["role"] == "user":
                messages.append({"role": "user", "content": msg["content"]})
            elif msg["role"] == "assistant":
                messages.append({"role": "assistant", "content": msg["content"]})
        
        response = self.anthropic_client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=self.system_prompt,
            messages=messages,
            stream=False # Stream not implemented in this snippet for brevity, caller handles string
        )
        content = response.content[0].text
        self.history.append({"role": "assistant", "content": content})
        return content, self.model

    def _chat_openai(self, user_input, stream):
        if not self.openai_client:
            return f"Error: {self.provider} client not initialized.", self.model
            
        messages = [{"role": "system", "content": self.system_prompt}] + self.history
        
        response = self.openai_client.chat.completions.create(
            model=self.model,
            messages=messages,
            stream=stream
        )
        
        if stream:
            # Caller expects an iterable that yields chunks with .choices[0].delta.content
            return response, self.model
        else:
            content = response.choices[0].message.content
            self.history.append({"role": "assistant", "content": content})
            return content, self.model
