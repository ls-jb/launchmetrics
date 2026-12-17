from datetime import date
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.middleware.auth import verify_token
from app.schemas.lancamento_vendas import OfertaVendida
from app.schemas.venda import (
    DuplicadasPaginado,
    ForcarNoDashUpdate,
    OfertaBreakdown,
    OfertaPrecoResponse,
    OfertaPrecoUpsert,
    PontoReceita,
    ProdutoRanking,
    ResumoVendas,
    VendaManualCreate,
    VendaResponse,
)
from app.services import vendas_service

router = APIRouter(prefix="/vendas", tags=["vendas"])


@router.post("", response_model=VendaResponse, status_code=status.HTTP_201_CREATED)
async def cadastrar_venda_manual(
    dados: VendaManualCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """
    Cadastra manualmente uma ou mais vendas (PIX direto, venda avulsa).
    quantidade>1 cria N linhas idênticas (lote). Plataforma = 'Manual'.
    """
    return await vendas_service.criar_manual(
        db, dados, background_tasks=background_tasks
    )


@router.delete("/{venda_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remover_venda(
    venda_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Remove uma venda por id. Útil para apagar PIX adicionado errado ou
    venda manual reembolsada fora da plataforma."""
    if not await vendas_service.remover(db, venda_id):
        raise HTTPException(status_code=404, detail="Venda não encontrada.")


@router.get("/duplicadas", response_model=DuplicadasPaginado)
async def listar_duplicadas(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=15, ge=1, le=100),
    produtos: list[str] | None = Query(default=None),
    email: str | None = Query(default=None, description="Busca parcial no email"),
    inicio: date | None = Query(default=None),
    fim: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Lista vendas 2ª+ APROVADAS do mesmo (email, oferta_codigo) — as
    que o dedup do dashboard normalmente suprime. Canceladas/pendentes/
    reembolsadas NÃO contam pro dedup (não são compras bem-sucedidas).
    Cada item tem a flag forcar_no_dash: quando true, a venda escapa do
    dedup e conta no dashboard."""
    return await vendas_service.listar_duplicadas(
        db, page, size, produtos, email, inicio, fim
    )


@router.patch("/{venda_id}/forcar-no-dash", response_model=VendaResponse)
async def atualizar_forcar_no_dash(
    venda_id: UUID,
    dados: ForcarNoDashUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Alterna a flag forcar_no_dash de uma venda."""
    if not await vendas_service.atualizar_forcar_no_dash(db, venda_id, dados.forcar):
        raise HTTPException(status_code=404, detail="Venda não encontrada.")
    from app.models import Venda

    venda = await db.get(Venda, venda_id)
    return venda


@router.get("", response_model=list[VendaResponse])
async def listar_vendas(
    inicio: date = Query(..., description="Data inicial (YYYY-MM-DD)"),
    fim: date = Query(..., description="Data final (YYYY-MM-DD)"),
    produtos: list[str] | None = Query(default=None),
    oferta: str | None = Query(default=None),
    plataforma: str | None = Query(default=None, description="Filtra por plataforma (ex: 'Manual')"),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    return await vendas_service.listar(db, inicio, fim, produtos, oferta, limit, offset, plataforma)


@router.get("/resumo", response_model=ResumoVendas)
async def resumo_vendas(
    inicio: date = Query(...),
    fim: date = Query(...),
    produtos: list[str] | None = Query(default=None),
    oferta: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    return await vendas_service.resumo(db, inicio, fim, produtos, oferta)


@router.get("/por-dia", response_model=list[PontoReceita])
async def vendas_por_dia(
    inicio: date = Query(...),
    fim: date = Query(...),
    produtos: list[str] | None = Query(default=None),
    oferta: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    return await vendas_service.por_dia(db, inicio, fim, produtos, oferta)


@router.get("/ofertas-do-dia", response_model=list[OfertaVendida])
async def ofertas_do_dia(
    dia: date = Query(..., description="Data no formato YYYY-MM-DD (BRT)"),
    produtos: list[str] | None = Query(default=None),
    oferta: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Drill-down do gráfico 'Receita por dia': ofertas que venderam no dia
    clicado, com os mesmos filtros de produto/oferta da tela."""
    return await vendas_service.ofertas_do_dia(db, dia, produtos, oferta)


@router.get("/por-produto", response_model=list[ProdutoRanking])
async def vendas_por_produto(
    inicio: date = Query(...),
    fim: date = Query(...),
    produtos: list[str] | None = Query(default=None),
    oferta: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    return await vendas_service.por_produto(db, inicio, fim, produtos, oferta)


@router.get("/produtos", response_model=list[str])
async def listar_produtos(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    return await vendas_service.produtos_distintos(db)


@router.get("/ofertas", response_model=list[OfertaBreakdown])
async def ofertas_do_produto(
    produto: str = Query(..., description="Nome exato do produto"),
    inicio: date = Query(...),
    fim: date = Query(...),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Detalha as ofertas de um produto (popup do ranking)."""
    return await vendas_service.ofertas_por_produto(db, produto, inicio, fim)


@router.put("/ofertas/preco", response_model=OfertaPrecoResponse)
async def definir_preco_oferta(
    dados: OfertaPrecoUpsert,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """
    Cadastra/atualiza o valor à vista de uma oferta. Usado quando o webhook
    não traz o valor real (ex: boleto parcelado Hotmart). Aplica a todas as
    vendas dessa oferta no dashboard (passadas e futuras).
    """
    return await vendas_service.upsert_preco_oferta(db, dados)


@router.delete("/ofertas/preco/{oferta_codigo}", status_code=status.HTTP_204_NO_CONTENT)
async def remover_preco_oferta(
    oferta_codigo: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Remove o override — a oferta volta a usar o valor da transação."""
    await vendas_service.remover_preco_oferta(db, oferta_codigo)
