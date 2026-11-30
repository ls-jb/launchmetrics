"""Schemas dos Perpétuos."""
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas._types import Money
from app.schemas.lancamento import MetaContaExtra


# ============================================================
# Categoria de oferta (heurística pelo nome — mesma do guru_service)
# ============================================================
Categoria = Literal[
    "Principal",
    "Order Bump",
    "Upsell",
    "UpUpsell",
    "Downsell",
    "Downsell 2",
    "Outros",
]


PREFIXO_APPS_SCRIPT = "https://script.google.com/"


# ============================================================
# Cadastro
# ============================================================
class PerpetuoCreate(BaseModel):
    nome: str = Field(..., min_length=1, max_length=200)
    data_inicio: date
    investimento: Money | None = Field(default=0, ge=0)
    """Legacy — mantido pra compat com chamadores antigos. Hoje o
    investimento real vem dos aportes."""


class PerpetuoUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=200)
    data_inicio: date | None = None
    investimento: Money | None = Field(default=None, ge=0)
    meta_ad_account_id: str | None = Field(default=None, max_length=64)
    meta_filtro_nome: str | None = Field(default=None, max_length=200)
    meta_contas_extras: list[MetaContaExtra] | None = None
    planilha_url: str | None = Field(default=None, max_length=500)
    """URL do Web App do Apps Script (termina em /exec). Vazio/null desliga."""

    @field_validator("planilha_url")
    @classmethod
    def _validar_planilha_url(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if not v:
            return None
        if not v.startswith(PREFIXO_APPS_SCRIPT):
            raise ValueError(
                "Use a URL do Web App do Apps Script "
                f"(começa com {PREFIXO_APPS_SCRIPT}), não a URL da planilha."
            )
        return v


class OfertaCreate(BaseModel):
    """Adiciona uma oferta ao perpétuo. Se categoria for None, o backend
    cai na heurística pelo nome (Principal/Order Bump/etc)."""

    oferta_codigo: str = Field(..., min_length=1, max_length=200)
    oferta_nome: str | None = Field(default=None, max_length=200)
    categoria: Categoria | None = None


class OfertaUpdate(BaseModel):
    """Atualiza uma oferta do perpétuo. Só os campos ENVIADOS mudam
    (exclude_unset). categoria=None limpa a categoria explícita — volta à
    heurística; funil/descricao vazios limpam; oculta=None é ignorado."""

    categoria: Categoria | None = None
    funil: str | None = Field(default=None, max_length=60)
    descricao: str | None = Field(default=None, max_length=500)
    oculta: bool | None = None


# ============================================================
# Leitura
# ============================================================
class PerpetuoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nome: str
    data_inicio: date
    investimento: Money = 0  # type: ignore[assignment]
    meta_ad_account_id: str | None = None
    meta_filtro_nome: str | None = None
    meta_contas_extras: list[MetaContaExtra] | None = None
    planilha_url: str | None = None


class ReenvioPlanilhaResponse(BaseModel):
    """Resultado do reenvio do histórico de vendas pra planilha."""

    enviadas: int


class PerpetuoOfertaResponse(BaseModel):
    """Linha simples de oferta cadastrada (sem métricas)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    oferta_codigo: str
    oferta_nome: str | None = None
    categoria: Categoria | None = None
    funil: str | None = None
    descricao: str | None = None
    oculta: bool = False


class OfertaDetalhe(BaseModel):
    """Oferta cadastrada + métricas no período filtrado."""

    id: UUID
    """ID da linha em perpetuos_ofertas (pra remover)."""
    oferta_codigo: str
    oferta_nome: str | None = None
    produto: str | None = None
    """Nome do produto da oferta (vem da tabela vendas)."""
    categoria: Categoria
    """Categoria heurística pelo nome (Principal / Upsell / etc)."""
    funil: str | None = None
    """Funil que liga ofertas — a tela agrupa os cards por ele."""
    descricao: str | None = None
    """Explicação livre mostrada no '?' do card."""
    oculta: bool = False
    """Some da tela, mas continua somando nos totais."""
    quantidade: int
    receita: Money
    """Receita pelo preço da oferta (override de ofertas_precos). Usada nos
    cards de oferta e gráficos; os blocos do topo usam os campos abaixo."""
    faturamento_liquido: Money = Decimal("0")  # type: ignore[assignment]
    """O que a Hotmart repassa (commissions PRODUCER) — já sem taxa da
    Hotmart e afiliado. Sem o dado real, estimativa 4% + R$ 1."""
    faturamento_bruto: Money = Decimal("0")  # type: ignore[assignment]
    """O que o cliente pagou (full_price, com juros do parcelamento)."""
    valor_vendas: Money = Decimal("0")  # type: ignore[assignment]
    """Preço pago pela oferta (sem juros). Base da Taxa Empresa e das
    Taxas Hotmart (valor_vendas − líquido)."""
    preco_oferta: Money | None = None
    """Preço cadastrado da oferta (ofertas_precos). None = não cadastrado."""
    quantidade_internacional: int = 0
    """Vendas pagas em outra moeda (a Hotmart não soma no total em reais)."""
    liquido_internacional: Money = Decimal("0")  # type: ignore[assignment]
    """Líquido dessas vendas, já convertido pra BRL pela Hotmart."""


class PontoVendaCategoria(BaseModel):
    """Ponto do gráfico diário — 1 linha por (dia × categoria).
    Investimento do dia vem em ponto separado pra simplificar o frontend."""

    dia: date
    categoria: Categoria
    quantidade: int
    receita: Money


class OfertaDoDia(BaseModel):
    """Uma oferta que teve venda em um dia específico. Alimenta o
    drill-down do gráfico (clicar na barra → ver detalhes do dia)."""

    produto: str
    oferta_nome: str | None
    oferta_codigo: str | None
    categoria: Categoria
    quantidade: int
    receita: Money


class PontoInvestimentoDia(BaseModel):
    """Ponto de investimento por dia (soma dos aportes do dia)."""

    dia: date
    valor: Money


class AporteCreate(BaseModel):
    """Aporte de investimento de um dia. valor é em R$, podendo ser zero."""

    dia: date
    valor: Money = Field(..., ge=0)
    descricao: str | None = Field(default=None, max_length=200)


class AporteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dia: date
    valor: Money
    descricao: str | None = None


class ResumoEtapa(BaseModel):
    """Vendas de uma etapa do funil (Front, Upsell 1, Downsell 2...)."""

    categoria: Categoria
    quantidade: int
    valor: Money
    """Faturamento líquido da etapa."""


class ResumoPerpetuo(BaseModel):
    """Blocos do topo do perpétuo (estilo Ratoeira Ads). Calculado em
    perpetuo_resumo_service.montar_resumo — ver as regras lá."""

    faturamento_liquido: Money
    faturamento_bruto: Money
    taxas_hotmart: Money
    """4% do bruto + R$ 1 por venda. Já sai do líquido, não entra no custo."""
    custo_anuncios: Money
    taxa_meta: Money
    taxa_empresa: Money
    impostos_totais: Money
    custo_total: Money
    """Anúncios + impostos totais."""
    resultado: Money
    roas: Money | None = None
    """Líquido ÷ (anúncios + Taxa Meta). None sem custo."""
    cpa: Money | None = None
    """(Anúncios + Taxa Meta) ÷ vendas front. None sem venda front."""
    ticket_medio: Money | None = None
    """Líquido ÷ vendas front."""
    vendas_front: int
    vendas_total: int
    vendas_internacionais: int = 0
    """Vendas pagas em dólar/euro dentro do Faturamento Líquido."""
    liquido_internacional: Money = Decimal("0")  # type: ignore[assignment]
    """Parte do Faturamento Líquido que veio dessas vendas (em BRL). O
    total em reais do relatório da Hotmart = líquido − essa parte."""
    pct_taxa_hotmart: Money
    taxa_hotmart_por_venda: Money
    pct_taxa_meta: Money
    pct_taxa_empresa: Money
    por_categoria: list[ResumoEtapa] = []


class PerpetuoCompleto(BaseModel):
    """Tudo que a tela de detalhe precisa, JÁ FILTRADO pelo período
    passado em inicio/fim (default = data_inicio..hoje)."""

    perpetuo: PerpetuoResponse

    # janela considerada (pra UI mostrar)
    inicio: date
    fim: date

    # ofertas cadastradas, com métricas no período
    ofertas: list[OfertaDetalhe] = []

    # aportes do perpétuo (todos — pra UI gerenciar; não filtrados)
    aportes: list[AporteResponse] = []

    # totais no período (pra os 4 KPIs)
    investimento_total: Money = 0  # type: ignore[assignment]
    receita_total: Money = 0  # type: ignore[assignment]
    quantidade_total: int = 0

    # blocos do topo (respeitam o filtro de categorias da tela)
    resumo: ResumoPerpetuo | None = None
