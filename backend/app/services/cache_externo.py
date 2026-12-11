"""
Cache de respostas de APIs de fora (hoje: insights do Meta).

Usa a tabela `launchmetrics.vturb_cache`, que é genérica (chave, payload
JSON, validade) — o nome é histórico: nasceu pra VTurb. As chaves daqui
levam um prefixo próprio (ex.: `meta:insights:`) pra não colidir com as
dela. Linhas vencidas são ignoradas na leitura e apagadas pelo cron diário
(`vturb_service.limpar_cache_expirado` limpa a tabela inteira).
"""
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import VturbCache


async def ler(db: AsyncSession, chaves: list[str]) -> dict[str, Any]:
    """{chave: payload} só das chaves que existem e ainda valem."""
    if not chaves:
        return {}
    agora = datetime.now(timezone.utc)
    rows = await db.execute(
        select(VturbCache.chave, VturbCache.payload).where(
            VturbCache.chave.in_(chaves), VturbCache.expira_em > agora
        )
    )
    return {r.chave: r.payload for r in rows}


async def gravar(db: AsyncSession, itens: dict[str, Any], ttl: timedelta) -> None:
    """Grava (ou renova) cada chave com validade de `ttl` a partir de agora."""
    if not itens:
        return
    expira_em = datetime.now(timezone.utc) + ttl
    valores = [
        {"chave": chave, "payload": payload, "expira_em": expira_em}
        for chave, payload in itens.items()
    ]
    stmt = pg_insert(VturbCache).values(valores)
    stmt = stmt.on_conflict_do_update(
        index_elements=[VturbCache.chave],
        set_={"payload": stmt.excluded.payload, "expira_em": stmt.excluded.expira_em},
    )
    await db.execute(stmt)
    await db.commit()
