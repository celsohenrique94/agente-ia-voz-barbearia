"""Etapa 1 da voz: salva a mesma frase em três vozes femininas, para comparar. Rode com: python -m agente.testar_vozes"""
import asyncio
import os
import wave
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from google import genai

load_dotenv()

# A voz só existe na versão v1beta da API; o padrão da biblioteca é a v1, que responde 404
cliente_voz = genai.Client(api_key=os.getenv("GEMINI_API_KEY"), http_options={"api_version": "v1beta"})

MODELO_VOZ = "gemini-live-1"
VOZES = ["Kore", "Sulafat", "Aoede"]
PASTA_AUDIOS = Path("docs/vozes")
AMOSTRAS_POR_SEGUNDO = 24_000
LIMITE_SEGUNDOS = 40

INSTRUCOES = "Você é a atendente virtual de uma barbearia no Brasil. Fale de um jeito simpático e natural, sem pressa."
PEDIDO = (
    "Diga exatamente esta frase, sem acrescentar nada: "
    "Olá! Eu sou a atendente virtual da barbearia. Seu corte ficou para quarta-feira, às duas da tarde. "
    "O código de cancelamento é quatro, cinco, nove, dois, três, nove."
)


def montar_configuracao(voz):
    return {
        "response_modalities": ["AUDIO"],
        "speech_config": {
            # Sem o idioma, a voz usa o inglês como base e fala com sotaque
            "language_code": "pt-BR",
            "voice_config": {"prebuilt_voice_config": {"voice_name": voz}},
        },
        "output_audio_transcription": {},
        "system_instruction": INSTRUCOES,
    }


def salvar_audio(caminho, audio):
    # O Gemini envia o som puro, sem cabeçalho; o WAV informa ao tocador como ler esse som
    with wave.open(str(caminho), "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(AMOSTRAS_POR_SEGUNDO)
        arquivo.writeframes(audio)


async def gravar_voz(voz):
    audio = bytearray()
    transcricao = ""
    uso = None
    segundos_ate_falar = None

    async with asyncio.timeout(LIMITE_SEGUNDOS):
        async with cliente_voz.aio.live.connect(model=MODELO_VOZ, config=montar_configuracao(voz)) as ligacao:
            inicio = perf_counter()
            await ligacao.send_realtime_input(text=PEDIDO)

            async for resposta in ligacao.receive():
                if resposta.data:
                    if segundos_ate_falar is None:
                        segundos_ate_falar = perf_counter() - inicio
                    audio += resposta.data
                if resposta.server_content and resposta.server_content.output_transcription:
                    transcricao += resposta.server_content.output_transcription.text or ""
                uso = resposta.usage_metadata or uso

    if not audio:
        raise RuntimeError(f"O Gemini não enviou áudio para a voz {voz}.")

    caminho = PASTA_AUDIOS / f"{voz.lower()}.wav"
    salvar_audio(caminho, audio)

    duracao = len(audio) / 2 / AMOSTRAS_POR_SEGUNDO
    print(f"{voz}: começou a falar em {segundos_ate_falar:.1f}s, áudio de {duracao:.1f}s, salvo em {caminho}")
    print(f"  Falou: {transcricao.strip()}")
    if uso:
        print(f"  Tokens: {uso.prompt_token_count} de entrada, {uso.response_token_count} de saída")


async def principal():
    PASTA_AUDIOS.mkdir(parents=True, exist_ok=True)
    for voz in VOZES:
        await gravar_voz(voz)


if __name__ == "__main__":
    asyncio.run(principal())
