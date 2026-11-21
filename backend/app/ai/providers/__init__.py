from app.ai.providers.comfyui import ComfyUIProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.providers.tts import PiperProvider, WindowsSapiProvider

PROVIDER_KINDS = {
    "ollama": OllamaProvider,
    "openai_compatible": OpenAICompatibleProvider,
    "comfyui": ComfyUIProvider,
    "windows_sapi": WindowsSapiProvider,
    "piper": PiperProvider,
}
