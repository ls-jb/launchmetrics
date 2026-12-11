"""
Schemas da aba "Campanhas" do perpétuo — gasto do Meta por campanha,
conjunto e anúncio cruzado com as vendas do nosso rastreamento.

Tudo calculado em `perpetuo_campanhas_service` (regras lá).
"""
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.schemas._types import Money

NivelCampanha = Literal["campanha", "conjunto", "anuncio"]

SituacaoLinha = Literal["lucrativa", "abaixo", "sem_venda", "neutra"]
"""Cor da linha: lucrativa = verde (ROAS ≥ 1); abaixo = âmbar (vendeu, ROAS
< 1); sem_venda = vermelho (gastou um CPA médio e não vendeu); neutra = sem
cor (pouco gasto, ou rastreamento incompleto demais pra julgar)."""

MotivoFora = Literal["codigo_externo", "outro_canal", "sem_origem"]

StatusLinha = Literal["ativa", "desativada"]
"""Ativa ou não no Meta AGORA (não no período). Desativada = teve gasto no
período e não está no ar: pausada (por si ou pelo pai), arquivada…"""

FiltroStatus = Literal["todas", "ativas", "desativadas"]


class AtribuicaoMeta(BaseModel):
    """O que o próprio Meta marcou pra linha: atribuição dele, não venda
    nossa. Só vem quando o nosso rastreamento não ligou nenhuma venda à
    linha num período de rastreamento incompleto — a tela mostra no lugar
    do zero, marcado como número do Meta. Nunca entra nas somas."""

    compras: int
    valor: Money | None = None
    """Valor das compras segundo o Meta. None = o Meta não informou."""
    faturamento_liquido: Money | None = None
    """Valor − Taxa Hotmart (4% + R$ 1 por compra), a conta da coluna."""
    cpa: Money | None = None
    """(Gasto + Taxa Meta) ÷ compras do Meta."""
    roas: Money | None = None
    """Líquido ÷ (gasto + Taxa Meta). None sem o valor das compras."""


class LinhaCampanha(BaseModel):
    chave: str
    """Identifica a linha pra abrir os filhos: o id do Meta quando existe;
    senão `nome:<nome>` (a venda trouxe só o nome)."""
    id: str | None = None
    nome: str
    no_meta: bool
    """O Meta devolveu essa linha no período (teve entrega). False = só
    apareceu nas vendas."""
    canal: str | None = None
    """Canal mais comum das vendas — só nas linhas que o Meta não devolveu."""

    # --- Meta
    gasto: Money
    """Valor puro do Meta, igual ao gerenciador (sem os 12,5%)."""
    impressoes: int
    cliques: int
    visualizacoes_pagina: int
    checkouts: int
    compras_meta: int
    cpc: Money | None = None
    """Gasto ÷ cliques no link."""
    ctr: Money | None = None
    """Cliques no link ÷ impressões (0–1)."""
    connect_rate: Money | None = None
    """Visualizações de página ÷ cliques no link (0–1)."""
    custo_por_checkout: Money | None = None

    # --- Nosso rastreamento
    vendas_front: int
    vendas_total: int
    faturamento_bruto: Money
    faturamento_liquido: Money
    """Bruto − Taxa Hotmart (4% + R$ 1 por venda), como nos blocos do topo."""
    cpa: Money | None = None
    """(Gasto + Taxa Meta) ÷ vendas front."""
    roas: Money | None = None
    """Líquido ÷ (gasto + Taxa Meta). None sem gasto."""

    atribuicao_meta: AtribuicaoMeta | None = None
    """Preenchido só quando os campos acima estão zerados por falta de
    rastreamento (ver `AtribuicaoMeta`). Eles continuam com o número real."""

    situacao: SituacaoLinha
    expansivel: bool
    status: StatusLinha | None = None
    """None = o Meta não informou, ou a linha não teve gasto no período (só vendas)."""


class LinhaForaCampanha(BaseModel):
    """Vendas do período que não pertencem a nenhuma campanha."""

    motivo: MotivoFora
    rotulo: str
    vendas_front: int
    vendas_total: int
    faturamento_bruto: Money
    faturamento_liquido: Money


class CoberturaCampanhas(BaseModel):
    """Quanto das vendas do escopo tem origem identificada."""

    vendas_total: int
    vendas_identificadas: int
    pct: Money
    """0–1. Sem venda no período = 1."""
    confiavel: bool
    """False = rastreamento incompleto: a tela avisa e só pinta de verde."""


class PainelCampanhas(BaseModel):
    inicio: date
    fim: date
    nivel: NivelCampanha
    linhas: list[LinhaCampanha]
    total: LinhaCampanha
    """No nível campanha = o perpétuo inteiro (bate com os blocos do topo);
    nos filhos = o pai que foi aberto."""
    fora: list[LinhaForaCampanha] = []
    cobertura: CoberturaCampanhas
    cpa_medio: Money | None = None
    """CPA do perpétuo no período — a régua do vermelho."""
    meta_ok: bool
    aviso: str | None = None
    """Mensagem pronta quando o Meta não respondeu ou não está configurado."""
    status_ok: bool = False
    """O Meta informou quem está ativo. False = filtro por status não vale."""
    filtro_status: FiltroStatus = "todas"
    """Filtro que foi de fato aplicado. Com "ativas"/"desativadas" a lista e
    o total são só dessas linhas, e `fora` vem vazio."""
