"""Status da venda a partir do evento da Hotmart — pedido de reembolso
(PURCHASE_PROTEST) tira a venda na hora, igual à planilha da equipe."""
from app.services.hotmart_service import STATUS_POR_EVENTO


def test_pedido_de_reembolso_tira_a_venda_na_hora():
    assert STATUS_POR_EVENTO["PURCHASE_PROTEST"] == "reembolsada"


def test_reembolso_e_chargeback_tiram_a_venda():
    assert STATUS_POR_EVENTO["PURCHASE_REFUNDED"] == "reembolsada"
    assert STATUS_POR_EVENTO["PURCHASE_CHARGEBACK"] == "reembolsada"


def test_aprovada_e_completa_contam():
    assert STATUS_POR_EVENTO["PURCHASE_APPROVED"] == "aprovada"
    assert STATUS_POR_EVENTO["PURCHASE_COMPLETE"] == "aprovada"
