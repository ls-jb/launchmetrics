"""
Aba "Campanhas" do perpétuo — um segundo gerenciador de anúncios.

O gasto vem do Meta (insights somados no período) e as vendas vêm do NOSSO
rastreamento (origem que a página grava no checkout → `origem_venda`),
porque a atribuição do gerenciador do Meta não é confiável.

Regras:
- Venda → linha: pelo ID (campanha, conjunto ou anúncio). Sem ID, pelo nome;
  nome cortado pela Hotmart ("…") casa pelo começo, desde que só uma linha
  comece assim. O que não casa com o Meta vira linha própria com gasto zero.
- Vendas sem campanha nenhuma ficam em "fora das campanhas" (só código da
  Ratoeira, outras origens, sem origem) — assim a soma bate com o topo.
- Líquido, ROAS e CPA: a MESMA conta dos blocos do topo
  (`perpetuo_resumo_service`). CPC e custo por checkout usam o gasto puro,
  como o gerenciador.
- Cor: ver `classificar`. Com menos de 80% das vendas identificadas só o
  verde vale — o resto seria julgar campanha com venda faltando.
- Se o Meta falhar (ou faltar token/conta), o painel sai assim mesmo, só
  com as vendas, sem cor nenhuma, e leva um aviso.
- Vendas pelo Meta: com o rastreamento incompleto, a linha com gasto em que
  não achamos venda nenhuma leva junto o que o Meta marcou
  (`atribuicao_meta`), pra tela não ficar em branco. É atribuição do Meta,
  não venda nossa: não entra nas somas nem pinta a linha.
- Ativa / desativada: o estado de AGORA no Meta, não o do período. Ativa =
  ativa no Meta e veiculou nos últimos dias (`DIAS_ATIVOS`); desativada =
  teve gasto no período e não está ativa (pausada, arquivada, sem
  veicular). Com o filtro, a lista e o total são só das linhas dele.
- Peso no Meta: o app tem limite de consultas. No nível campanha o período
  é cortado em passado (guardado 12 h) e hoje (10 min), pra consulta
  pesada não se repetir a cada atualização.

O miolo é de funções puras (sem banco nem rede) — ver os testes.
"""
from __future__ import annotations

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Perpetuo
from app.schemas.perpetuo_campanhas import (
    AtribuicaoMeta,
    CoberturaCampanhas,
    FiltroStatus,
    LinhaCampanha,
    LinhaForaCampanha,
    MotivoFora,
    NivelCampanha,
    PainelCampanhas,
    SituacaoLinha,
    StatusLinha,
)
from app.services import (
    cache_externo,
    luzi_dados_service,
    meta_ads_service,
    perpetuo_service,
)
from app.services.luzi_dados_service import ContextoPerpetuo
from app.services.meta_ads_service import LinhaInsight, MetaAdsErro, NivelMeta
from app.services.origem_venda import SEM_ORIGEM, OrigemVenda, extrair_origem
from app.services.perpetuo_resumo_service import (
    CATEGORIA_FRONT,
    calcular_taxa_hotmart,
    custo_de_midia,
    dividir,
)
from app.services.vturb_service import hoje_br, ttl_janela

NIVEIS: tuple[NivelCampanha, ...] = ("campanha", "conjunto", "anuncio")
_NIVEL_META: dict[str, NivelMeta] = {"campanha": "campaign", "conjunto": "adset", "anuncio": "ad"}
_ROTULO_NIVEL: dict[str, str] = {"campanha": "Campanha", "conjunto": "Conjunto", "anuncio": "Anúncio"}

COBERTURA_MINIMA = Decimal("0.8")
"""Abaixo disso o rastreamento está incompleto demais pra pintar de âmbar/vermelho."""
ROAS_EMPATE = Decimal("1")
"""ROAS a partir do qual a linha pagou o custo de mídia."""

PREFIXO_NOME = "nome:"
CHAVE_NAO_IDENTIFICADO = "nao-identificado"
CHAVE_TOTAL = "total"
RETICENCIAS = "…"
PREFIXO_CACHE = "meta:insights:v2:"  # v2: a resposta guardada traz `action_values`
PREFIXO_CACHE_ATIVOS = "meta:ativos:v2:"
TTL_STATUS = timedelta(minutes=10)
"""Ligar/desligar muda a qualquer hora: o status não fica guardado mais que isso."""
DIAS_ATIVOS = 7
"""Janela (até hoje) em que o item ativo precisa ter veiculado pra contar
como ativo. Curta de propósito: a consulta fica leve e não depende do
período da tela."""
_STATUS_DO_FILTRO: dict[str, StatusLinha] = {"ativas": "ativa", "desativadas": "desativada"}
SO_VENDAS = "Mostrando só as vendas."

ROTULOS_FORA: dict[MotivoFora, str] = {
    "codigo_externo": "Só código da Ratoeira (sem tradução)",
    "outro_canal": "Outras origens, sem campanha (orgânico, direto, e-mail…)",
    "sem_origem": "Sem origem nenhuma",
}

_ZERO = Decimal("0")


# ============================================================
# Estruturas
# ============================================================
@dataclass(frozen=True)
class VendaCampanha:
    """O que a aba precisa de cada venda efetiva do período."""

    front: bool
    valor: Decimal
    """Valor da venda sem juros — a base do Faturamento Bruto do topo."""
    origem: OrigemVenda


@dataclass(frozen=True)
class Referencia:
    """Réguas do perpétuo inteiro no período, usadas pra pintar as linhas."""

    cpa_medio: Decimal | None
    confiavel: bool
    tem_gasto: bool = True
    """False = o Meta não respondeu (ou não há conta de anúncios): sem o
    gasto não dá pra dizer se a linha se pagou, então nada é pintado."""

    def do_escopo(self, confiavel: bool, tem_gasto: bool) -> Referencia:
        """Régua de um painel: o rastreamento precisa ser confiável no
        perpétuo inteiro E no escopo aberto."""
        return Referencia(self.cpa_medio, self.confiavel and confiavel, tem_gasto)


_SEM_REGUA = Referencia(cpa_medio=None, confiavel=False)


@dataclass(frozen=True)
class Indice:
    """Nome normalizado → ids conhecidos com esse nome (Meta + vendas que
    trouxeram nome e id juntos)."""

    nomes: dict[str, frozenset[str]]

    def id_do_nome(self, nome: str) -> str | None:
        """Id dono do nome. Nome cortado ("…") casa pelo começo. None quando
        ninguém casa ou quando mais de um casa (ambíguo)."""
        alvo = _normalizar(nome)
        cortado = alvo.endswith(RETICENCIAS)
        if cortado:
            alvo = alvo.rstrip(RETICENCIAS).strip()
        if not alvo:
            return None
        ids: set[str] = set()
        for conhecido, ids_do_nome in self.nomes.items():
            if conhecido == alvo or (cortado and conhecido.startswith(alvo)):
                ids |= ids_do_nome
        return next(iter(ids)) if len(ids) == 1 else None


# ============================================================
# Venda → linha
# ============================================================
def _normalizar(nome: str) -> str:
    return " ".join(nome.casefold().split())


def _preenchido(texto: str) -> str | None:
    texto = texto.strip()
    return None if not texto or texto == SEM_ORIGEM else texto


def identificacao(venda: VendaCampanha, nivel: NivelCampanha) -> tuple[str | None, str | None]:
    """(id, nome) que a venda traz pra esse nível. None = não veio."""
    o = venda.origem
    id_, nome = {
        "campanha": (o.campanha_id, o.campanha),
        "conjunto": (o.conjunto_id, o.conjunto),
        "anuncio": (o.anuncio_id, o.criativo),
    }[nivel]
    return _preenchido(id_), _preenchido(nome)


def montar_indice(
    insights: list[LinhaInsight], vendas: list[VendaCampanha], nivel: NivelCampanha
) -> Indice:
    nomes: dict[str, set[str]] = defaultdict(set)
    for insight in insights:
        nomes[_normalizar(insight.nome)].add(insight.id)
    for venda in vendas:
        id_, nome = identificacao(venda, nivel)
        if id_ and nome and nome != id_ and not nome.endswith(RETICENCIAS):
            nomes[_normalizar(nome)].add(id_)
    return Indice({nome: frozenset(ids) for nome, ids in nomes.items()})


def chave_da_venda(venda: VendaCampanha, nivel: NivelCampanha, indice: Indice) -> str | None:
    """Linha a que a venda pertence. None = a venda não diz nada desse nível."""
    id_, nome = identificacao(venda, nivel)
    if id_:
        return id_
    if not nome:
        return None
    return indice.id_do_nome(nome) or f"{PREFIXO_NOME}{_normalizar(nome)}"


def agrupar(
    vendas: list[VendaCampanha], nivel: NivelCampanha, indice: Indice
) -> tuple[dict[str, list[VendaCampanha]], list[VendaCampanha]]:
    """({chave da linha: vendas}, vendas sem identificação nesse nível)."""
    grupos: dict[str, list[VendaCampanha]] = defaultdict(list)
    sem: list[VendaCampanha] = []
    for venda in vendas:
        chave = chave_da_venda(venda, nivel, indice)
        if chave is None:
            sem.append(venda)
        else:
            grupos[chave].append(venda)
    return dict(grupos), sem


# ============================================================
# Métricas e cor
# ============================================================
def _faturamento(vendas: list[VendaCampanha]) -> tuple[Decimal, Decimal, int]:
    """(bruto, líquido, vendas front) — a conta dos blocos do topo."""
    bruto = sum((v.valor for v in vendas), _ZERO)
    liquido = bruto - calcular_taxa_hotmart(bruto, len(vendas))
    return bruto, liquido, sum(1 for v in vendas if v.front)


def classificar(
    vendas_total: int, roas: Decimal | None, custo: Decimal, ref: Referencia
) -> SituacaoLinha:
    """Cor da linha. Verde é sempre seguro (as vendas identificadas já pagam
    o custo); âmbar e vermelho só com o rastreamento confiável, porque com
    venda faltando o ROAS da linha está subestimado. Sem o gasto do Meta,
    nenhuma cor."""
    if not ref.tem_gasto:
        return "neutra"
    if vendas_total > 0:
        if roas is None or roas >= ROAS_EMPATE:
            return "lucrativa"
        return "abaixo" if ref.confiavel else "neutra"
    gastou_um_cpa = ref.cpa_medio is not None and custo >= ref.cpa_medio
    return "sem_venda" if ref.confiavel and gastou_um_cpa else "neutra"


def status_da_linha(
    id_: str | None, no_meta: bool, ativos: set[str] | None
) -> StatusLinha | None:
    """Ativa ou desativada no Meta agora. `ativos` = ids ativos que
    veicularam nos últimos dias; None = o Meta não informou. Quem gastou no
    período e não está entre eles é desativada. Linha sem gasto no período
    (só vendas) e fora deles fica sem status: nada diz o que houve com ela."""
    if ativos is None or not id_:
        return None
    if id_ in ativos:
        return "ativa"
    return "desativada" if no_meta else None


def _taxas_do_meta(meta: LinhaInsight) -> dict[str, Decimal | None]:
    """CPC, CTR, connect rate e custo por checkout — com o gasto puro, como
    o gerenciador mostra."""
    return {
        "cpc": dividir(meta.gasto, meta.cliques),
        "ctr": dividir(Decimal(meta.cliques), meta.impressoes),
        "connect_rate": dividir(Decimal(meta.visualizacoes_pagina), meta.cliques),
        "custo_por_checkout": dividir(meta.gasto, meta.checkouts),
    }


def atribuicao_do_meta(
    meta: LinhaInsight, vendas_nossas: int, ref: Referencia
) -> AtribuicaoMeta | None:
    """O que o Meta marcou, pra linha não ficar em branco. Só com o
    rastreamento incompleto e nenhuma venda nossa na linha: com ele
    confiável, zero é zero de verdade (o Meta atribui venda errado). A conta
    é a da linha, trocando as nossas vendas pelas compras do Meta."""
    if ref.confiavel or vendas_nossas or meta.compras <= 0:
        return None
    custo = custo_de_midia(meta.gasto)
    tem_valor = meta.valor_compras > 0
    liquido = (
        meta.valor_compras - calcular_taxa_hotmart(meta.valor_compras, meta.compras)
        if tem_valor
        else None
    )
    return AtribuicaoMeta(
        compras=meta.compras,
        valor=meta.valor_compras if tem_valor else None,
        faturamento_liquido=liquido,
        cpa=dividir(custo, meta.compras),
        roas=dividir(liquido, custo) if liquido is not None else None,
    )


def _linha(
    chave: str,
    nome: str,
    insight: LinhaInsight | None,
    vendas: list[VendaCampanha],
    ref: Referencia,
    *,
    id_: str | None = None,
    canal: str | None = None,
    expansivel: bool = False,
    situacao: SituacaoLinha | None = None,
) -> LinhaCampanha:
    meta = insight or LinhaInsight(id="", nome="")
    bruto, liquido, front = _faturamento(vendas)
    custo = custo_de_midia(meta.gasto)
    roas = dividir(liquido, custo)
    return LinhaCampanha(
        chave=chave,
        id=id_,
        nome=nome,
        no_meta=insight is not None,
        canal=canal,
        gasto=meta.gasto,
        impressoes=meta.impressoes,
        cliques=meta.cliques,
        visualizacoes_pagina=meta.visualizacoes_pagina,
        checkouts=meta.checkouts,
        compras_meta=meta.compras,
        **_taxas_do_meta(meta),
        vendas_front=front,
        vendas_total=len(vendas),
        faturamento_bruto=bruto,
        faturamento_liquido=liquido,
        cpa=dividir(custo, front),
        roas=roas,
        atribuicao_meta=atribuicao_do_meta(meta, len(vendas), ref),
        situacao=situacao or classificar(len(vendas), roas, custo, ref),
        expansivel=expansivel,
    )


def somar_insights(insights: list[LinhaInsight]) -> LinhaInsight:
    return LinhaInsight(
        id="",
        nome="",
        gasto=sum((i.gasto for i in insights), _ZERO),
        impressoes=sum(i.impressoes for i in insights),
        cliques=sum(i.cliques for i in insights),
        visualizacoes_pagina=sum(i.visualizacoes_pagina for i in insights),
        checkouts=sum(i.checkouts for i in insights),
        compras=sum(i.compras for i in insights),
        valor_compras=sum((i.valor_compras for i in insights), _ZERO),
    )


def juntar_insights(brutas: list[dict[str, Any]], nivel: NivelMeta) -> list[LinhaInsight]:
    """Linhas cruas do Meta → uma LinhaInsight por id (soma se repetir)."""
    por_id: dict[str, LinhaInsight] = {}
    for bruta in brutas:
        linha = meta_ads_service.normalizar_insight(bruta, nivel)
        if linha is None:
            continue
        anterior = por_id.get(linha.id)
        if anterior is None:
            por_id[linha.id] = linha
        else:
            soma = somar_insights([anterior, linha])
            por_id[linha.id] = replace(soma, id=linha.id, nome=linha.nome)
    return list(por_id.values())


# ============================================================
# Montagem do painel
# ============================================================
def _nome_das_vendas(chave: str, vendas: list[VendaCampanha], nivel: NivelCampanha) -> str:
    """Nome de uma linha que o Meta não devolveu: o mais comum entre as
    vendas, preferindo os que não vieram cortados."""
    nomes = [nome for _, nome in (identificacao(v, nivel) for v in vendas) if nome]
    inteiros = [n for n in nomes if not n.endswith(RETICENCIAS)]
    candidatos = inteiros or nomes
    if not candidatos:
        return chave
    return Counter(candidatos).most_common(1)[0][0]


def _canal_das_vendas(vendas: list[VendaCampanha]) -> str | None:
    canais = [c for c in (_preenchido(v.origem.canal) for v in vendas) if c]
    return Counter(canais).most_common(1)[0][0] if canais else None


def montar_linhas(
    insights: list[LinhaInsight],
    grupos: dict[str, list[VendaCampanha]],
    nivel: NivelCampanha,
    ref: Referencia,
    ativos: set[str] | None = None,
) -> list[LinhaCampanha]:
    """Uma linha por item do Meta + uma por grupo de vendas que o Meta não
    devolveu (gasto zero). Maior gasto primeiro."""
    expansivel = nivel != "anuncio"
    linhas = [
        _linha(i.id, i.nome, i, grupos.get(i.id, []), ref, id_=i.id, expansivel=expansivel)
        for i in insights
    ]
    do_meta = {i.id for i in insights}
    for chave, vendas in grupos.items():
        if chave in do_meta:
            continue
        linhas.append(
            _linha(
                chave,
                _nome_das_vendas(chave, vendas, nivel),
                None,
                vendas,
                ref,
                id_=None if chave.startswith(PREFIXO_NOME) else chave,
                canal=_canal_das_vendas(vendas),
                expansivel=expansivel,
            )
        )
    ordenadas = sorted(linhas, key=lambda l: (-l.gasto, -l.vendas_total, l.nome))
    return [
        l.model_copy(update={"status": status_da_linha(l.id, l.no_meta, ativos)})
        for l in ordenadas
    ]


def _motivo(venda: VendaCampanha) -> MotivoFora:
    leitura = venda.origem.leitura
    if leitura == "codigo_externo":
        return "codigo_externo"
    return "sem_origem" if leitura == "sem_origem" else "outro_canal"


def linhas_fora(sem_campanha: list[VendaCampanha]) -> list[LinhaForaCampanha]:
    """Vendas sem campanha, separadas pelo motivo (só os que têm venda)."""
    por_motivo: dict[MotivoFora, list[VendaCampanha]] = defaultdict(list)
    for venda in sem_campanha:
        por_motivo[_motivo(venda)].append(venda)
    fora: list[LinhaForaCampanha] = []
    for motivo, rotulo in ROTULOS_FORA.items():
        vendas = por_motivo.get(motivo)
        if not vendas:
            continue
        bruto, liquido, front = _faturamento(vendas)
        fora.append(
            LinhaForaCampanha(
                motivo=motivo,
                rotulo=rotulo,
                vendas_front=front,
                vendas_total=len(vendas),
                faturamento_bruto=bruto,
                faturamento_liquido=liquido,
            )
        )
    return fora


def _identificadas(vendas: list[VendaCampanha]) -> int:
    return sum(1 for v in vendas if v.origem.leitura == "identificada")


def cobertura(total: int, identificadas: int) -> CoberturaCampanhas:
    pct = Decimal(identificadas) / total if total else Decimal("1")
    return CoberturaCampanhas(
        vendas_total=total,
        vendas_identificadas=identificadas,
        pct=pct,
        confiavel=pct >= COBERTURA_MINIMA,
    )


def referencia(vendas: list[VendaCampanha], insights_campanha: list[LinhaInsight]) -> Referencia:
    """Réguas do perpétuo inteiro: CPA médio e se o rastreamento é confiável."""
    custo = custo_de_midia(somar_insights(insights_campanha).gasto)
    front = sum(1 for v in vendas if v.front)
    return Referencia(
        cpa_medio=dividir(custo, front),
        confiavel=cobertura(len(vendas), _identificadas(vendas)).confiavel,
    )


def _recorte(
    linhas: list[LinhaCampanha],
    insights: list[LinhaInsight],
    grupos: dict[str, list[VendaCampanha]],
    filtro: FiltroStatus,
) -> tuple[list[LinhaCampanha], list[LinhaInsight], list[VendaCampanha]]:
    """Só as linhas do filtro (ativas ou desativadas), com os insights e as
    vendas delas — a base do total, que passa a ser a soma do que está na
    lista."""
    alvo = _STATUS_DO_FILTRO[filtro]
    visiveis = [l for l in linhas if l.status == alvo]
    chaves = {l.chave for l in visiveis}
    vendas = [v for l in visiveis for v in grupos.get(l.chave, [])]
    return visiveis, [i for i in insights if i.id in chaves], vendas


def _nao_identificado(nivel: NivelCampanha, sem: list[VendaCampanha]) -> LinhaCampanha:
    """Vendas do pai aberto que não dizem de qual conjunto/anúncio vieram."""
    rotulo = f"{_ROTULO_NIVEL[nivel]} não identificado"
    return _linha(CHAVE_NAO_IDENTIFICADO, rotulo, None, sem, _SEM_REGUA, situacao="neutra")


def _total(
    gasto: LinhaInsight | None, escopo: list[VendaCampanha], ref: Referencia
) -> LinhaCampanha:
    """Linha de total. Nunca é pintada: `ref` só decide se ela leva o número
    do Meta (ver `atribuicao_do_meta`)."""
    return _linha(CHAVE_TOTAL, "Total", gasto, escopo, ref, situacao="neutra")


def montar_painel(
    inicio: date,
    fim: date,
    nivel: NivelCampanha,
    insights: list[LinhaInsight],
    escopo: list[VendaCampanha],
    ref_global: Referencia,
    aviso: str | None = None,
    ativos: set[str] | None = None,
    filtro: FiltroStatus = "todas",
) -> PainelCampanhas:
    """`escopo` = vendas do perpétuo (nível campanha) ou do pai aberto. `ativos` =
    ids ativos agora no Meta; None = não informado, e o filtro não vale."""
    topo = nivel == "campanha"
    grupos, sem = agrupar(escopo, nivel, montar_indice(insights, escopo, nivel))
    cob = cobertura(len(escopo), _identificadas(escopo) if topo else len(escopo) - len(sem))
    ref = ref_global.do_escopo(cob.confiavel, tem_gasto=aviso is None)
    linhas = montar_linhas(insights, grupos, nivel, ref, ativos)
    tem_meta = bool(insights)  # sem nada do Meta o total mostra traço, não R$ 0,00
    filtro = filtro if ativos is not None else "todas"
    if filtro != "todas":
        linhas, insights, escopo = _recorte(linhas, insights, grupos, filtro)
        sem = []  # venda fora das campanhas não tem status: sai da lista e do total
    elif sem and not topo:
        linhas.append(_nao_identificado(nivel, sem))
    gasto_total = somar_insights(insights) if tem_meta else None
    return PainelCampanhas(
        inicio=inicio,
        fim=fim,
        nivel=nivel,
        linhas=linhas,
        total=_total(gasto_total, escopo, ref),
        fora=linhas_fora(sem) if topo else [],
        cobertura=cob,
        cpa_medio=ref.cpa_medio,
        meta_ok=aviso is None,
        aviso=aviso,
        status_ok=ativos is not None,
        filtro_status=filtro,
    )


# ============================================================
# Banco e Meta
# ============================================================
async def carregar_vendas(
    db: AsyncSession, ctx: ContextoPerpetuo, inicio: date, fim: date
) -> list[VendaCampanha]:
    """Vendas efetivas do perpétuo em [inicio, fim] — mesma regra de venda
    real e mesmo valor (`valor_venda`) dos blocos do topo."""
    if not ctx.ofertas:
        return []
    inicio_dt, fim_dt = perpetuo_service._range_utc(inicio, fim)
    sub = perpetuo_service.vendas_efetivas_detalhadas_subquery(
        list(ctx.ofertas), inicio_dt, fim_dt
    )
    rows = (
        await db.execute(select(sub.c.oferta_codigo, sub.c.valor_venda, sub.c.origin))
    ).all()
    return [
        VendaCampanha(
            front=_categoria(ctx, r.oferta_codigo) == CATEGORIA_FRONT,
            valor=Decimal(r.valor_venda),
            origem=extrair_origem(r.origin),
        )
        for r in rows
    ]


def _categoria(ctx: ContextoPerpetuo, oferta_codigo: str) -> str:
    oferta = ctx.ofertas.get(oferta_codigo)
    return oferta.categoria if oferta else "Outros"


def pedacos_do_periodo(inicio: date, fim: date, hoje: date) -> list[tuple[date, date]]:
    """Separa o passado (não muda mais: fica 12 h guardado) do dia de hoje
    (10 min). Sem isso um período longo que inclui hoje iria inteiro ao Meta
    a cada 10 minutos — a consulta pesada que estoura o limite do app."""
    if inicio < hoje <= fim:
        return [(inicio, hoje - timedelta(days=1)), (hoje, fim)]
    return [(inicio, fim)]


_Pedido = tuple[tuple[str, str | None], date, date]
"""((conta, trecho do nome), de, até) — uma ida ao Meta."""


@dataclass
class FonteMeta:
    """Busca os insights (com cache). Se o Meta falhar, guarda o aviso e
    passa a devolver vazio — o painel sai só com as vendas."""

    db: AsyncSession
    pares: list[tuple[str, str | None]]
    """(conta de anúncios, trecho do nome da campanha) — principal + extras."""
    inicio: date
    fim: date
    aviso: str | None = None

    async def insights(self, nivel: NivelCampanha, pais: list[str]) -> list[LinhaInsight]:
        """`pais` = chaves das linhas abertas acima (campanha, conjunto).
        Pai que não é id do Meta não tem filhos no Meta."""
        if self.aviso or any(not pai.isdigit() for pai in pais):
            return []
        nivel_meta = _NIVEL_META[nivel]
        try:
            brutas = await self._brutas(nivel_meta, pais)
        except MetaAdsErro as e:
            self.aviso = f"{e} {SO_VENDAS}"
            return []
        return juntar_insights(brutas, nivel_meta)

    async def _brutas(self, nivel_meta: NivelMeta, pais: list[str]) -> list[dict[str, Any]]:
        campanha_id = pais[0] if pais else None
        conjunto_id = pais[1] if len(pais) > 1 else None
        # só a consulta da conta inteira (nível campanha) pesa a ponto de valer o corte
        pedacos = [(self.inicio, self.fim)]
        if not pais:
            pedacos = pedacos_do_periodo(self.inicio, self.fim, hoje_br())
        pedidos: dict[str, _Pedido] = {
            self._chave(par, nivel_meta, pais, de, ate): (par, de, ate)
            for par in self.pares
            for de, ate in pedacos
        }
        blocos = await cache_externo.ler(self.db, list(pedidos))
        faltando = [(chave, pedido) for chave, pedido in pedidos.items() if chave not in blocos]
        respostas = await asyncio.gather(
            *(
                meta_ads_service.puxar_insights(
                    conta, de, ate, nivel_meta, filtro, campanha_id, conjunto_id
                )
                for _, ((conta, filtro), de, ate) in faltando
            ),
            return_exceptions=True,
        )
        blocos.update(await self._guardar(faltando, respostas))
        return [linha for bloco in blocos.values() for linha in bloco]

    async def _guardar(
        self, faltando: list[tuple[str, _Pedido]], respostas: list[Any]
    ) -> dict[str, Any]:
        """Guarda o que o Meta respondeu (passado: 12 h; hoje: 10 min) e
        devolve. Se alguma consulta falhou, guarda as outras antes de subir
        o erro: na próxima tentativa só falta a que falhou."""
        por_ttl: dict[timedelta, dict[str, Any]] = defaultdict(dict)
        for (chave, (_, _, ate)), resposta in zip(faltando, respostas):
            if not isinstance(resposta, BaseException):
                por_ttl[ttl_janela(ate)][chave] = resposta
        for ttl, itens in por_ttl.items():
            await cache_externo.gravar(self.db, itens, ttl)
        erro = next((r for r in respostas if isinstance(r, BaseException)), None)
        if erro is not None:
            raise erro
        return {chave: bloco for itens in por_ttl.values() for chave, bloco in itens.items()}

    async def ativos(self, nivel: NivelCampanha, pais: list[str]) -> set[str] | None:
        """Ids do nível ativos agora no Meta e que veicularam nos últimos
        `DIAS_ATIVOS` dias (campanhas das contas do perpétuo, ou filhos do
        pai aberto). Não depende do período da tela. None = o Meta não
        informou (fora do ar, pai que não é id do Meta, erro): as linhas
        ficam sem status."""
        if self.aviso or any(not pai.isdigit() for pai in pais):
            return None
        nivel_meta = _NIVEL_META[nivel]
        campanha_id = pais[0] if pais else None
        conjunto_id = pais[1] if len(pais) > 1 else None
        hoje = hoje_br()
        desde = hoje - timedelta(days=DIAS_ATIVOS - 1)
        sufixo = "|".join([nivel_meta, *pais])
        contas = sorted({conta for conta, _ in self.pares})
        chaves = {f"{PREFIXO_CACHE_ATIVOS}{conta}|{sufixo}": conta for conta in contas}
        em_cache = await cache_externo.ler(self.db, list(chaves))
        faltando = [(chave, conta) for chave, conta in chaves.items() if chave not in em_cache]
        try:
            respostas = await asyncio.gather(
                *(
                    meta_ads_service.puxar_ids_ativos(
                        conta, desde, hoje, nivel_meta, campanha_id, conjunto_id
                    )
                    for _, conta in faltando
                )
            )
        except MetaAdsErro:
            return None
        novos = {chave: resposta for (chave, _), resposta in zip(faltando, respostas)}
        await cache_externo.gravar(self.db, novos, TTL_STATUS)
        return {id_ for bloco in (*em_cache.values(), *novos.values()) for id_ in bloco}

    def _chave(
        self,
        par: tuple[str, str | None],
        nivel_meta: NivelMeta,
        pais: list[str],
        de: date,
        ate: date,
    ) -> str:
        conta, filtro = par
        partes = [
            conta,
            (filtro or "").strip().lower(),
            de.isoformat(),
            ate.isoformat(),
            nivel_meta,
            *pais,
        ]
        return PREFIXO_CACHE + "|".join(partes)


def _fonte_meta(db: AsyncSession, perp: Perpetuo, inicio: date, fim: date) -> FonteMeta:
    pares = perpetuo_service._pares_meta(perp)
    aviso = None
    if not pares:
        aviso = f"Este perpétuo não tem conta de anúncios do Meta configurada. {SO_VENDAS}"
    return FonteMeta(db=db, pares=pares, inicio=inicio, fim=fim, aviso=aviso)


def pais_do_nivel(
    nivel: NivelCampanha, campanha: str | None, conjunto: str | None
) -> list[str]:
    """Chaves dos pais que o nível exige. ValueError (mensagem pronta) se faltar."""
    exigidos = {"campanha": [], "conjunto": [campanha], "anuncio": [campanha, conjunto]}[nivel]
    pais = [pai.strip() for pai in exigidos if pai and pai.strip()]
    if len(pais) != len(exigidos):
        raise ValueError(
            "Pra abrir os conjuntos informe a campanha; pra abrir os anúncios, "
            "a campanha e o conjunto."
        )
    return pais


async def _descer(
    fonte: FonteMeta, vendas: list[VendaCampanha], pais: list[str]
) -> tuple[list[VendaCampanha], Referencia | None]:
    """Refaz a atribuição nos níveis de cima pra chegar nas vendas do pai
    aberto (os insights desses níveis já estão no cache). Devolve também a
    régua do perpétuo, calculada no nível campanha."""
    escopo, ref = vendas, None
    for posicao, chave_pai in enumerate(pais):
        nivel_pai = NIVEIS[posicao]
        insights = await fonte.insights(nivel_pai, pais[:posicao])
        if posicao == 0:
            ref = referencia(vendas, insights)
        grupos, _ = agrupar(escopo, nivel_pai, montar_indice(insights, escopo, nivel_pai))
        escopo = grupos.get(chave_pai, [])
    return escopo, ref


async def painel_campanhas(
    db: AsyncSession,
    perpetuo_id: UUID,
    inicio: date | None = None,
    fim: date | None = None,
    nivel: NivelCampanha = "campanha",
    campanha: str | None = None,
    conjunto: str | None = None,
    status: FiltroStatus = "todas",
) -> PainelCampanhas | None:
    """Painel de um nível. None = perpétuo não existe. ValueError = faltou
    dizer qual pai abrir. `status` filtra as linhas do nível pedido."""
    pais = pais_do_nivel(nivel, campanha, conjunto)
    perp = await db.get(Perpetuo, perpetuo_id)
    ctx = await luzi_dados_service.carregar_contexto(db, perpetuo_id)
    if perp is None or ctx is None:
        return None
    inicio, fim = inicio or perp.data_inicio, fim or hoje_br()
    vendas = await carregar_vendas(db, ctx, inicio, fim)
    fonte = _fonte_meta(db, perp, inicio, fim)
    escopo, ref = await _descer(fonte, vendas, pais)
    insights = await fonte.insights(nivel, pais)
    if ref is None:
        ref = referencia(vendas, insights)
    ativos = await fonte.ativos(nivel, pais)
    return montar_painel(inicio, fim, nivel, insights, escopo, ref, fonte.aviso, ativos, status)
