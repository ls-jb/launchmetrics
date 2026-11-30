"""Status da venda a partir do evento da Hotmart — disputa conta como venda
até o reembolso sair."""
from decimal import Decimal

from app.models.venda import Venda
from app.services.hotmart_service import STATUS_POR_EVENTO, _atualizar


def _venda(status: str) -> Venda:
    return Venda(
        plataforma="Hotmart",
        produto="Arquétipos da Riqueza",
        valor=Decimal("297.00"),
        status=status,
    )


def _dados(evento: str) -> dict:
    return {"status": STATUS_POR_EVENTO[evento], "payload_bruto": {"event": evento}}


def test_disputa_mantem_a_venda_aprovada():
    venda = _venda("aprovada")
    _atualizar(venda, _dados("PURCHASE_PROTEST"), "PURCHASE_PROTEST")
    assert venda.status == "aprovada"


def test_reembolso_depois_da_disputa_tira_a_venda():
    venda = _venda("aprovada")
    _atualizar(venda, _dados("PURCHASE_PROTEST"), "PURCHASE_PROTEST")
    _atualizar(venda, _dados("PURCHASE_REFUNDED"), "PURCHASE_REFUNDED")
    assert venda.status == "reembolsada"


def test_chargeback_tira_a_venda():
    venda = _venda("aprovada")
    _atualizar(venda, _dados("PURCHASE_CHARGEBACK"), "PURCHASE_CHARGEBACK")
    assert venda.status == "reembolsada"


def test_disputa_fora_de_ordem_nao_desfaz_reembolso():
    venda = _venda("reembolsada")
    _atualizar(venda, _dados("PURCHASE_PROTEST"), "PURCHASE_PROTEST")
    assert venda.status == "reembolsada"
