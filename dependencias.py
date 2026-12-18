from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modelos import database


abrir_sessao = async_sessionmaker(bind=database, class_=AsyncSession, expire_on_commit=False)

async def pegar_sessao():
    sessao = abrir_sessao()
    try:
        yield sessao
    finally:
        await sessao.close()