"""
Integração com a Meta Marketing API — puxa gasto por dia × campanha.

Autenticação: System User Access Token (env META_ACCESS_TOKEN). Vale pra
sempre, escopo `ads_read`. Vide guia em docs/sprint2-meta.md.

Endpoint usado:
  GET /v21.0/act_{ad_account_id}/insights
      ?level=campaign
      &fields=spend,campaign_name
      &time_increment=1
      &time_range={"since":"YYYY-MM-DD","until":"YYYY-MM-DD"}
      &limit=500

Retorna 1 entrada por (dia × campanha). Como a Meta não permite filtrar
campanha por substring no nome via API REST direto, pegamos tudo e
filtramos localmente em Python (mesmo padrão do MCP).

Além do gasto por dia (sync dos aportes), `puxar_insights` traz as métricas
somadas no período por campanha, conjunto ou anúncio — é o que alimenta a
aba "Campanhas" do perpétuo.
"""
from __future__ import annotations

import json
import logging
import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

import httpx

logger = logging.getLogger(__name__)

API_VERSION = "v21.0"
BASE_URL = f"https://graph.facebook.com/{API_VERSION}"
TIMEOUT_S = 30.0


def _token() -> str | None:
    """Lê o token do env. None = não configurado, sync vira no-op."""
    return (os.getenv("META_ACCESS_TOKEN") or "").strip() or None


async def puxar_gasto_por_dia(
    ad_account_id: str,
    inicio: date,
    fim: date,
    filtro_nome: str | None = None,
) -> dict[date, Decimal]:
    """
    Retorna {dia: gasto_em_reais} agregado das campanhas da ad account.

    Se `filtro_nome` vier, só campanhas cujo nome contenha essa substring
    entram (case insensitive). Se for None, todas as campanhas da conta
    contam.

    Em caso de falha (token ausente, API caiu, etc.), loga e retorna {}.
    Nunca propaga exceção pra não derrubar o sync de outros perpétuos.
    """
    token = _token()
    if not token:
        logger.warning("META_ACCESS_TOKEN não configurado — sync pulado")
        return {}
    if fim < inicio:
        return {}

    # A Meta espera o ad_account_id prefixado com 'act_'
    act_id = ad_account_id if ad_account_id.startswith("act_") else f"act_{ad_account_id}"
    url = f"{BASE_URL}/{act_id}/insights"
    params = {
        "level": "campaign",
        "fields": "spend,campaign_name",
        "time_increment": "1",
        "time_range": f'{{"since":"{inicio.isoformat()}","until":"{fim.isoformat()}"}}',
        "limit": "500",
        "access_token": token,
    }

    filtro = (filtro_nome or "").strip().lower()
    agregado: dict[date, Decimal] = defaultdict(lambda: Decimal("0"))

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as cli:
            # A Meta pagina; segue o cursor até acabar
            while True:
                resp = await cli.get(url, params=params)
                if resp.status_code >= 400:
                    logger.error(
                        "Meta API %s pra %s: %s",
                        resp.status_code, act_id, resp.text[:300],
                    )
                    return {}
                payload = resp.json()
                for linha in payload.get("data") or []:
                    nome = (linha.get("campaign_name") or "").lower()
                    if filtro and filtro not in nome:
                        continue
                    spend = linha.get("spend") or "0"
                    dia_str = linha.get("date_start")
                    if not dia_str:
                        continue
                    try:
                        dia = date.fromisoformat(dia_str)
                        valor = Decimal(str(spend))
                    except (ValueError, TypeError):
                        continue
                    agregado[dia] += valor

                # paginação cursor-based
                proxima = (payload.get("paging") or {}).get("next")
                if not proxima:
                    break
                url = proxima
                params = {}  # query já vem na URL "next"
    except Exception:
        logger.exception("Falha puxando gasto Meta pra %s", act_id)
        return {}

    return dict(agregado)


# ============================================================
# Insights por campanha / conjunto / anúncio (aba "Campanhas")
# ============================================================
NivelMeta = Literal["campaign", "adset", "ad"]

_CAMPOS_NIVEL: dict[str, str] = {
    "campaign": "campaign_id,campaign_name",
    "adset": "campaign_id,campaign_name,adset_id,adset_name",
    "ad": "campaign_id,campaign_name,adset_id,adset_name,ad_id,ad_name",
}
_CAMPOS_METRICAS = "spend,impressions,inline_link_clicks,actions,action_values"

# O Meta devolve a mesma ação com vários nomes (omni_*, pixel, sem prefixo)
# e eles se sobrepõem: vale o primeiro que existir, nunca a soma.
ACOES_PAGINA = ("landing_page_view", "omni_landing_page_view")
ACOES_CHECKOUT = (
    "omni_initiated_checkout",
    "initiate_checkout",
    "offsite_conversion.fb_pixel_initiate_checkout",
)
ACOES_COMPRA = ("omni_purchase", "purchase", "offsite_conversion.fb_pixel_purchase")

_transport: httpx.AsyncBaseTransport | None = None
"""Só os testes trocam (httpx.MockTransport). None = rede de verdade."""


class MetaAdsErro(Exception):
    """Falha ao consultar o Meta — a mensagem já vai pronta pra tela."""


class MetaNaoConfigurado(MetaAdsErro):
    """Falta o META_ACCESS_TOKEN no backend."""


@dataclass(frozen=True)
class LinhaInsight:
    """Uma campanha, conjunto ou anúncio com as métricas somadas no período."""

    id: str
    nome: str
    gasto: Decimal = Decimal("0")
    impressoes: int = 0
    cliques: int = 0
    """Cliques no link (inline_link_clicks)."""
    visualizacoes_pagina: int = 0
    checkouts: int = 0
    compras: int = 0
    """Compras que o próprio Meta atribuiu — só pra comparar com as nossas."""
    valor_compras: Decimal = Decimal("0")
    """Valor dessas compras segundo o Meta (`action_values`). 0 = não informou."""


def _act(ad_account_id: str) -> str:
    """A Meta espera o ad_account_id prefixado com 'act_'."""
    return ad_account_id if ad_account_id.startswith("act_") else f"act_{ad_account_id}"


def _decimal(valor: Any) -> Decimal:
    try:
        return Decimal(str(valor if valor is not None else "0"))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _inteiro(valor: Any) -> int:
    return int(_decimal(valor))


def _valor_da_acao(bruta: dict[str, Any], campo: str, tipos: tuple[str, ...]) -> Decimal:
    """Valor da primeira ação de `tipos` presente em `campo` (0 se nenhuma).
    `campo` = `actions` (quantas vezes) ou `action_values` (quanto valeu)."""
    acoes = bruta.get(campo)
    if not isinstance(acoes, list):
        return Decimal("0")
    valores = {a.get("action_type"): a.get("value") for a in acoes if isinstance(a, dict)}
    for tipo in tipos:
        if tipo in valores:
            return _decimal(valores[tipo])
    return Decimal("0")


def _acao(bruta: dict[str, Any], tipos: tuple[str, ...]) -> int:
    """Quantas vezes a ação aconteceu (0 se não veio)."""
    return int(_valor_da_acao(bruta, "actions", tipos))


def normalizar_insight(bruta: dict[str, Any], nivel: NivelMeta) -> LinhaInsight | None:
    """Linha crua do Meta → LinhaInsight. None quando vem sem id."""
    id_ = str(bruta.get(f"{nivel}_id") or "").strip()
    if not id_:
        return None
    return LinhaInsight(
        id=id_,
        nome=str(bruta.get(f"{nivel}_name") or "").strip() or id_,
        gasto=_decimal(bruta.get("spend")),
        impressoes=_inteiro(bruta.get("impressions")),
        cliques=_inteiro(bruta.get("inline_link_clicks")),
        visualizacoes_pagina=_acao(bruta, ACOES_PAGINA),
        checkouts=_acao(bruta, ACOES_CHECKOUT),
        compras=_acao(bruta, ACOES_COMPRA),
        valor_compras=_valor_da_acao(bruta, "action_values", ACOES_COMPRA),
    )


STATUS_ATIVO = ("ACTIVE",)
"""`effective_status` de quem está no ar agora. Pausado (por si ou pelo pai),
arquivado, excluído, em análise ou com problema de entrega ficam de fora."""


def _params_insights(
    token: str,
    inicio: date,
    fim: date,
    nivel: NivelMeta,
    campanha_id: str | None,
    conjunto_id: str | None,
    so_ativos: bool = False,
) -> dict[str, str]:
    """`so_ativos` = relatório mínimo, só dos itens ativos agora no Meta."""
    campos = f"{nivel}_id,spend" if so_ativos else f"{_CAMPOS_NIVEL[nivel]},{_CAMPOS_METRICAS}"
    params = {
        "level": nivel,
        "fields": campos,
        "time_range": json.dumps({"since": inicio.isoformat(), "until": fim.isoformat()}),
        "limit": "500",
        "access_token": token,
    }
    filtros: list[dict[str, Any]] = [
        {"field": campo, "operator": "IN", "value": [valor]}
        for campo, valor in (("campaign.id", campanha_id), ("adset.id", conjunto_id))
        if valor
    ]
    if so_ativos:
        filtros.append(
            {"field": f"{nivel}.effective_status", "operator": "IN", "value": list(STATUS_ATIVO)}
        )
    if filtros:
        params["filtering"] = json.dumps(filtros)
    return params


def _token_obrigatorio() -> str:
    token = _token()
    if not token:
        raise MetaNaoConfigurado(
            "O token do Meta (META_ACCESS_TOKEN) não está configurado neste servidor."
        )
    return token


def _mensagem_erro(resp: httpx.Response) -> str:
    """Prefere a explicação que o Meta escreve pro usuário (`error_user_msg`,
    já em português) à mensagem técnica."""
    try:
        erro = resp.json().get("error") or {}
    except ValueError:
        erro = {}
    detalhe = str(erro.get("error_user_msg") or erro.get("message") or "").strip()
    base = f"O Meta recusou a consulta (erro {resp.status_code})"
    if not detalhe:
        return f"{base}."
    return f"{base}: {detalhe}" if detalhe.endswith((".", "!", "?")) else f"{base}: {detalhe}."


async def _baixar_paginas(url: str, params: dict[str, str]) -> list[dict[str, Any]]:
    """Segue a paginação do Meta até o fim. Não loga a URL: o `next` leva o token."""
    linhas: list[dict[str, Any]] = []
    proxima: str | None = url
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S, transport=_transport) as cli:
            while proxima:
                resp = await cli.get(proxima, params=params)
                if resp.status_code >= 400:
                    logger.error("Meta API %s: %s", resp.status_code, resp.text[:300])
                    raise MetaAdsErro(_mensagem_erro(resp))
                payload = resp.json()
                linhas.extend(payload.get("data") or [])
                proxima = (payload.get("paging") or {}).get("next")
                params = {}  # a query já vem na URL "next"
    except httpx.HTTPError as e:
        logger.warning("Meta sem resposta: %s", type(e).__name__)
        raise MetaAdsErro("O Meta não respondeu. Tente de novo em instantes.") from e
    return linhas


async def puxar_insights(
    ad_account_id: str,
    inicio: date,
    fim: date,
    nivel: NivelMeta = "campaign",
    filtro_nome: str | None = None,
    campanha_id: str | None = None,
    conjunto_id: str | None = None,
) -> list[dict[str, Any]]:
    """
    Linhas cruas de insights da conta, somadas em [inicio, fim], uma por
    campanha, conjunto ou anúncio (`nivel`). Passe por `normalizar_insight`.

    `filtro_nome` = trecho do nome da CAMPANHA (mesma regra do sync de
    gasto). `campanha_id` / `conjunto_id` restringem aos filhos de um pai.

    Diferente de `puxar_gasto_por_dia`, falha vira `MetaAdsErro`: a tela
    precisa distinguir "o Meta não respondeu" de "não houve gasto".
    """
    token = _token_obrigatorio()
    if fim < inicio:
        return []
    params = _params_insights(token, inicio, fim, nivel, campanha_id, conjunto_id)
    linhas = await _baixar_paginas(f"{BASE_URL}/{_act(ad_account_id)}/insights", params)
    filtro = (filtro_nome or "").strip().lower()
    if not filtro:
        return linhas
    return [l for l in linhas if filtro in (l.get("campaign_name") or "").lower()]


# ============================================================
# Ativo agora (filtro "ativas e desativadas" da aba "Campanhas")
# ============================================================
async def puxar_ids_ativos(
    ad_account_id: str,
    inicio: date,
    fim: date,
    nivel: NivelMeta = "campaign",
    campanha_id: str | None = None,
    conjunto_id: str | None = None,
) -> list[str]:
    """
    Ids dos itens de `nivel` que rodaram em [inicio, fim] e estão ATIVOS
    AGORA no Meta (`STATUS_ATIVO` — o estado atual, não o do período). Use
    uma janela curta e recente: quem não está aqui não está no ar (pausado,
    arquivado, em análise, sem veicular…).

    Sai do relatório de insights com filtro de status, e não da listagem
    `/campaigns`: com o token do dash o Meta recusa a listagem
    ("(#200) Provide valid app ID") e libera o relatório. Falha vira
    `MetaAdsErro`, como em `puxar_insights`.
    """
    token = _token_obrigatorio()
    if fim < inicio:
        return []
    params = _params_insights(token, inicio, fim, nivel, campanha_id, conjunto_id, so_ativos=True)
    linhas = await _baixar_paginas(f"{BASE_URL}/{_act(ad_account_id)}/insights", params)
    campo = f"{nivel}_id"
    return sorted({str(l[campo]) for l in linhas if l.get(campo)})
