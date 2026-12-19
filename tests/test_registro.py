from google.genai._gaos.types.interactions.interaction import Interaction
from sqlalchemy import create_engine, select

from agente import registro
from agente.registro import encontrar_ou_criar_conversa, registrar_mensagem, registrar_resposta, salvar_conversa
from modelos import Conversacao, FuncaoMensagem, Mensagem

RESULTADOS = [{"type": "function_result", "name": "exibir_servicos_disponiveis", "call_id": "chamada-1", "result": "corte"}]


def responder(id_resposta):
    return Interaction.model_validate({"id": id_resposta, "status": "completed", "steps": [], "usage": {"total_input_tokens": 10}})


def buscar_conversas(sessao):
    """Cada conversa com o último id e quem falou, na ordem."""
    return [
        (conversa.ultima_interacao_id, [mensagem.funcao.value for mensagem in sorted(conversa.mensagens, key=lambda mensagem: mensagem.id)])
        for conversa in sessao.scalars(select(Conversacao).order_by(Conversacao.id))
    ]


def test_primeira_mensagem_cria_uma_conversa_em_aberto(sessao):
    conversa = encontrar_ou_criar_conversa(sessao, None)

    assert conversa.id is not None
    assert conversa.terminou_em is None
    assert conversa.ultima_interacao_id is None


def test_mensagem_seguinte_volta_para_a_mesma_conversa(sessao):
    conversa_de_outro_cliente = encontrar_ou_criar_conversa(sessao, None)
    conversa_de_outro_cliente.ultima_interacao_id = "r1"
    conversa = encontrar_ou_criar_conversa(sessao, None)
    conversa.ultima_interacao_id = "r2"

    assert encontrar_ou_criar_conversa(sessao, "r2").id == conversa.id
    assert conversa.id != conversa_de_outro_cliente.id


def test_id_desconhecido_cria_uma_conversa_nova(sessao):
    conversa = encontrar_ou_criar_conversa(sessao, None)
    conversa.ultima_interacao_id = "r1"

    assert encontrar_ou_criar_conversa(sessao, "r9").id != conversa.id


def test_mensagens_do_cliente_e_da_ferramenta_sao_gravadas_sem_tokens(sessao):
    fala = [{"type": "text", "text": "Tem horário segunda?"}]
    resultados = [{"type": "function_result", "name": "verificar_disponibilidade", "call_id": "chamada-1", "result": '{"faixas": []}'}]
    conversa = encontrar_ou_criar_conversa(sessao, None)

    registrar_mensagem(sessao, conversa, FuncaoMensagem.USUARIO, fala)
    registrar_mensagem(sessao, conversa, FuncaoMensagem.FERRAMENTA, resultados)

    mensagens = sessao.scalars(select(Mensagem).order_by(Mensagem.id)).all()
    assert [(mensagem.conversa_id, mensagem.funcao, mensagem.conteudo) for mensagem in mensagens] == [
        (conversa.id, FuncaoMensagem.USUARIO, fala),
        (conversa.id, FuncaoMensagem.FERRAMENTA, resultados),
    ]
    assert all(mensagem.modelo is None and mensagem.uso_tokens is None for mensagem in mensagens)


def test_resposta_do_gemini_e_gravada_com_o_uso_de_tokens(sessao):
    pedido_de_ferramenta = {
        "type": "function_call",
        "id": "chamada-1",
        "name": "verificar_disponibilidade",
        "arguments": {"dia": "2026-12-21", "servico_id": 1},
    }
    uso = {"total_input_tokens": 1200, "total_output_tokens": 40, "total_cached_tokens": 800, "total_thought_tokens": 60}
    # Objeto da própria biblioteca, para o teste falhar se os nomes dos campos mudarem
    resposta = Interaction.model_validate({"id": "r1", "status": "requires_action", "steps": [pedido_de_ferramenta], "usage": uso})
    conversa = encontrar_ou_criar_conversa(sessao, None)

    registrar_resposta(sessao, conversa, resposta, 900)

    mensagem = sessao.scalar(select(Mensagem))
    sessao.refresh(mensagem)
    assert mensagem.conversa_id == conversa.id
    assert mensagem.funcao == FuncaoMensagem.ASSISTENTE
    assert mensagem.conteudo == [pedido_de_ferramenta]
    assert mensagem.modelo == "gemini-helium"
    assert (mensagem.tokens_entrada, mensagem.tokens_saida, mensagem.tokens_cache_lidos) == (1200, 40, 800)
    assert mensagem.uso_tokens == uso
    assert mensagem.motivo_parada == "requires_action"
    assert mensagem.tempo_resposta_ms == 900


def test_mensagens_do_mesmo_chat_ficam_na_mesma_conversa(sessao):
    salvar_conversa(None, "r2", "Quais serviços?", [(responder("r1"), 900, RESULTADOS), (responder("r2"), 700, [])])
    salvar_conversa("r2", "r3", "Quero um corte", [(responder("r3"), 800, [])])

    assert buscar_conversas(sessao) == [("r3", ["usuario", "assistente", "ferramenta", "assistente", "usuario", "assistente"])]
    primeira_fala = sessao.scalars(select(Mensagem).order_by(Mensagem.id)).first()
    assert primeira_fala.conteudo == [{"type": "text", "text": "Quais serviços?"}]


def test_conversa_continua_a_mesma_se_o_gemini_falhar_no_meio(sessao):
    salvar_conversa(None, "r1", "Oi", [(responder("r1"), 900, [])])
    # O Gemini respondeu r2 e falhou em seguida: o chat continua mandando r1
    salvar_conversa("r1", "r1", "Agende", [(responder("r2"), 900, RESULTADOS)])
    salvar_conversa("r1", "r3", "Deu certo?", [(responder("r3"), 900, [])])

    [(ultimo_id, _)] = buscar_conversas(sessao)
    assert ultimo_id == "r3"


def test_falha_do_banco_nao_interrompe_o_atendimento_nem_expoe_dados(banco_teste, monkeypatch, caplog):
    # Banco no ar, mas sem as tabelas: a falha acontece já com os dados do cliente no comando
    banco_sem_tabelas = create_engine(
        banco_teste.url.set(database="template1"), hide_parameters=registro.banco.hide_parameters
    )
    monkeypatch.setattr(registro, "banco", banco_sem_tabelas)

    salvar_conversa("id-do-cliente", "r1", "Meu telefone é 11999999999", [])
    banco_sem_tabelas.dispose()

    assert "Não foi possível gravar a conversa" in caplog.text
    assert "id-do-cliente" not in caplog.text
