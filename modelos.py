import enum
import os
from datetime import datetime
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import DateTime, Enum as SQLEnum, ForeignKey, Integer, SmallInteger, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

load_dotenv()

DATABASE_URL = os.getenv("DIRECT_URL")

if not DATABASE_URL:
    raise ValueError("A variável de ambiente DATABASE_URL não está definida.")

database = create_async_engine(DATABASE_URL) # Cria a conexão com o banco de dados

class Base(DeclarativeBase):
    pass

class TipoServico(enum.Enum):
    CORTE = "corte"
    BARBA = "barba"
    PENTEADO = "penteado"
    COLORACAO = "coloracao"

class StatusAgendamento(enum.Enum):
    AGENDADO = "agendado"
    CANCELADO = "cancelado"

class FuncaoMensagem(enum.Enum):
    USUARIO = "usuario"
    ASSISTENTE = "assistente"
    FERRAMENTA = "ferramenta"
    

class Servico(Base):
    __tablename__ = "servicos"
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=True)
    tipo_servico: Mapped[TipoServico] = mapped_column(SQLEnum(
                                            TipoServico, 
                                            values_callable=lambda classe_enum: [atributo.value for atributo in classe_enum]), 
                                            nullable=False)
    duracao_minutos: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    preco_centavos: Mapped[int] = mapped_column(Integer, nullable=False)

    def __init__(self, tipo_servico: TipoServico, duracao_minutos: int, preco_centavos: int):
        self.tipo_servico = tipo_servico
        self.duracao_minutos = duracao_minutos
        self.preco_centavos = preco_centavos

class Agendamento(Base):
    __tablename__ = "agendamentos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome_cliente: Mapped[str] = mapped_column(String(100), nullable=False)
    telefone_cliente: Mapped[str] = mapped_column(String(15), nullable=False)
    servico_id: Mapped[int] = mapped_column(ForeignKey("servicos.id"), nullable=False)
    horario_agendamento: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    codigo_cancelamento: Mapped[int] = mapped_column(Integer, nullable=False)
    erros_cancelamento: Mapped[int] = mapped_column(SmallInteger, server_default="0", nullable=False)
    ultimo_erro_cancelamento: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[StatusAgendamento] = mapped_column(SQLEnum(
                                            StatusAgendamento, 
                                            values_callable=lambda classe_enum: [atributo.value for atributo in classe_enum]), 
                                            nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    servico: Mapped["Servico"] = relationship()

    def __init__(self, nome_cliente: str, telefone_cliente: str, servico_id: int, horario_agendamento: datetime, codigo_cancelamento: int, status: StatusAgendamento = StatusAgendamento.AGENDADO):
        self.nome_cliente = nome_cliente
        self.telefone_cliente = telefone_cliente
        self.servico_id = servico_id
        self.horario_agendamento = horario_agendamento
        self.codigo_cancelamento = codigo_cancelamento
        self.status = status

class Conversacao(Base):
    __tablename__ = "conversacoes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    comecou_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    terminou_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Id da última resposta do Gemini: é o que o chat envia, e por ele se encontra a conversa
    ultima_interacao_id: Mapped[str | None] = mapped_column(String, unique=True)

    mensagens: Mapped[list["Mensagem"]] = relationship(back_populates="conversacao")

    def __init__(self, comecou_em: datetime, terminou_em: datetime | None = None, ultima_interacao_id: str | None = None):
        self.comecou_em = comecou_em
        self.terminou_em = terminou_em
        self.ultima_interacao_id = ultima_interacao_id

class Mensagem(Base):
    __tablename__ = "mensagens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversa_id: Mapped[int] = mapped_column(ForeignKey("conversacoes.id"), nullable=False)
    funcao: Mapped[FuncaoMensagem] = mapped_column(SQLEnum(
                                        FuncaoMensagem,
                                        values_callable=lambda classe_enum: [atributo.value for atributo in classe_enum]),
                                        nullable=False)
    # Blocos em JSON com a transcrição da fala ou a ação do agente; o áudio não é gravado
    conteudo: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Preenchidos só nas mensagens do assistente: cada uma corresponde a uma chamada à API
    modelo: Mapped[str | None] = mapped_column(String(50))
    tokens_entrada: Mapped[int | None] = mapped_column(Integer)
    tokens_saida: Mapped[int | None] = mapped_column(Integer)
    tokens_cache_lidos: Mapped[int | None] = mapped_column(Integer)
    # Contagem completa do Gemini: áudio e texto têm preços diferentes, então o custo sai daqui
    uso_tokens: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    motivo_parada: Mapped[str | None] = mapped_column(String(30))
    tempo_resposta_ms: Mapped[int | None] = mapped_column(Integer)

    conversacao: Mapped["Conversacao"] = relationship(back_populates="mensagens")

    def __init__(
        self,
        conversa_id: int,
        funcao: FuncaoMensagem,
        conteudo: list[dict[str, Any]],
        modelo: str | None = None,
        tokens_entrada: int | None = None,
        tokens_saida: int | None = None,
        tokens_cache_lidos: int | None = None,
        uso_tokens: dict[str, Any] | None = None,
        motivo_parada: str | None = None,
        tempo_resposta_ms: int | None = None,
    ):
        self.conversa_id = conversa_id
        self.funcao = funcao
        self.conteudo = conteudo
        self.modelo = modelo
        self.tokens_entrada = tokens_entrada
        self.tokens_saida = tokens_saida
        self.tokens_cache_lidos = tokens_cache_lidos
        self.uso_tokens = uso_tokens
        self.motivo_parada = motivo_parada
        self.tempo_resposta_ms = tempo_resposta_ms