"""Endpoints dos Perpétuos. Leitura: qualquer logado. Escrita: admin."""
from datetime import date
from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.middleware.auth import require_admin, verify_token
from app.schemas.perpetuo import (
    AporteCreate,
    AporteResponse,
    OfertaCreate,
    OfertaDoDia,
    OfertaUpdate,
    PerpetuoCompleto,
    PerpetuoCreate,
    PerpetuoOfertaResponse,
    PerpetuoResponse,
    PerpetuoUpdate,
    PontoInvestimentoDia,
    PontoVendaCategoria,
    ReenvioPlanilhaResponse,
)
from app.schemas.perpetuo_campanhas import FiltroStatus, NivelCampanha, PainelCampanhas
from app.schemas.perpetuo_vturb import (
    CategoriaVsl,
    VslAnalise,
    VslCurva,
    VslPainel,
    VturbPlayerCreate,
    VturbPlayerDisponivel,
    VturbPlayerResponse,
    VturbPlayerUpdate,
)
from app.services import perpetuo_campanhas_service as campanhas_svc
from app.services import perpetuo_service as svc
from app.services import perpetuo_vturb_service as vsl_svc
from app.services import planilha_perpetuo_service as planilha_svc
from app.services.vturb_service import VturbErro, VturbNaoConfigurada

router = APIRouter(prefix="/perpetuos", tags=["perpetuos"])


# ============================================================
# Leitura
# ============================================================
@router.get("", response_model=list[PerpetuoResponse])
async def listar(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    return await svc.listar(db)


@router.get("/{perpetuo_id}", response_model=PerpetuoCompleto)
async def obter(
    perpetuo_id: UUID,
    inicio: date | None = Query(default=None),
    fim: date | None = Query(default=None),
    categorias: str | None = Query(
        default=None,
        description="Filtro 'Considerar' dos blocos, separado por vírgula "
        "(ex.: Principal,Upsell). Vazio = todas.",
    ),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    filtro = {c.strip() for c in categorias.split(",") if c.strip()} if categorias else None
    perp = await svc.obter(db, perpetuo_id, inicio, fim, filtro)
    if not perp:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return perp


@router.get(
    "/{perpetuo_id}/vendas-por-dia", response_model=list[PontoVendaCategoria]
)
async def vendas_por_dia(
    perpetuo_id: UUID,
    inicio: date | None = Query(default=None),
    fim: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Pontos diários por categoria (Principal / Order Bump / Upsell /
    Downsell / Outros) pro gráfico — filtrado pelo período."""
    return await svc.vendas_por_dia_categoria(db, perpetuo_id, inicio, fim)


@router.get(
    "/{perpetuo_id}/vendas-do-dia",
    response_model=list[OfertaDoDia],
)
async def vendas_do_dia(
    perpetuo_id: UUID,
    dia: date = Query(..., description="Data no formato YYYY-MM-DD (BRT)"),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Drill-down do gráfico: dado um dia BR, retorna quais ofertas
    venderam nesse dia no perpétuo (uma linha por produto × oferta ×
    categoria)."""
    return await svc.vendas_do_dia(db, perpetuo_id, dia)


@router.get(
    "/{perpetuo_id}/investimento-por-dia",
    response_model=list[PontoInvestimentoDia],
)
async def investimento_por_dia(
    perpetuo_id: UUID,
    inicio: date | None = Query(default=None),
    fim: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Soma dos aportes por dia no período — pra barra sobreposta no gráfico."""
    return await svc.investimento_por_dia(db, perpetuo_id, inicio, fim)


@router.get(
    "/_meta/ofertas-disponiveis",
    response_model=list[dict],
)
async def listar_ofertas_disponiveis(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Retorna ofertas distintas das vendas aprovadas pra UI escolher
    quais cadastrar no perpétuo. Formato: [{oferta_codigo, oferta_nome,
    produto}]. O prefixo _meta evita conflito com a rota /{perpetuo_id}."""
    rows = await svc.listar_ofertas_disponiveis(db)
    return [
        {"oferta_codigo": c, "oferta_nome": n, "produto": p} for c, n, p in rows
    ]


# ============================================================
# Escrita (admin)
# ============================================================
@router.post(
    "", response_model=PerpetuoResponse, status_code=status.HTTP_201_CREATED
)
async def criar(
    dados: PerpetuoCreate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    return await svc.criar(
        db,
        dados.nome,
        dados.data_inicio,
        Decimal(str(dados.investimento or 0)),
        [],
    )


@router.patch("/{perpetuo_id}", response_model=PerpetuoResponse)
async def atualizar(
    perpetuo_id: UUID,
    dados: PerpetuoUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    invest = (
        Decimal(str(dados.investimento)) if dados.investimento is not None else None
    )
    atualiza_meta = "meta_ad_account_id" in dados.model_fields_set or (
        "meta_filtro_nome" in dados.model_fields_set
    )
    extras = (
        [c.model_dump() for c in dados.meta_contas_extras]
        if dados.meta_contas_extras
        else None
    )
    perp = await svc.atualizar(
        db,
        perpetuo_id,
        dados.nome,
        dados.data_inicio,
        invest,
        dados.meta_ad_account_id,
        dados.meta_filtro_nome,
        atualizar_meta=atualiza_meta,
        meta_contas_extras=extras,
        atualizar_extras="meta_contas_extras" in dados.model_fields_set,
        planilha_url=dados.planilha_url,
        atualizar_planilha="planilha_url" in dados.model_fields_set,
    )
    if not perp:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return perp


@router.delete("/{perpetuo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remover(
    perpetuo_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    if not await svc.remover(db, perpetuo_id):
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")


# ============================================================
# Ofertas
# ============================================================
@router.post(
    "/{perpetuo_id}/ofertas",
    response_model=PerpetuoOfertaResponse,
    status_code=status.HTTP_201_CREATED,
)
async def adicionar_oferta(
    perpetuo_id: UUID,
    dados: OfertaCreate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    item = await svc.adicionar_oferta(
        db, perpetuo_id, dados.oferta_codigo, dados.oferta_nome, dados.categoria
    )
    if not item:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return item


@router.patch(
    "/ofertas/{oferta_id}", response_model=PerpetuoOfertaResponse
)
async def atualizar_oferta(
    oferta_id: UUID,
    dados: OfertaUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    """Atualiza categoria, funil, explicação e/ou se está oculta. Só os
    campos enviados mudam. categoria=null limpa a categoria explícita
    (volta à heurística)."""
    item = await svc.atualizar_oferta(
        db, oferta_id, dados.model_dump(exclude_unset=True)
    )
    if not item:
        raise HTTPException(status_code=404, detail="Oferta não encontrada.")
    return item


@router.delete(
    "/ofertas/{oferta_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remover_oferta(
    oferta_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    if not await svc.remover_oferta(db, oferta_id):
        raise HTTPException(status_code=404, detail="Oferta não encontrada.")


# ============================================================
# Aportes (histórico de investimento)
# ============================================================
@router.post(
    "/{perpetuo_id}/aportes",
    response_model=AporteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def adicionar_aporte(
    perpetuo_id: UUID,
    dados: AporteCreate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    aporte = await svc.adicionar_aporte(
        db,
        perpetuo_id,
        dados.dia,
        Decimal(str(dados.valor)),
        dados.descricao,
    )
    if not aporte:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return aporte


@router.delete(
    "/aportes/{aporte_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remover_aporte(
    aporte_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    if not await svc.remover_aporte(db, aporte_id):
        raise HTTPException(status_code=404, detail="Aporte não encontrado.")


# ============================================================
# Sincronização Meta Ads
# ============================================================
@router.post("/{perpetuo_id}/sync-meta")
async def sync_meta_perpetuo(
    perpetuo_id: UUID,
    dias: int = Query(default=3, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    """Puxa o gasto Meta Ads dos últimos N dias pra esse perpétuo e faz
    UPSERT em perpetuos_aportes (preserva aportes manuais). Exige Meta
    configurado (par principal ou contas extras)."""
    if not await svc.obter(db, perpetuo_id):
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return await svc.sincronizar_meta_perpetuo(db, perpetuo_id, dias)


# ============================================================
# VSLs (VTurb)
# ============================================================
def _erro_vturb(e: VturbErro) -> HTTPException:
    """Sem chave → 503; VTurb fora/recusando → 502. Mensagem já em português."""
    codigo = 503 if isinstance(e, VturbNaoConfigurada) else 502
    return HTTPException(status_code=codigo, detail=str(e))


# ============================================================
# Campanhas (Meta × vendas do nosso rastreamento)
# ============================================================
@router.get("/{perpetuo_id}/campanhas", response_model=PainelCampanhas)
async def painel_campanhas(
    perpetuo_id: UUID,
    nivel: NivelCampanha = Query(default="campanha"),
    campanha: str | None = Query(default=None),
    conjunto: str | None = Query(default=None),
    inicio: date | None = Query(default=None),
    fim: date | None = Query(default=None),
    filtro_status: FiltroStatus = Query(
        default="todas",
        alias="status",
        description="Só as linhas ligadas (ativas) ou desligadas (desativadas) "
        "no Meta agora. Com filtro, o total é a soma das linhas listadas.",
    ),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Gasto do Meta por campanha (ou pelos conjuntos/anúncios de um pai:
    `nivel` + `campanha`/`conjunto` = chave da linha aberta) cruzado com as
    vendas que o nosso rastreamento atribuiu. Se o Meta falhar, responde só
    com as vendas e um aviso."""
    try:
        painel = await campanhas_svc.painel_campanhas(
            db, perpetuo_id, inicio, fim, nivel, campanha, conjunto, filtro_status
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if painel is None:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return painel


@router.get("/_meta/vturb-players", response_model=list[VturbPlayerDisponivel])
async def listar_vturb_players(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """VSLs da conta VTurb pra escolher no vínculo (mais assistidas primeiro)."""
    try:
        return await vsl_svc.listar_disponiveis(db)
    except VturbErro as e:
        raise _erro_vturb(e)


@router.get("/{perpetuo_id}/vsl", response_model=VslPainel)
async def painel_vsl(
    perpetuo_id: UUID,
    categoria: CategoriaVsl | None = Query(default=None),
    inicio: date | None = Query(default=None),
    fim: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Métricas das VSLs de uma categoria no período + cruzamento com as
    vendas reais da mesma categoria. Sem categoria = a 1ª que tiver VSL."""
    try:
        painel = await vsl_svc.painel_vsl(db, perpetuo_id, categoria, inicio, fim)
    except VturbErro as e:
        raise _erro_vturb(e)
    if painel is None:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return painel


@router.get("/{perpetuo_id}/vsl/analise", response_model=VslAnalise)
async def analise_vsl(
    perpetuo_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Retenção em 1 min / 5 min / pitch, conversão e play rate de cada VSL
    vinculada nos últimos 7 e 30 dias (janelas fixas, as mesmas da VTurb)."""
    try:
        analise = await vsl_svc.analise_vsl(db, perpetuo_id)
    except VturbErro as e:
        raise _erro_vturb(e)
    if analise is None:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return analise


@router.get("/{perpetuo_id}/vsl/{player_id}/curva", response_model=VslCurva)
async def curva_vsl(
    perpetuo_id: UUID,
    player_id: str,
    inicio: date | None = Query(default=None),
    fim: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(verify_token),
):
    """Curva de retenção + cliques e conversões por segundo de uma VSL."""
    try:
        curva = await vsl_svc.curva_vsl(db, perpetuo_id, player_id, inicio, fim)
    except VturbErro as e:
        raise _erro_vturb(e)
    if curva is None:
        raise HTTPException(status_code=404, detail="VSL não vinculada a este perpétuo.")
    return curva


@router.post(
    "/{perpetuo_id}/vturb-players",
    response_model=VturbPlayerResponse,
    status_code=status.HTTP_201_CREATED,
)
async def adicionar_vturb_player(
    perpetuo_id: UUID,
    dados: VturbPlayerCreate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    """Liga uma VSL ao perpétuo (se já estiver ligada, atualiza a categoria)."""
    vinculo = await vsl_svc.adicionar_vinculo(db, perpetuo_id, dados)
    if not vinculo:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return vinculo


@router.patch("/vturb-players/{vinculo_id}", response_model=VturbPlayerResponse)
async def atualizar_vturb_player(
    vinculo_id: UUID,
    dados: VturbPlayerUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    vinculo = await vsl_svc.atualizar_categoria(db, vinculo_id, dados.categoria)
    if not vinculo:
        raise HTTPException(status_code=404, detail="VSL não encontrada.")
    return vinculo


@router.delete("/vturb-players/{vinculo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remover_vturb_player(
    vinculo_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    if not await vsl_svc.remover_vinculo(db, vinculo_id):
        raise HTTPException(status_code=404, detail="VSL não encontrada.")


# ============================================================
# Planilha Google Sheets
# ============================================================
@router.post(
    "/{perpetuo_id}/planilha/reenviar", response_model=ReenvioPlanilhaResponse
)
async def reenviar_planilha(
    perpetuo_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    """Manda todas as vendas do perpétuo pra planilha (carga inicial ou
    correção). Upsert por id da venda — reenviar não duplica linhas."""
    try:
        enviadas = await planilha_svc.reenviar_historico(db, perpetuo_id)
    except planilha_svc.PlanilhaNaoConfigurada:
        raise HTTPException(
            status_code=400, detail="Configure a URL da planilha antes de reenviar."
        )
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=502, detail=f"A planilha não respondeu: {e}"
        )
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
    if enviadas is None:
        raise HTTPException(status_code=404, detail="Perpétuo não encontrado.")
    return ReenvioPlanilhaResponse(enviadas=enviadas)
