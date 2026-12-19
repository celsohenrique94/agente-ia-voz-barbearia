from datetime import datetime
import logging

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from agente.gemini import MODELO
from modelos import DATABASE_URL, Conversacao, FuncaoMensagem, Mensagem
from utilitarios import FUSO_BRASILIA

banco = create_engine(DATABASE_URL, hide_parameters=True) # Síncrono


def encontrar_ou_criar_conversa(sessao: Session, id_anterior: str | None) -> Conversacao:
    conversa = None

    if id_anterior is not None:
        conversa = sessao.scalar(select(Conversacao).where(Conversacao.ultima_interacao_id == id_anterior))

    if conversa is None:
        conversa = Conversacao(comecou_em=datetime.now(FUSO_BRASILIA))
        sessao.add(conversa)
        sessao.flush()

    return conversa


def registrar_mensagem(sessao: Session, conversa: Conversacao, funcao: FuncaoMensagem, conteudo: list[dict]):
    sessao.add(Mensagem(
        conversa_id=conversa.id,
        funcao=funcao,
        conteudo=conteudo,
    ))


def registrar_resposta(sessao: Session, conversa: Conversacao, resposta, tempo_resposta_ms: int):
    sessao.add(Mensagem(
        conversa_id=conversa.id,
        funcao=FuncaoMensagem.ASSISTENTE,
        conteudo=[passo.model_dump(mode="json", exclude_none=True) for passo in resposta.steps],
        modelo=MODELO,
        tokens_entrada=resposta.usage.total_input_tokens,
        tokens_saida=resposta.usage.total_output_tokens,
        tokens_cache_lidos=resposta.usage.total_cached_tokens,
        uso_tokens=resposta.usage.model_dump(mode="json", exclude_none=True),
        motivo_parada=resposta.status,
        tempo_resposta_ms=tempo_resposta_ms
    ))


def salvar_conversa(id_anterior: str | None,
                    id_do_chat: str | None,
                    mensagem_usuario: str,
                    etapas: list[tuple]):

    try:
        with Session(banco) as sessao:
            conversa=encontrar_ou_criar_conversa(sessao, id_anterior)

            registrar_mensagem(sessao, conversa, FuncaoMensagem.USUARIO, [{"type": "text", "text": mensagem_usuario}])

            for resposta, tempo_resposta_ms, resultados in etapas:
                registrar_resposta(sessao, conversa, resposta, tempo_resposta_ms)
                if resultados:
                    registrar_mensagem(sessao, conversa, FuncaoMensagem.FERRAMENTA, resultados)

            conversa.ultima_interacao_id = id_do_chat
            sessao.commit()
    # Qualquer falha aqui só vai para o terminal: o cliente não pode perder a resposta por causa da gravação
    except Exception:
        logging.exception("Não foi possível gravar a conversa")