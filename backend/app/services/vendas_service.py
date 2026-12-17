"""
Agregações e filtros do dashboard de vendas + cadastro manual.

REGRAS DE NEGÓCIO (alinhadas com o usuário):
- Cada linha = uma compra do cliente.
- Recorrências: só a PRIMEIRA cobrança (recorrencia_seq = 1) conta; seq>1 fica
  gravado mas não entra no dashboard.
- Só status='aprovada' entra nos cálculos.
- OVERRIDE DE VALOR: se a oferta tem um valor cadastrado em ofertas_precos,
  usamos ele no lugar do valor da transação (ex: boleto parcelado, onde o
  webhook só manda a parcela, não o valor à vista).
- DEDUP DE SPLIT: o mesmo email comprando a mesma oferta (oferta_codigo) conta
  uma vez só — cobre pagamento em 2 cartões / 2 transações da mesma compra.
  Como offer codes são específicos por lançamento, isso não funde recompras
  de campanhas diferentes.
"""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

BR_TZ = ZoneInfo("America/Sao_Paulo")
"""Fuso usado nos filtros de data do dashboard/LP — usuários (e Hotmart/Guru)
pensam o dia em horário de Brasília."""

from sqlalchemy import (
    Date,
    Select,
    String,
    and_,
    case,
    cast,
    func,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from fastapi import BackgroundTasks

from app.models import OfertaPreco, Venda
from app.schemas.lancamento_vendas import OfertaVendida
from app.schemas.venda import (
    OfertaBreakdown,
    OfertaPrecoUpsert,
    PontoReceita,
    ProdutoRanking,
    ResumoVendas,
    VendaManualCreate,
)
from app.services import sheets_export_service

ZERO = Decimal("0")
STATUS_FATURADO = "aprovada"


# ============================================================
# Subquery base do dashboard (override de preço + dedup)
# ============================================================
def _vendas_efetivas(
    inicio: date, fim: date, produtos: list[str] | None, oferta: str | None
):
    """
    Monta a subquery de vendas "efetivas" do dashboard:
    - filtra status aprovada, recorrência seq<=1, produtos/oferta
    - valor_efetivo = override de ofertas_precos OU valor da venda
    - dedup: mantém 1 linha por (email, oferta_codigo) considerando TODO
      o histórico (não só o range visualizado). Filtro de data é aplicado
      DEPOIS do dedup — assim a "venda efetiva" de uma pessoa é sempre a
      mesma (a 1ª compra histórica), independente do filtro.

    Retorna uma subquery com colunas: produto, oferta_nome, oferta_codigo,
    valor_efetivo, data_venda.

    `produtos` aceita uma lista (multi-seleção). Vazio/None = todos.
    """
    inicio_dt, fim_dt = _range_utc(inicio, fim)

    valor_efetivo = func.coalesce(OfertaPreco.valor, Venda.valor).label("valor_efetivo")

    # Chave de dedup:
    #   - forcar_no_dash=true → id da venda (isola em partição própria,
    #     rn=1 sempre, escapa do dedup mesmo sendo 2ª+ compra)
    #   - email + oferta quando ambos existem
    #   - id da venda (fallback: cada linha vira seu grupo, não é deduplicada)
    dedup_key = case(
        (Venda.forcar_no_dash.is_(True), cast(Venda.id, String)),
        (
            and_(Venda.comprador_email.is_not(None), Venda.oferta_codigo.is_not(None)),
            Venda.comprador_email + cast(Venda.oferta_codigo, String),
        ),
        else_=cast(Venda.id, String),
    )
    rn = (
        func.row_number()
        .over(partition_by=dedup_key, order_by=Venda.data_venda)
        .label("rn")
    )

    # base: TODAS as vendas (sem filtro de data). Status/recorrência/
    # produtos/oferta entram aqui porque limitam o universo do dedup
    # (não queremos uma venda cancelada virar a "rn=1" e tirar uma
    # aprovada da janela).
    base = (
        select(
            Venda.produto.label("produto"),
            Venda.oferta_nome.label("oferta_nome"),
            Venda.oferta_codigo.label("oferta_codigo"),
            valor_efetivo,
            Venda.data_venda.label("data_venda"),
            rn,
        )
        .select_from(Venda)
        .outerjoin(OfertaPreco, OfertaPreco.oferta_codigo == Venda.oferta_codigo)
        .where(
            Venda.status == STATUS_FATURADO,
            or_(Venda.recorrencia_seq.is_(None), Venda.recorrencia_seq == 1),
        )
    )
    if produtos:
        base = base.where(Venda.produto.in_(produtos))
    if oferta:
        base = base.where(Venda.oferta == oferta)

    base_sub = base.subquery()
    # 1) mantém só a 1ª de cada grupo histórico
    # 2) filtra por data DEPOIS
    return (
        select(base_sub)
        .where(
            base_sub.c.rn == 1,
            base_sub.c.data_venda >= inicio_dt,
            base_sub.c.data_venda < fim_dt,
        )
        .subquery()
    )


# ============================================================
# Leitura — agregações do dashboard
# ============================================================
async def resumo(
    db: AsyncSession,
    inicio: date,
    fim: date,
    produtos: list[str] | None,
    oferta: str | None,
) -> ResumoVendas:
    sub = _vendas_efetivas(inicio, fim, produtos, oferta)
    stmt = select(
        func.coalesce(func.sum(sub.c.valor_efetivo), 0).label("receita_total"),
        func.count().label("quantidade"),
    ).select_from(sub)
    row = (await db.execute(stmt)).one()
    receita = Decimal(row.receita_total)
    qtd = int(row.quantidade)
    ticket = (receita / qtd) if qtd > 0 else ZERO
    return ResumoVendas(receita_total=receita, quantidade=qtd, ticket_medio=ticket)


async def por_dia(
    db: AsyncSession,
    inicio: date,
    fim: date,
    produtos: list[str] | None,
    oferta: str | None,
) -> list[PontoReceita]:
    sub = _vendas_efetivas(inicio, fim, produtos, oferta)
    dia = _dia_br(sub.c.data_venda).label("dia")
    stmt = (
        select(
            dia,
            func.sum(sub.c.valor_efetivo).label("receita"),
            func.count().label("quantidade"),
        )
        .select_from(sub)
        .group_by(dia)
        .order_by(dia)
    )
    rows = (await db.execute(stmt)).all()
    return [
        PontoReceita(data=r.dia, receita=r.receita, quantidade=r.quantidade)
        for r in rows
    ]


def _stmt_ofertas_do_dia(dia: date, produtos: list[str] | None, oferta: str | None) -> Select:
    """Vendas de um dia de Brasília agrupadas por produto × oferta, maior
    receita primeiro. Mesmos filtros e regras do gráfico, então a soma bate
    com a barra do dia."""
    sub = _vendas_efetivas(dia, dia, produtos, oferta)
    receita = func.sum(sub.c.valor_efetivo)
    return (
        select(
            sub.c.produto,
            sub.c.oferta_codigo,
            sub.c.oferta_nome,
            func.count().label("quantidade"),
            receita.label("receita"),
        )
        .select_from(sub)
        .group_by(sub.c.produto, sub.c.oferta_codigo, sub.c.oferta_nome)
        .order_by(receita.desc(), func.count().desc(), sub.c.produto)
    )


async def ofertas_do_dia(
    db: AsyncSession, dia: date, produtos: list[str] | None, oferta: str | None
) -> list[OfertaVendida]:
    """Drill-down do gráfico 'Receita por dia': quais ofertas venderam no
    dia clicado, respeitando os filtros de produto e oferta da tela."""
    rows = (await db.execute(_stmt_ofertas_do_dia(dia, produtos, oferta))).all()
    return [
        OfertaVendida(
            produto=r.produto,
            oferta_codigo=r.oferta_codigo,
            oferta_nome=r.oferta_nome,
            quantidade=int(r.quantidade),
            receita=Decimal(r.receita),
        )
        for r in rows
    ]


async def por_produto(
    db: AsyncSession,
    inicio: date,
    fim: date,
    produtos: list[str] | None,
    oferta: str | None,
) -> list[ProdutoRanking]:
    sub = _vendas_efetivas(inicio, fim, produtos, oferta)
    stmt = (
        select(
            sub.c.produto.label("produto"),
            func.count().label("quantidade"),
            func.sum(sub.c.valor_efetivo).label("receita"),
        )
        .select_from(sub)
        .group_by(sub.c.produto)
        .order_by(func.sum(sub.c.valor_efetivo).desc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        ProdutoRanking(produto=r.produto, quantidade=r.quantidade, receita=r.receita)
        for r in rows
    ]


async def ofertas_por_produto(
    db: AsyncSession, produto: str, inicio: date, fim: date
) -> list[OfertaBreakdown]:
    """Detalhe das ofertas de UM produto (popup do ranking)."""
    sub = _vendas_efetivas(inicio, fim, [produto], None)
    stmt = (
        select(
            sub.c.oferta_nome,
            sub.c.oferta_codigo,
            func.max(sub.c.valor_efetivo).label("valor_oferta"),
            func.count().label("quantidade"),
            func.sum(sub.c.valor_efetivo).label("receita"),
        )
        .select_from(sub)
        .group_by(sub.c.oferta_nome, sub.c.oferta_codigo)
        .order_by(func.sum(sub.c.valor_efetivo).desc())
    )
    rows = (await db.execute(stmt)).all()

    # Anexa o valor de override cadastrado (se houver) pra cada oferta,
    # pra UI mostrar/editar o valor registrado.
    codigos = [r.oferta_codigo for r in rows if r.oferta_codigo]
    overrides: dict[str, Decimal] = {}
    if codigos:
        ov = (
            await db.execute(
                select(OfertaPreco.oferta_codigo, OfertaPreco.valor).where(
                    OfertaPreco.oferta_codigo.in_(codigos)
                )
            )
        ).all()
        overrides = {codigo: valor for codigo, valor in ov}

    return [
        OfertaBreakdown(
            oferta_nome=r.oferta_nome,
            oferta_codigo=r.oferta_codigo,
            valor_oferta=r.valor_oferta,
            quantidade=r.quantidade,
            receita=r.receita,
            valor_override=overrides.get(r.oferta_codigo) if r.oferta_codigo else None,
        )
        for r in rows
    ]


async def listar(
    db: AsyncSession,
    inicio: date,
    fim: date,
    produtos: list[str] | None,
    oferta: str | None,
    limit: int,
    offset: int,
    plataforma: str | None = None,
) -> list[Venda]:
    """Listagem detalhada (auditoria). Mostra TODAS as vendas do período,
    inclusive recorrências seq>1 e duplicatas — sem dedup, sem override."""
    inicio_dt, fim_dt = _range_utc(inicio, fim)
    stmt = select(Venda).order_by(Venda.data_venda.desc())
    stmt = stmt.where(
        Venda.data_venda >= inicio_dt,
        Venda.data_venda < fim_dt,
        Venda.status == STATUS_FATURADO,
    )
    if produtos:
        stmt = stmt.where(Venda.produto.in_(produtos))
    if oferta:
        stmt = stmt.where(Venda.oferta == oferta)
    if plataforma:
        stmt = stmt.where(Venda.plataforma == plataforma)
    stmt = stmt.offset(offset).limit(limit)
    return list((await db.execute(stmt)).scalars().all())


async def produtos_distintos(db: AsyncSession) -> list[str]:
    """Lista de produtos únicos com vendas aprovadas — alimenta o dropdown."""
    stmt = (
        select(Venda.produto)
        .where(Venda.status == STATUS_FATURADO)
        .distinct()
        .order_by(Venda.produto)
    )
    return [row[0] for row in (await db.execute(stmt)).all()]


# ============================================================
# Escrita
# ============================================================
async def criar_manual(
    db: AsyncSession,
    dados: VendaManualCreate,
    *,
    background_tasks: BackgroundTasks | None = None,
) -> Venda:
    """Cria N vendas manuais (PIX direto, venda avulsa). quantidade>1 vira
    N linhas idênticas (lote). Retorna a última criada. Quando
    `background_tasks` vem, o export pra planilha é enfileirado e não
    bloqueia o response."""
    criadas: list[Venda] = []
    for _ in range(dados.quantidade):
        venda = Venda(
            plataforma="Manual",
            external_id=None,
            produto=dados.produto,
            oferta=dados.oferta,
            oferta_nome=dados.oferta_nome,
            oferta_codigo=dados.oferta_codigo,
            tipo=dados.tipo,
            recorrencia_seq=dados.recorrencia_seq,
            assinatura_id=dados.assinatura_id,
            metodo_pagamento=dados.metodo_pagamento,
            valor=dados.valor,
            status="aprovada",
            comprador_nome=dados.comprador_nome,
            comprador_email=dados.comprador_email,
            data_venda=dados.data_venda,
            payload_bruto=None,
        )
        db.add(venda)
        criadas.append(venda)
    await db.commit()
    assert criadas
    for v in criadas:
        await db.refresh(v)
        if background_tasks is not None:
            background_tasks.add_task(sheets_export_service.exportar, v)
        else:
            await sheets_export_service.exportar(v)
    return criadas[-1]


async def remover(db: AsyncSession, venda_id) -> bool:
    """Remove uma venda por id. Retorna True se removeu, False se não existia."""
    venda = await db.get(Venda, venda_id)
    if not venda:
        return False
    await db.delete(venda)
    await db.commit()
    return True


async def upsert_preco_oferta(db: AsyncSession, dados: OfertaPrecoUpsert) -> OfertaPreco:
    """Cadastra ou atualiza o valor à vista de uma oferta."""
    preco = await db.get(OfertaPreco, dados.oferta_codigo)
    if preco:
        preco.valor = dados.valor
        if dados.oferta_nome:
            preco.oferta_nome = dados.oferta_nome
        preco.atualizado_em = datetime.now(timezone.utc)
    else:
        preco = OfertaPreco(
            oferta_codigo=dados.oferta_codigo,
            oferta_nome=dados.oferta_nome,
            valor=dados.valor,
        )
        db.add(preco)
    await db.commit()
    await db.refresh(preco)
    return preco


async def remover_preco_oferta(db: AsyncSession, oferta_codigo: str) -> bool:
    """Remove o override — a oferta volta a usar o valor da transação."""
    preco = await db.get(OfertaPreco, oferta_codigo)
    if not preco:
        return False
    await db.delete(preco)
    await db.commit()
    return True


# ============================================================
# Duplicadas — listagem paginada + toggle forcar_no_dash
# ============================================================
async def listar_duplicadas(
    db: AsyncSession,
    page: int,
    size: int,
    produtos: list[str] | None = None,
    email: str | None = None,
    inicio: date | None = None,
    fim: date | None = None,
) -> dict:
    """Lista vendas 2ª+ APROVADAS do mesmo (email, oferta_codigo).
    Retorna {items, total, page, size}. Ordena da mais recente pra mais
    antiga.

    Só considera vendas `status='aprovada'` no cálculo do rn — se o
    cliente teve uma cancelada antes de uma aprovada, a aprovada é
    tratada como 1ª compra e NÃO aparece aqui. Duplicada de verdade é
    quando tem 2+ aprovadas no histórico do mesmo email+oferta.

    Filtros (todos opcionais):
      - produtos: lista de produtos
      - email: busca parcial (ILIKE) no comprador_email
      - inicio/fim: filtra data_venda (BRT) da 2ª compra
    O dedup considera SEMPRE o histórico global — os filtros restringem
    só quais 'linhas duplicadas' aparecem na listagem, não o cálculo de
    duplicidade em si."""
    dedup_key = Venda.comprador_email + cast(Venda.oferta_codigo, String)
    rn = (
        func.row_number()
        .over(partition_by=dedup_key, order_by=Venda.data_venda)
        .label("rn")
    )
    # Dedup histórico global entre APROVADAS: canceladas/pendentes/
    # reembolsadas não contam pro rn (não são tentativas de compra
    # bem-sucedidas). Os filtros do usuário vão só na consulta FINAL.
    base = (
        select(
            Venda.id.label("id"),
            Venda.data_venda.label("data_venda"),
            Venda.produto.label("produto"),
            Venda.oferta_nome.label("oferta_nome"),
            Venda.oferta_codigo.label("oferta_codigo"),
            Venda.valor.label("valor"),
            Venda.status.label("status"),
            Venda.plataforma.label("plataforma"),
            Venda.comprador_email.label("comprador_email"),
            Venda.comprador_nome.label("comprador_nome"),
            Venda.forcar_no_dash.label("forcar_no_dash"),
            rn,
        )
        .where(
            Venda.comprador_email.is_not(None),
            Venda.oferta_codigo.is_not(None),
            Venda.status == "aprovada",
        )
        .subquery()
    )

    # Só duplicadas (rn > 1) + filtros do usuário
    filtros = [base.c.rn > 1]
    if produtos:
        filtros.append(base.c.produto.in_(produtos))
    if email:
        filtros.append(base.c.comprador_email.ilike(f"%{email.strip()}%"))
    if inicio:
        inicio_dt = datetime.combine(inicio, time.min, tzinfo=BR_TZ).astimezone(
            timezone.utc
        )
        filtros.append(base.c.data_venda >= inicio_dt)
    if fim:
        fim_dt = datetime.combine(
            fim + timedelta(days=1), time.min, tzinfo=BR_TZ
        ).astimezone(timezone.utc)
        filtros.append(base.c.data_venda < fim_dt)

    filtro_duplicadas = select(base).where(*filtros).subquery()

    total = (
        await db.execute(select(func.count()).select_from(filtro_duplicadas))
    ).scalar_one()

    offset = max(0, (page - 1) * size)
    rows = (
        await db.execute(
            select(filtro_duplicadas)
            .order_by(filtro_duplicadas.c.data_venda.desc())
            .offset(offset)
            .limit(size)
        )
    ).all()

    items = [
        {
            "id": str(r.id),
            "data_venda": r.data_venda,
            "produto": r.produto,
            "oferta_nome": r.oferta_nome,
            "oferta_codigo": r.oferta_codigo,
            "valor": r.valor,
            "status": r.status,
            "plataforma": r.plataforma,
            "comprador_email": r.comprador_email,
            "comprador_nome": r.comprador_nome,
            "forcar_no_dash": r.forcar_no_dash,
        }
        for r in rows
    ]
    return {"items": items, "total": int(total), "page": page, "size": size}


async def atualizar_forcar_no_dash(
    db: AsyncSession, venda_id, forcar: bool
) -> bool:
    """Alterna a flag forcar_no_dash de uma venda. Retorna False se não
    encontrou. Quando forcar=True, essa venda escapa do dedup e SEMPRE
    aparece no dashboard, mesmo sendo 2ª+ compra do mesmo cliente."""
    venda = await db.get(Venda, venda_id)
    if not venda:
        return False
    venda.forcar_no_dash = forcar
    await db.commit()
    return True


# ============================================================
# Helpers
# ============================================================
def _dia_br(data_venda: ColumnElement) -> ColumnElement:
    """Dia de Brasília de um timestamp. O banco roda em UTC: um cast direto
    pra Date jogava as vendas das 21h-23h59 de Brasília no dia seguinte."""
    return cast(func.timezone(BR_TZ.key, data_venda), Date)


def _range_utc(inicio: date, fim: date) -> tuple[datetime, datetime]:
    """Converte YYYY-MM-DD em range [inicio_00_BRT, fim+1_00_BRT) e devolve em
    UTC. O usuário pensa em dias no fuso de Brasília (UTC-3); usar UTC puro
    fazia vendas de 21h-23h59 BRT do dia anterior caírem no "dia seguinte"
    porque viram 00h-03h UTC."""
    inicio_dt = datetime.combine(inicio, time.min, tzinfo=BR_TZ).astimezone(timezone.utc)
    fim_dt = datetime.combine(
        fim + timedelta(days=1), time.min, tzinfo=BR_TZ
    ).astimezone(timezone.utc)
    return inicio_dt, fim_dt
