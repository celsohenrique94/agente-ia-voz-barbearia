from datetime import datetime
from types import SimpleNamespace

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agente.registro import banco
from modelos import Conversacao, FuncaoMensagem, Mensagem
from utilitarios import FUSO_BRASILIA

MAXIMO_IDAS_POR_DIA = 500
MAXIMO_MENSAGENS_POR_CONVERSA = 30
MAXIMO_IDAS_POR_MENSAGEM = 8

AVISO_LIMITE_DO_DIA = "Nosso atendimento por aqui chegou ao limite de hoje. Tente de novo amanhã, por favor."
AVISO_CONVERSA_LONGA = "Nossa conversa ficou longa, então vamos recomeçar. O que você precisa?"
AVISO_PEDIDO_NAO_CONCLUIDO = "Não consegui concluir o seu pedido. Pode me explicar de outro jeito o que você precisa?"


def contar_idas_de_hoje(sessao: Session) -> int:
    inicio_do_dia = datetime.now(FUSO_BRASILIA).replace(hour=0, minute=0, second=0, microsecond=0)
    return sessao.scalar(
        select(func.count())
        .select_from(Mensagem)
        .where(Mensagem.funcao == FuncaoMensagem.ASSISTENTE, Mensagem.criado_em >= inicio_do_dia)
    )


def contar_mensagens_do_cliente(sessao: Session, id_anterior: str) -> int:
    return sessao.scalar(
        select(func.count())
        .select_from(Mensagem)
        .join(Conversacao)
        .where(Conversacao.ultima_interacao_id == id_anterior, Mensagem.funcao == FuncaoMensagem.USUARIO)
    )


def verificar_limites(id_anterior: str | None) -> SimpleNamespace | None:
    with Session(banco) as sessao:
        if contar_idas_de_hoje(sessao) >= MAXIMO_IDAS_POR_DIA:
            return SimpleNamespace(id=id_anterior, output_text=AVISO_LIMITE_DO_DIA)

        if id_anterior is not None and contar_mensagens_do_cliente(sessao, id_anterior) >= MAXIMO_MENSAGENS_POR_CONVERSA:
            # Sem id, a próxima mensagem começa outra conversa, e o histórico longo deixa de ser cobrado
            return SimpleNamespace(id=None, output_text=AVISO_CONVERSA_LONGA)

    return None
