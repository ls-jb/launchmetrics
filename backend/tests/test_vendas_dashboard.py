"""Dashboard de vendas geral: dia de Brasília no gráfico."""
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
