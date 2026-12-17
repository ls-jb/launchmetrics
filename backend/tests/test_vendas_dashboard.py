"""Dashboard de vendas geral: dia de Brasília no gráfico e drill-down do dia."""
from datetime import date, datetime, timezone

from sqlalchemy import Column, DateTime, MetaData, Table, select
from sqlalchemy.dialects import postgresql

from app.services import vendas_service as svc


def _compilar(stmt):
    return stmt.compile(dialect=postgresql.dialect())


def test_dia_do_grafico_e_o_dia_de_brasilia_e_nao_o_utc():
    tabela = Table("t", MetaData(), Column("data_venda", DateTime(timezone=True)))
    compilado = _compilar(select(svc._dia_br(tabela.c.data_venda)))
    sql = str(compilado)
    assert "timezone(" in sql and "AS DATE" in sql
    assert "America/Sao_Paulo" in compilado.params.values()


def test_ofertas_do_dia_filtra_so_aquele_dia_de_brasilia():
    params = _compilar(svc._stmt_ofertas_do_dia(date(2026, 12, 15), None, None)).params
    datas = sorted(v for v in params.values() if isinstance(v, datetime))
    # 15/12 00:00 BRT até 16/12 00:00 BRT (exclusivo), em UTC.
    assert datas == [
        datetime(2026, 12, 15, 3, 0, tzinfo=timezone.utc),
        datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc),
    ]


def test_ofertas_do_dia_respeita_filtros_e_regra_de_venda_real():
    sql = str(_compilar(svc._stmt_ofertas_do_dia(date(2026, 12, 15), ["Curso Z"], "Upsell")))
    assert "produto IN" in sql
    assert "vendas.oferta = " in sql
    assert "row_number()" in sql and "ofertas_precos" in sql
    assert "GROUP BY" in sql and "ORDER BY sum(" in sql


def test_ofertas_do_dia_sem_filtro_nao_limita_produto_nem_oferta():
    sql = str(_compilar(svc._stmt_ofertas_do_dia(date(2026, 12, 15), None, None)))
    assert "produto IN" not in sql and "vendas.oferta = " not in sql
