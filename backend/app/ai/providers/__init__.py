from app.ai.providers.comfyui import ComfyUIProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.providers.tts import PiperProvider, WindowsSapiProvider
from app.voice.provider import VoiceStudioProvider

PROVIDER_KINDS = {
    "ollama": OllamaProvider,
    "openai_compatible": OpenAICompatibleProvider,
    "comfyui": ComfyUIProvider,
    "windows_sapi": WindowsSapiProvider,
    "piper": PiperProvider,
    "voice_studio": VoiceStudioProvider,   # 0.20.0: authorised voice profiles (Voice Studio)
}
