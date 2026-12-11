"""
Blocos do topo do perpétuo (estrutura no estilo Ratoeira Ads).

Função pura: recebe as métricas por oferta (já calculadas no período) e o
custo de anúncios, devolve todos os blocos. Sem banco — fácil de testar.

Regras (mesma conta da planilha de lucro diário da equipe):
- Faturamento Bruto = valor das vendas (preço cobrado pela oferta), SEM os
  juros do parcelamento — os juros ficam com a Hotmart, nunca são receita.
- Taxa Hotmart = 4% do Bruto + R$ 1 por venda. Fixa de propósito: comissão
  de afiliado NÃO é descontada (decisão da equipe — afiliação que já devia
  ter caído). Por isso o líquido daqui não é o repasse real da Hotmart.
- Faturamento Líquido = Bruto − Taxa Hotmart.
- A Taxa Hotmart já saiu do líquido, por isso NÃO entra no Custo Total
  (senão desconta 2x).
- Taxa Meta (12,5%) incide sobre o gasto em anúncios; Taxa Empresa (5,93%)
  sobre o Faturamento Bruto.
- ROAS e CPA usam Anúncios + Taxa Meta (mesma base de custo da Ratoeira);
  a Taxa Empresa reduz só o Resultado.
- Front = categoria "Principal". CPA e Ticket Médio são por venda front.
"""
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from app.schemas.perpetuo import OfertaDetalhe, ResumoEtapa, ResumoPerpetuo

TAXA_META = Decimal("0.125")
"""Imposto sobre o gasto em anúncios da Meta."""
TAXA_EMPRESA = Decimal("0.0593")
"""Imposto da empresa sobre o valor das vendas."""
TAXA_HOTMART_PCT = Decimal("0.04")
TAXA_HOTMART_FIXA = Decimal("1")
"""Taxa da Hotmart: 4% do valor da venda + R$ 1 por venda."""

CATEGORIA_FRONT = "Principal"
ORDEM_CATEGORIAS: tuple[str, ...] = (
    "Principal",
    "Order Bump",
    "Upsell",
    "UpUpsell",
    "Downsell",
    "Downsell 2",
    "Outros",
)

_CENTAVO = Decimal("0.01")
_ZERO = Decimal("0")


def _centavos(valor: Decimal) -> Decimal:
    return valor.quantize(_CENTAVO, rounding=ROUND_HALF_UP)


def dividir(numerador: Decimal, denominador: Decimal | int) -> Decimal | None:
    """Divisão que devolve None quando não dá pra calcular (custo ou vendas 0)."""
    if not denominador:
        return None
    return Decimal(numerador) / Decimal(denominador)


def _somar(ofertas: Iterable[OfertaDetalhe], campo: str) -> Decimal:
    return sum((Decimal(getattr(o, campo)) for o in ofertas), _ZERO)


def calcular_taxa_hotmart(bruto: Decimal, vendas: int) -> Decimal:
    """4% do bruto (arredondado no total, como a planilha) + R$ 1 por venda."""
    return _centavos(bruto * TAXA_HOTMART_PCT) + TAXA_HOTMART_FIXA * vendas


def custo_de_midia(custo_anuncios: Decimal) -> Decimal:
    """Anúncios + Taxa Meta — a base de custo do ROAS e do CPA."""
    return custo_anuncios + _centavos(custo_anuncios * TAXA_META)


def _liquido(ofertas: list[OfertaDetalhe]) -> tuple[Decimal, Decimal, int]:
    """(bruto, taxa Hotmart, qtd de vendas) de um grupo de ofertas."""
    bruto = _somar(ofertas, "valor_vendas")
    vendas = sum(o.quantidade for o in ofertas)
    return bruto, calcular_taxa_hotmart(bruto, vendas), vendas


def _por_categoria(ofertas: list[OfertaDetalhe]) -> list[ResumoEtapa]:
    """Vendas e valor líquido por etapa do funil, na ordem do funil. Só as
    categorias que existem nas ofertas (mesmo com 0 venda no período)."""
    etapas: list[ResumoEtapa] = []
    for categoria in ORDEM_CATEGORIAS:
        da_categoria = [o for o in ofertas if o.categoria == categoria]
        if not da_categoria:
            continue
        bruto, taxa, vendas = _liquido(da_categoria)
        etapas.append(
            ResumoEtapa(
                categoria=categoria,  # type: ignore[arg-type]
                quantidade=vendas,
                valor=bruto - taxa,
            )
        )
    return etapas


def montar_resumo(
    ofertas: list[OfertaDetalhe],
    custo_anuncios: Decimal,
    categorias: set[str] | None = None,
) -> ResumoPerpetuo:
    """Monta os blocos. `categorias` = filtro "Considerar" da tela (None =
    todas). Vendas/faturamento/Taxa Empresa respeitam o filtro; anúncios e
    Taxa Meta são sempre o total do perpétuo."""
    ativas = [o for o in ofertas if categorias is None or o.categoria in categorias]
    bruto, taxa_hotmart, vendas_total = _liquido(ativas)
    liquido = bruto - taxa_hotmart
    custo_anuncios = Decimal(custo_anuncios)

    taxa_meta = _centavos(custo_anuncios * TAXA_META)
    taxa_empresa = _centavos(bruto * TAXA_EMPRESA)
    custo_midia = custo_anuncios + taxa_meta
    custo_total = custo_midia + taxa_empresa
    vendas_front = sum(o.quantidade for o in ativas if o.categoria == CATEGORIA_FRONT)

    return ResumoPerpetuo(
        faturamento_liquido=liquido,
        faturamento_bruto=bruto,
        taxas_hotmart=taxa_hotmart,
        custo_anuncios=custo_anuncios,
        taxa_meta=taxa_meta,
        taxa_empresa=taxa_empresa,
        impostos_totais=taxa_meta + taxa_empresa,
        custo_total=custo_total,
        resultado=liquido - custo_total,
        roas=dividir(liquido, custo_midia),
        cpa=dividir(custo_midia, vendas_front),
        ticket_medio=dividir(liquido, vendas_front),
        vendas_front=vendas_front,
        vendas_total=vendas_total,
        vendas_internacionais=sum(o.quantidade_internacional for o in ativas),
        liquido_internacional=_somar(ativas, "liquido_internacional"),
        pct_taxa_hotmart=TAXA_HOTMART_PCT,
        taxa_hotmart_por_venda=TAXA_HOTMART_FIXA,
        pct_taxa_meta=TAXA_META,
        pct_taxa_empresa=TAXA_EMPRESA,
        por_categoria=_por_categoria(ativas),
    )
