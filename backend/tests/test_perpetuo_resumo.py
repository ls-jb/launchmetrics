"""Blocos do topo do perpétuo — vendas reais do Arquétipos da Riqueza em
24/11/2026 (72 vendas). Mesma conta da planilha de lucro diário: Taxa
Hotmart = 4% do bruto + R$ 1 por venda. Sem banco."""
from decimal import Decimal
from uuid import uuid4

from app.schemas.perpetuo import OfertaDetalhe
from app.services.perpetuo_resumo_service import montar_resumo

CUSTO_ANUNCIOS = Decimal("12326.39")


def _oferta(categoria: str, qtd: int, liquido: str, valor: str, bruto: str) -> OfertaDetalhe:
    return OfertaDetalhe(
        id=uuid4(),
        oferta_codigo=f"cod-{categoria}",
        categoria=categoria,  # type: ignore[arg-type]
        quantidade=qtd,
        receita=Decimal(valor),
        faturamento_liquido=Decimal(liquido),
        valor_vendas=Decimal(valor),
        faturamento_bruto=Decimal(bruto),
    )


def _ofertas_24_11() -> list[OfertaDetalhe]:
    # liquido = repasse real da Hotmart (com afiliados); bruto = com juros.
    # Nenhum dos dois entra no resumo: só qtd e valor das vendas.
    return [
        _oferta("Principal", 59, "16201.25", "17209.16", "18596.48"),
        _oferta("Upsell", 7, "4208.42", "4391.06", "4941.42"),
        _oferta("UpUpsell", 2, "376.24", "394.00", "424.52"),
        _oferta("Downsell", 4, "1088.48", "1138.00", "1248.52"),
    ]


def test_bruto_e_o_valor_das_vendas_sem_juros_do_parcelamento():
    r = montar_resumo(_ofertas_24_11(), CUSTO_ANUNCIOS)
    assert r.faturamento_bruto == Decimal("23132.22")  # e não 25.210,94 (com juros)
    assert r.vendas_total == 72


def test_taxa_hotmart_e_4_por_cento_mais_1_real_por_venda():
    r = montar_resumo(_ofertas_24_11(), CUSTO_ANUNCIOS)
    assert r.taxas_hotmart == Decimal("997.29")  # 925,29 (4%) + 72 × R$ 1
    assert r.faturamento_liquido == Decimal("22134.93")
    assert r.faturamento_bruto - r.taxas_hotmart == r.faturamento_liquido


def test_comissao_de_afiliado_nao_e_descontada():
    # Venda de afiliado: a Hotmart repassou R$ 198,88, mas o dash usa só
    # 4% + R$ 1 → 297 − 12,88 = 284,12.
    r = montar_resumo([_oferta("Principal", 1, "198.88", "297.00", "297.00")], Decimal("0"))
    assert r.taxas_hotmart == Decimal("12.88")
    assert r.faturamento_liquido == Decimal("284.12")


def test_taxas_e_impostos():
    r = montar_resumo(_ofertas_24_11(), CUSTO_ANUNCIOS)
    assert r.taxa_meta == Decimal("1540.80")  # 12,5% do gasto
    assert r.taxa_empresa == Decimal("1371.74")  # 5,93% do bruto 23.132,22
    assert r.impostos_totais == Decimal("2912.54")


def test_custo_total_nao_desconta_a_taxa_hotmart_de_novo():
    r = montar_resumo(_ofertas_24_11(), CUSTO_ANUNCIOS)
    assert r.custo_total == Decimal("15238.93")  # anúncios + impostos
    assert r.resultado == Decimal("6896.00")


def test_resultado_bate_com_a_planilha():
    # Planilha: bruto − investimento − taxa Meta − 4% − taxa empresa − R$ 1/venda
    r = montar_resumo(_ofertas_24_11(), CUSTO_ANUNCIOS)
    planilha = (
        r.faturamento_bruto
        - r.custo_anuncios
        - r.taxa_meta
        - Decimal("925.29")
        - r.taxa_empresa
        - r.vendas_total
    )
    assert r.resultado == planilha


def test_roas_cpa_e_ticket_usam_anuncios_mais_taxa_meta_e_vendas_front():
    r = montar_resumo(_ofertas_24_11(), CUSTO_ANUNCIOS)
    assert r.vendas_front == 59
    assert round(r.roas, 2) == Decimal("1.60")  # 22.134,93 / 13.867,19
    assert round(r.cpa, 2) == Decimal("235.04")  # 13.867,19 / 59
    assert round(r.ticket_medio, 2) == Decimal("375.17")  # 22.134,93 / 59


def test_por_categoria_na_ordem_do_funil_e_soma_o_liquido():
    r = montar_resumo(_ofertas_24_11(), CUSTO_ANUNCIOS)
    assert [(e.categoria, e.quantidade, e.valor) for e in r.por_categoria] == [
        ("Principal", 59, Decimal("16461.79")),  # 17.209,16 − 688,37 − 59
        ("Upsell", 7, Decimal("4208.42")),
        ("UpUpsell", 2, Decimal("376.24")),
        ("Downsell", 4, Decimal("1088.48")),
    ]
    assert sum(e.valor for e in r.por_categoria) == r.faturamento_liquido


def test_filtro_de_categorias_mantem_o_custo_de_anuncios_inteiro():
    r = montar_resumo(_ofertas_24_11(), CUSTO_ANUNCIOS, {"Principal"})
    assert r.faturamento_liquido == Decimal("16461.79")
    assert r.vendas_total == 59
    assert r.custo_anuncios == CUSTO_ANUNCIOS
    assert r.taxa_meta == Decimal("1540.80")
    assert r.taxa_empresa == Decimal("1020.50")  # 5,93% de 17.209,16
    assert [e.categoria for e in r.por_categoria] == ["Principal"]


def test_sem_custo_e_sem_venda_front_nao_divide_por_zero():
    r = montar_resumo([_oferta("Upsell", 1, "100", "100", "100")], Decimal("0"))
    assert r.roas is None
    assert r.cpa is None
    assert r.ticket_medio is None
    assert r.resultado == Decimal("89.07")  # 100 − 5 (Hotmart) − 5,93 (empresa)


def test_perpetuo_sem_ofertas():
    r = montar_resumo([], Decimal("500"))
    assert r.faturamento_liquido == Decimal("0")
    assert r.taxas_hotmart == Decimal("0")
    assert r.resultado == Decimal("-562.50")  # 500 + 12,5%
    assert r.por_categoria == []


def test_vendas_internacionais_contadas():
    front = _oferta("Principal", 36, "9828.34", "10000.00", "10500.00")
    front.quantidade_internacional = 1
    upsell = _oferta("Upsell", 3, "1668.36", "1743.00", "1900.00")
    r = montar_resumo([front, upsell], Decimal("5000"))
    assert r.vendas_internacionais == 1
    assert r.faturamento_liquido == Decimal("11234.28")  # 11.743 − 469,72 − 39
