import re
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, ConfigDict

from utilitarios import MAIOR_CODIGO, MENOR_CODIGO


def manter_so_numeros(telefone: str) -> str:
    so_numeros = re.sub("[^0-9]", "", telefone)
    if not so_numeros:
        raise ValueError("Informe o telefone em números.")
    return so_numeros


def exigir_ddd(telefone: str) -> str:
    if len(telefone) not in (10, 11):
        raise ValueError("Informe o telefone com DDD, com 10 ou 11 números.")
    return telefone


TelefoneSoNumeros = Annotated[str, Field(max_length=15), AfterValidator(manter_so_numeros)]

# Maior número que cabe na coluna id de servicos (SMALLINT); acima disso o banco dá erro
ServicoId = Annotated[int, Field(le=32_767)]


class ServicoSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tipo_servico: str
    preco_centavos: int
    duracao_minutos: int

class AgendamentoSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    nome_cliente: str = Field(max_length = 100)
    telefone_cliente: Annotated[TelefoneSoNumeros, AfterValidator(exigir_ddd)]
    servico_id: ServicoId
    horario_agendamento: datetime


class CancelamentoSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    telefone_cliente: TelefoneSoNumeros
    horario_agendamento: datetime
    codigo_cancelamento: int = Field(ge=MENOR_CODIGO, le=MAIOR_CODIGO)


class ConsultarAgendamentoSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    telefone_cliente: TelefoneSoNumeros
    codigo_cancelamento: int = Field(ge=MENOR_CODIGO, le=MAIOR_CODIGO)


class MensagemAgenteSchema(BaseModel):
    conversa_id: str | None = None
    mensagem: str = Field(min_length=1, max_length=500)