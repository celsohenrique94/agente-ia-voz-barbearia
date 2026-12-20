"""Etapa 2 da voz: pergunta os horários livres, consulta a API e salva a resposta falada. Rode com: python -m agente.testar_voz_ferramentas"""
import asyncio
from time import perf_counter

from agente.ferramentas import DESCRICOES, FERRAMENTAS
from agente.gemini import montar_instrucoes
from agente.testar_vozes import (
    AMOSTRAS_POR_SEGUNDO,
    LIMITE_SEGUNDOS,
    MODELO_VOZ,
    PASTA_AUDIOS,
    cliente_voz,
    montar_configuracao,
    salvar_audio,
)

VOZ = "Aoede"
PERGUNTA = "Oi! Tem horário para corte na terça, dia 29 de dezembro?"
INSTRUCOES_DA_VOZ = (
    "Esta conversa é por voz, como uma ligação. Não use emojis nem listas, e fale os horários por extenso, "
    "como 'nove da manhã' ou 'três e meia da tarde'."
)

# Só consulta: sem agendar e cancelar nesta lista, o teste não consegue gravar nada no banco
FERRAMENTAS_DO_TESTE = ["exibir_servicos_disponiveis", "verificar_disponibilidade"]


def adaptar_para_voz(descricao):
    adaptada = {
        "name": descricao["name"],
        "description": descricao["description"],
        # O padrão da voz é falar sem esperar a ferramenta, e o agente poderia inventar horários nesse meio-tempo
        "behavior": "BLOCKING",
    }
    if "parameters" in descricao:
        adaptada["parameters_json_schema"] = descricao["parameters"]
    return adaptada


def montar_configuracao_com_ferramentas():
    descricoes = [adaptar_para_voz(descricao) for descricao in DESCRICOES if descricao["name"] in FERRAMENTAS_DO_TESTE]
    return montar_configuracao(VOZ) | {
        "system_instruction": f"{montar_instrucoes()}\n\n{INSTRUCOES_DA_VOZ}",
        "tools": [{"function_declarations": descricoes}],
    }


async def executar_pedidos(pedidos):
    resultados = []
    for pedido in pedidos:
        if pedido.name not in FERRAMENTAS_DO_TESTE:
            raise RuntimeError(f"O Gemini pediu uma ferramenta fora do teste: {pedido.name}")

        # As ferramentas são funções comuns: em outra thread, elas não travam a ligação enquanto esperam a API
        resultado = await asyncio.to_thread(FERRAMENTAS[pedido.name], **(pedido.args or {}))
        resultados.append({"id": pedido.id, "name": pedido.name, "response": {"result": resultado}})
    return resultados


async def principal():
    PASTA_AUDIOS.mkdir(parents=True, exist_ok=True)
    audio = bytearray()
    transcricao = ""
    uso = None

    async with asyncio.timeout(LIMITE_SEGUNDOS):
        async with cliente_voz.aio.live.connect(model=MODELO_VOZ, config=montar_configuracao_com_ferramentas()) as ligacao:
            inicio = perf_counter()

            def mostrar(acontecimento):
                print(f"{perf_counter() - inicio:5.1f}s  {acontecimento}")

            mostrar(f"Cliente: {PERGUNTA}")
            await ligacao.send_realtime_input(text=PERGUNTA)

            async for resposta in ligacao.receive():
                if resposta.tool_call:
                    for pedido in resposta.tool_call.function_calls:
                        mostrar(f"Gemini pediu {pedido.name} {pedido.args or ''}")
                    resultados = await executar_pedidos(resposta.tool_call.function_calls)
                    for resultado in resultados:
                        mostrar(f"API respondeu {resultado['response']['result'][:90]}")
                    await ligacao.send_tool_response(function_responses=resultados)

                if resposta.data:
                    if not audio:
                        mostrar("Começou a falar")
                    audio += resposta.data
                if resposta.server_content and resposta.server_content.output_transcription:
                    transcricao += resposta.server_content.output_transcription.text or ""
                uso = resposta.usage_metadata or uso

    if not audio:
        raise RuntimeError("O Gemini não enviou áudio.")

    caminho = PASTA_AUDIOS / "horarios.wav"
    salvar_audio(caminho, audio)
    print(f"Falou: {transcricao.strip()}")
    print(f"Áudio de {len(audio) / 2 / AMOSTRAS_POR_SEGUNDO:.1f}s, salvo em {caminho}")
    if uso:
        print(f"Tokens: {uso.prompt_token_count} de entrada, {uso.response_token_count} de saída")


if __name__ == "__main__":
    asyncio.run(principal())
