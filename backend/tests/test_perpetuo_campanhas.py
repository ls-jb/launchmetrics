"""Testes da aba "Campanhas" do perpétuo: leitura dos insights do Meta,
ligação venda → campanha, métricas, cores e a montagem do painel.

Sem banco nem rede: o Meta é um MockTransport e as vendas nascem de
`purchase.origin` nos formatos que chegam de verdade (ver test_origem_venda)."""
import json
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from app.schemas.perpetuo_campanhas import AtribuicaoMeta
from app.services import meta_ads_service as meta
from app.services import perpetuo_campanhas_service as svc
from app.services import vturb_service as vturb
from app.services.meta_ads_service import LinhaInsight
from app.services.origem_venda import extrair_origem
from app.services.perpetuo_campanhas_service import Referencia, VendaCampanha

INICIO, FIM = date(2026, 12, 1), date(2026, 12, 7)
CAMP_A, CAMP_B = "120000000000000001", "120000000000000002"
CONJ_A1, AD_A1X = "120000000000000011", "120000000000000111"
RATOEIRA = "vSt14013e825090476a975a34e76b9dce5f"
CONFIAVEL = Referencia(cpa_medio=Decimal("100"), confiavel=True)


def _venda(origin: dict | None = None, valor: str = "100", front: bool = True) -> VendaCampanha:
    return VendaCampanha(front=front, valor=Decimal(valor), origem=extrair_origem(origin))


def _da_campanha_a(**kw) -> VendaCampanha:
    """Venda com nome|id de campanha, conjunto e anúncio (padrão dos anúncios)."""
    sck = (
        f"utm_source=FB&utm_campaign=[DS] VENDAS 01|{CAMP_A}"
        f"&utm_medium=CONJ ABERTO|{CONJ_A1}&utm_content=AD 07|{AD_A1X}&utm_term=Instagram_Reels"
    )
    return _venda({"sck": sck}, **kw)


def _so_nome(campanha: str, **kw) -> VendaCampanha:
    """Formato antigo: só o nome da campanha, sem id."""
    return _venda({"sck": f"s=Metaads|c={campanha}|m=conj b|co=AD 09|t=Feed"}, **kw)


def _insight(id_: str, nome: str, gasto: str = "0", **kw) -> LinhaInsight:
    return LinhaInsight(id=id_, nome=nome, gasto=Decimal(gasto), **kw)


def _painel(insights, vendas, nivel="campanha", ref=None):
    ref = ref or svc.referencia(vendas, insights)
    return svc.montar_painel(INICIO, FIM, nivel, insights, vendas, ref)


def _por_chave(painel) -> dict:
    return {linha.chave: linha for linha in painel.linhas}


# ============================================================
# Leitura dos insights do Meta
# ============================================================
BRUTA = {
    "campaign_id": CAMP_A,
    "campaign_name": "[DS] VENDAS 01",
    "spend": "350.40",
    "impressions": "20000",
    "inline_link_clicks": "400",
    "actions": [
        {"action_type": "link_click", "value": "410"},
        {"action_type": "landing_page_view", "value": "300"},
        {"action_type": "initiate_checkout", "value": "40"},
        {"action_type": "offsite_conversion.fb_pixel_initiate_checkout", "value": "38"},
        {"action_type": "purchase", "value": "7"},
        {"action_type": "omni_purchase", "value": "8"},
    ],
    "action_values": [
        {"action_type": "purchase", "value": "1379.00"},
        {"action_type": "omni_purchase", "value": "1576.00"},
    ],
}


def test_normaliza_insight_sem_somar_acoes_repetidas():
    linha = meta.normalizar_insight(BRUTA, "campaign")
    assert linha == LinhaInsight(
        id=CAMP_A,
        nome="[DS] VENDAS 01",
        gasto=Decimal("350.40"),
        impressoes=20000,
        cliques=400,
        visualizacoes_pagina=300,
        checkouts=40,  # a versão do pixel (38) é a mesma ação, não soma
        compras=8,  # omni_purchase vem antes de purchase
        valor_compras=Decimal("1576.00"),  # o valor é o da mesma ação
    )


def test_insight_sem_metricas_vira_zero_e_sem_id_e_descartado():
    linha = meta.normalizar_insight({"adset_id": "9", "adset_name": ""}, "adset")
    assert linha == LinhaInsight(id="9", nome="9")
    assert meta.normalizar_insight({"campaign_name": "sem id"}, "campaign") is None


@pytest.fixture
def meta_falso(monkeypatch):
    """Troca a rede por um MockTransport. Devolve a lista de requisições."""

    def _instalar(paginas: list[tuple[int, dict]], token: str | None = "tok"):
        pedidos: list[httpx.Request] = []
        fila = list(paginas)

        def _handler(request: httpx.Request) -> httpx.Response:
            pedidos.append(request)
            status, corpo = fila.pop(0)
            return httpx.Response(status, json=corpo)

        monkeypatch.setattr(meta, "_transport", httpx.MockTransport(_handler))
        if token:
            monkeypatch.setenv("META_ACCESS_TOKEN", token)
        else:
            monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
        return pedidos

    return _instalar


async def test_puxar_insights_pagina_e_filtra_pelo_nome_da_campanha(meta_falso):
    pedidos = meta_falso(
        [
            (200, {"data": [BRUTA], "paging": {"next": "https://graph.facebook.com/proxima?after=x"}}),
            (200, {"data": [{"campaign_id": "5", "campaign_name": "[ARQ] outra", "spend": "9"}]}),
        ]
    )
    linhas = await meta.puxar_insights("123", INICIO, FIM, "campaign", "[ds] vendas")

    assert [l["campaign_id"] for l in linhas] == [CAMP_A]
    assert len(pedidos) == 2
    primeiro = pedidos[0].url
    assert primeiro.path.endswith("/act_123/insights")
    assert primeiro.params["level"] == "campaign"
    assert json.loads(primeiro.params["time_range"]) == {"since": "2026-12-01", "until": "2026-12-07"}
    assert "inline_link_clicks" in primeiro.params["fields"]
    assert "filtering" not in primeiro.params
    assert "access_token" not in pedidos[1].url.params  # a página seguinte usa só o `next`


async def test_puxar_insights_dos_filhos_filtra_pelo_pai(meta_falso):
    pedidos = meta_falso([(200, {"data": []})])
    await meta.puxar_insights("act_123", INICIO, FIM, "ad", None, CAMP_A, CONJ_A1)

    params = pedidos[0].url.params
    assert params["level"] == "ad"
    assert "ad_id" in params["fields"] and "adset_name" in params["fields"]
    assert json.loads(params["filtering"]) == [
        {"field": "campaign.id", "operator": "IN", "value": [CAMP_A]},
        {"field": "adset.id", "operator": "IN", "value": [CONJ_A1]},
    ]


async def test_puxar_insights_erro_vira_mensagem_pronta(meta_falso):
    meta_falso([(400, {"error": {"message": "Unsupported get request."}})])
    with pytest.raises(meta.MetaAdsErro, match="erro 400.*Unsupported get request"):
        await meta.puxar_insights("123", INICIO, FIM)


async def test_erro_do_meta_usa_a_explicacao_em_portugues_e_fecha_a_frase(meta_falso):
    limite = {"message": "Application request limit reached", "code": 4}
    meta_falso([(403, {"error": {**limite, "error_user_msg": "Esse app realizou uma quantidade excessiva de chamadas."}})])
    with pytest.raises(meta.MetaAdsErro, match=r"erro 403\): Esse app realizou .* chamadas\.$"):
        await meta.puxar_insights("123", INICIO, FIM)
    meta_falso([(403, {"error": limite})])
    with pytest.raises(meta.MetaAdsErro, match=r"Application request limit reached\.$"):
        await meta.puxar_insights("123", INICIO, FIM)


async def test_puxar_insights_sem_token_avisa_que_nao_esta_configurado(meta_falso):
    pedidos = meta_falso([], token=None)
    with pytest.raises(meta.MetaNaoConfigurado, match="META_ACCESS_TOKEN"):
        await meta.puxar_insights("123", INICIO, FIM)
    assert pedidos == []


async def test_puxar_ids_ativos_usa_o_relatorio_filtrado_pelo_status(meta_falso):
    pedidos = meta_falso(
        [
            (
                200,
                {
                    "data": [{"campaign_id": CAMP_A, "spend": "10"}],
                    "paging": {"next": "https://graph.facebook.com/proxima?after=x"},
                },
            ),
            (200, {"data": [{"campaign_id": CAMP_B, "spend": "0"}, {"spend": "1"}]}),
        ]
    )
    assert await meta.puxar_ids_ativos("123", INICIO, FIM, "campaign") == sorted([CAMP_A, CAMP_B])
    assert len(pedidos) == 2
    primeiro = pedidos[0].url
    # o relatório, não a listagem /campaigns: essa o Meta recusa com o token do dash
    assert primeiro.path.endswith("/act_123/insights")
    assert (primeiro.params["level"], primeiro.params["fields"]) == ("campaign", "campaign_id,spend")
    assert json.loads(primeiro.params["time_range"]) == {"since": "2026-12-01", "until": "2026-12-07"}
    assert json.loads(primeiro.params["filtering"]) == [
        {"field": "campaign.effective_status", "operator": "IN", "value": ["ACTIVE"]}
    ]


async def test_puxar_ids_ativos_dos_filhos_soma_o_filtro_do_pai(meta_falso):
    pedidos = meta_falso([(200, {"data": [{"ad_id": AD_A1X}]})])
    assert await meta.puxar_ids_ativos("123", INICIO, FIM, "ad", CAMP_A, CONJ_A1) == [AD_A1X]
    assert json.loads(pedidos[0].url.params["filtering"]) == [
        {"field": "campaign.id", "operator": "IN", "value": [CAMP_A]},
        {"field": "adset.id", "operator": "IN", "value": [CONJ_A1]},
        {"field": "ad.effective_status", "operator": "IN", "value": ["ACTIVE"]},
    ]


async def test_puxar_ids_ativos_com_erro_e_sem_token(meta_falso):
    meta_falso([(403, {"error": {"message": "(#200) Provide valid app ID"}})])
    with pytest.raises(meta.MetaAdsErro, match="erro 403"):
        await meta.puxar_ids_ativos("123", INICIO, FIM)
    meta_falso([], token=None)
    with pytest.raises(meta.MetaNaoConfigurado):
        await meta.puxar_ids_ativos("123", INICIO, FIM)


def test_juntar_insights_soma_linhas_repetidas_do_mesmo_id():
    outra_pagina = {**BRUTA, "spend": "49.60", "inline_link_clicks": "100", "actions": []}
    (linha,) = svc.juntar_insights([BRUTA, outra_pagina, {"campaign_name": "sem id"}], "campaign")
    assert (linha.id, linha.nome) == (CAMP_A, "[DS] VENDAS 01")
    assert (linha.gasto, linha.cliques, linha.compras) == (Decimal("400.00"), 500, 8)


# ============================================================
# Venda → campanha
# ============================================================
def test_venda_casa_pelo_id_mesmo_com_nome_diferente_do_meta():
    insights = [_insight(CAMP_A, "[DS] VENDAS 01 - RENOMEADA", "200")]
    linha = _por_chave(_painel(insights, [_da_campanha_a(), _da_campanha_a()]))[CAMP_A]
    assert (linha.vendas_total, linha.no_meta, linha.nome) == (2, True, "[DS] VENDAS 01 - RENOMEADA")


def test_venda_sem_id_casa_pelo_nome_ignorando_caixa_e_espacos():
    insights = [_insight(CAMP_B, "[DS]  Vendas 02", "80")]
    painel = _painel(insights, [_so_nome("[ds] vendas 02")])
    assert _por_chave(painel)[CAMP_B].vendas_total == 1
    assert len(painel.linhas) == 1


def test_nome_cortado_casa_pelo_comeco_quando_so_uma_campanha_comeca_assim():
    insights = [_insight(CAMP_A, "[DS] VENDAS COM NOME MUITO LONGO 01", "50"), _insight(CAMP_B, "[DS] OUTRA", "50")]
    cortada = _venda({"sck": "lm2|s=FB|c=[DS] VENDAS COM NOME MUITO…|co=AD 01"})
    assert _por_chave(_painel(insights, [cortada]))[CAMP_A].vendas_total == 1


def test_nome_cortado_ambiguo_nao_casa_e_vira_linha_propria():
    insights = [
        _insight(CAMP_A, "[DS] VENDAS COM NOME MUITO LONGO 01", "50"),
        _insight(CAMP_B, "[DS] VENDAS COM NOME MUITO LONGO 02", "50"),
    ]
    cortada = _venda({"sck": "lm2|s=FB|c=[DS] VENDAS COM NOME MUITO…|co=AD 01"})
    linhas = _por_chave(_painel(insights, [cortada]))

    assert linhas[CAMP_A].vendas_total == linhas[CAMP_B].vendas_total == 0
    propria = linhas["nome:[ds] vendas com nome muito…"]
    assert (propria.vendas_total, propria.no_meta, propria.id) == (1, False, None)


def test_campanha_que_vendeu_sem_gasto_no_periodo_vira_linha_com_gasto_zero():
    painel = _painel([_insight(CAMP_B, "[DS] OUTRA", "50")], [_da_campanha_a(), _da_campanha_a()])
    linha = _por_chave(painel)[CAMP_A]

    assert (linha.id, linha.nome, linha.canal) == (CAMP_A, "[DS] VENDAS 01", "FB")
    assert (linha.gasto, linha.no_meta, linha.vendas_total) == (Decimal("0"), False, 2)
    assert (linha.roas, linha.cpa, linha.situacao) == (None, Decimal("0"), "lucrativa")
    assert [l.chave for l in painel.linhas] == [CAMP_B, CAMP_A]  # maior gasto primeiro


def test_id_aprendido_numa_venda_junta_a_venda_que_so_trouxe_o_nome():
    """Sem o Meta: uma venda traz nome|id, a outra (formato antigo) só o nome."""
    painel = _painel([], [_da_campanha_a(), _so_nome("[DS] VENDAS 01")])
    assert [(l.chave, l.vendas_total) for l in painel.linhas] == [(CAMP_A, 2)]


def test_vendas_sem_campanha_ficam_fora_separadas_pelo_motivo():
    vendas = [
        _da_campanha_a(),
        _venda({"sck": RATOEIRA, "xcod": RATOEIRA}),
        _venda({"sck": RATOEIRA}, front=False, valor="50"),
        _venda({"sck": "lm2|s=(direto)|p=pagina.com/vsl"}),
        _venda(None),
    ]
    painel = _painel([_insight(CAMP_A, "[DS] VENDAS 01", "100")], vendas)

    assert [(f.motivo, f.vendas_total, f.vendas_front) for f in painel.fora] == [
        ("codigo_externo", 2, 1),
        ("outro_canal", 1, 1),
        ("sem_origem", 1, 1),
    ]
    ratoeira = painel.fora[0]
    assert ratoeira.faturamento_bruto == Decimal("150")
    assert ratoeira.faturamento_liquido == Decimal("142")  # 150 − 4% − R$ 1 × 2


def test_soma_das_linhas_e_do_fora_bate_com_o_total():
    vendas = [
        _da_campanha_a(),
        _da_campanha_a(front=False, valor="47"),
        _so_nome("[DS] VENDAS 02", valor="297"),
        _venda({"sck": "utm_source=whatsapp&utm_campaign=lembrete-carrinho"}),
        _venda({"sck": RATOEIRA}),
        _venda(None, valor="197"),
    ]
    insights = [_insight(CAMP_A, "[DS] VENDAS 01", "300"), _insight(CAMP_B, "[DS] VENDAS 02", "120.50")]
    painel = _painel(insights, vendas)
    partes = [*painel.linhas, *painel.fora]

    assert painel.total.vendas_total == sum(p.vendas_total for p in partes) == 6
    assert painel.total.vendas_front == sum(p.vendas_front for p in partes) == 5
    assert painel.total.faturamento_bruto == sum(p.faturamento_bruto for p in partes) == Decimal("841")
    assert painel.total.gasto == sum(l.gasto for l in painel.linhas) == Decimal("420.50")
    whatsapp = _por_chave(painel)["nome:lembrete-carrinho"]
    assert (whatsapp.canal, whatsapp.gasto) == ("whatsapp", Decimal("0"))


# ============================================================
# Métricas (a mesma conta dos blocos do topo)
# ============================================================
def test_metricas_da_linha():
    insight = _insight(
        CAMP_A, "[DS] VENDAS 01", "50", impressoes=10000, cliques=200, visualizacoes_pagina=150, checkouts=10, compras=3
    )
    vendas = [_da_campanha_a(valor="100"), _da_campanha_a(valor="100", front=False)]
    linha = _por_chave(_painel([insight], vendas))[CAMP_A]

    assert (linha.vendas_front, linha.vendas_total) == (1, 2)
    assert linha.faturamento_bruto == Decimal("200")
    assert linha.faturamento_liquido == Decimal("190")  # 200 − (4% de 200 + R$ 1 × 2)
    custo = Decimal("56.25")  # 50 + 12,5%
    assert linha.roas == Decimal("190") / custo
    assert linha.cpa == custo  # ÷ 1 venda front
    assert linha.gasto == Decimal("50")  # gasto puro, como no gerenciador
    assert (linha.cpc, linha.custo_por_checkout) == (Decimal("0.25"), Decimal("5"))
    assert (linha.ctr, linha.connect_rate) == (Decimal("0.02"), Decimal("0.75"))
    assert linha.compras_meta == 3


def test_linha_sem_cliques_nem_vendas_nao_divide_por_zero():
    linha = _por_chave(_painel([_insight(CAMP_A, "nova", "0")], []))[CAMP_A]
    assert (linha.cpc, linha.ctr, linha.connect_rate, linha.custo_por_checkout) == (None, None, None, None)
    assert (linha.cpa, linha.roas, linha.situacao) == (None, None, "neutra")


# ============================================================
# Cores
# ============================================================
@pytest.mark.parametrize(
    ("vendas", "roas", "custo", "esperado"),
    [
        (3, Decimal("1.4"), Decimal("500"), "lucrativa"),
        (3, Decimal("1"), Decimal("500"), "lucrativa"),
        (2, None, Decimal("0"), "lucrativa"),  # vendeu sem gastar
        (1, Decimal("0.6"), Decimal("500"), "abaixo"),
        (0, Decimal("0"), Decimal("100"), "sem_venda"),  # gastou um CPA médio
        (0, Decimal("0"), Decimal("99.99"), "neutra"),  # ainda não dá pra julgar
        (0, None, Decimal("0"), "neutra"),
    ],
)
def test_cor_da_linha_com_rastreamento_confiavel(vendas, roas, custo, esperado):
    assert svc.classificar(vendas, roas, custo, CONFIAVEL) == esperado


def test_sem_rastreamento_confiavel_so_o_verde_vale():
    incompleto = Referencia(cpa_medio=Decimal("100"), confiavel=False)
    assert svc.classificar(3, Decimal("1.4"), Decimal("500"), incompleto) == "lucrativa"
    assert svc.classificar(1, Decimal("0.6"), Decimal("500"), incompleto) == "neutra"
    assert svc.classificar(0, Decimal("0"), Decimal("900"), incompleto) == "neutra"


def test_sem_o_gasto_do_meta_nenhuma_linha_e_pintada():
    sem_gasto = Referencia(cpa_medio=None, confiavel=True, tem_gasto=False)
    assert svc.classificar(3, None, Decimal("0"), sem_gasto) == "neutra"


def test_sem_venda_front_no_periodo_nao_ha_regua_pra_pintar_de_vermelho():
    sem_regua = Referencia(cpa_medio=None, confiavel=True)
    assert svc.classificar(0, Decimal("0"), Decimal("900"), sem_regua) == "neutra"


def test_painel_com_vendas_so_da_ratoeira_nao_pinta_campanha_de_vermelho():
    """O caso do Arquétipos em dez/2026: quase tudo chega só com o código."""
    vendas = [_venda({"sck": RATOEIRA}) for _ in range(9)] + [_da_campanha_a()]
    insights = [_insight(CAMP_A, "[DS] VENDAS 01", "100"), _insight(CAMP_B, "[DS] VENDAS 02", "900")]
    painel = _painel(insights, vendas)

    assert (painel.cobertura.vendas_identificadas, painel.cobertura.vendas_total) == (1, 10)
    assert (painel.cobertura.pct, painel.cobertura.confiavel) == (Decimal("0.1"), False)
    assert painel.cpa_medio == Decimal("112.5")  # (1000 + 12,5%) ÷ 10 vendas front
    linhas = _por_chave(painel)
    assert linhas[CAMP_B].situacao == "neutra"  # gastou 9 CPAs sem venda identificada
    assert linhas[CAMP_A].situacao == "neutra"  # vendeu 1, mas ROAS < 1 com venda faltando


def test_painel_confiavel_pinta_quem_gastou_um_cpa_sem_vender():
    vendas = [_da_campanha_a() for _ in range(4)] + [_venda({"sck": RATOEIRA})]
    insights = [_insight(CAMP_A, "[DS] VENDAS 01", "100"), _insight(CAMP_B, "[DS] VENDAS 02", "100")]
    painel = _painel(insights, vendas)

    assert (painel.cobertura.pct, painel.cobertura.confiavel) == (Decimal("0.8"), True)
    assert painel.cpa_medio == Decimal("45")  # (200 + 12,5%) ÷ 5
    linhas = _por_chave(painel)
    assert (linhas[CAMP_A].situacao, linhas[CAMP_B].situacao) == ("lucrativa", "sem_venda")
    assert painel.total.situacao == "neutra"  # o total nunca é pintado


def test_periodo_sem_venda_tem_cobertura_cheia():
    painel = _painel([_insight(CAMP_A, "[DS] VENDAS 01", "100")], [])
    assert (painel.cobertura.pct, painel.cobertura.confiavel) == (Decimal("1"), True)
    assert (painel.fora, painel.cpa_medio) == ([], None)


# ============================================================
# O que o Meta marcou (quando o nosso rastreamento não achou venda)
# ============================================================
def _so_ratoeira(quantas: int = 9) -> list[VendaCampanha]:
    """Período em que as vendas chegaram só com o código da Ratoeira."""
    return [_venda({"sck": RATOEIRA}) for _ in range(quantas)]


def _com_compras(id_: str, gasto: str, compras: int, valor: str = "0") -> LinhaInsight:
    return _insight(id_, f"[DS] {id_[-2:]}", gasto, compras=compras, valor_compras=Decimal(valor))


def test_linha_sem_venda_nossa_leva_o_que_o_meta_marcou():
    painel = _painel([_com_compras(CAMP_B, "200", 4, "400")], _so_ratoeira())
    linha = _por_chave(painel)[CAMP_B]

    custo = Decimal("225")  # 200 + 12,5%
    assert linha.atribuicao_meta == AtribuicaoMeta(
        compras=4,
        valor=Decimal("400"),
        faturamento_liquido=Decimal("380"),  # 400 − (4% de 400 + R$ 1 × 4)
        cpa=custo / 4,
        roas=Decimal("380") / custo,
    )
    # os números do nosso rastreamento continuam os reais, e a linha não é pintada
    assert (linha.vendas_total, linha.faturamento_liquido, linha.cpa) == (0, Decimal("0"), None)
    assert linha.situacao == "neutra"
    assert painel.total.atribuicao_meta is None  # o total tem as 9 vendas reais do período


def test_com_rastreamento_confiavel_o_zero_e_de_verdade():
    insights = [_insight(CAMP_A, "[DS] VENDAS 01", "100"), _com_compras(CAMP_B, "100", 4, "400")]
    painel = _painel(insights, [_da_campanha_a() for _ in range(4)])

    assert painel.cobertura.confiavel
    linha = _por_chave(painel)[CAMP_B]
    assert (linha.atribuicao_meta, linha.situacao) == (None, "sem_venda")


def test_linha_com_venda_nossa_nao_troca_pelo_numero_do_meta():
    insights = [_com_compras(CAMP_A, "100", 7, "700"), _com_compras(CAMP_B, "100", 0)]
    linhas = _por_chave(_painel(insights, [*_so_ratoeira(), _da_campanha_a()]))

    assert (linhas[CAMP_A].vendas_total, linhas[CAMP_A].atribuicao_meta) == (1, None)
    assert linhas[CAMP_B].atribuicao_meta is None  # o Meta também não marcou nada


def test_meta_sem_o_valor_das_compras_preenche_so_vendas_e_cpa():
    painel = _painel([_com_compras(CAMP_B, "200", 4)], _so_ratoeira())
    marcado = _por_chave(painel)[CAMP_B].atribuicao_meta

    assert (marcado.compras, marcado.cpa) == (4, Decimal("56.25"))  # 225 ÷ 4
    assert (marcado.valor, marcado.faturamento_liquido, marcado.roas) == (None, None, None)


def test_total_do_filtro_sem_venda_nossa_soma_o_que_o_meta_marcou():
    insights = [_com_compras(CAMP_A, "100", 3, "300"), _com_compras(CAMP_B, "100", 2, "200")]
    vendas = _so_ratoeira()
    ref = svc.referencia(vendas, insights)
    ativas = svc.montar_painel(
        INICIO, FIM, "campanha", insights, vendas, ref, None, {CAMP_A, CAMP_B}, "ativas"
    )

    marcado = ativas.total.atribuicao_meta
    assert (ativas.total.vendas_total, marcado.compras, marcado.valor) == (0, 5, Decimal("500"))
    assert marcado.compras == sum(l.atribuicao_meta.compras for l in ativas.linhas)


def test_conjuntos_de_campanha_sem_venda_nossa_tambem_levam_o_numero_do_meta():
    incompleto = Referencia(cpa_medio=Decimal("100"), confiavel=False)
    painel = _painel([_com_compras(CONJ_A1, "60", 2, "200")], [], nivel="conjunto", ref=incompleto)

    assert painel.linhas[0].atribuicao_meta.compras == 2
    assert painel.total.atribuicao_meta.compras == 2


# ============================================================
# Filhos (conjuntos e anúncios)
# ============================================================
def test_conjuntos_da_campanha_e_vendas_sem_conjunto_identificado():
    escopo = [_da_campanha_a(), _da_campanha_a(), _venda({"sck": f"lm2|s=FB|ci={CAMP_A}"})]
    insights = [_insight(CONJ_A1, "CONJ ABERTO", "60"), _insight("120000000000000012", "CONJ LAL", "40")]
    painel = _painel(insights, escopo, nivel="conjunto", ref=CONFIAVEL)

    assert [(l.chave, l.vendas_total, l.expansivel) for l in painel.linhas] == [
        (CONJ_A1, 2, True),
        ("120000000000000012", 0, True),
        (svc.CHAVE_NAO_IDENTIFICADO, 1, False),
    ]
    assert painel.linhas[-1].nome == "Conjunto não identificado"
    assert painel.fora == []
    assert (painel.total.vendas_total, painel.total.gasto) == (3, Decimal("100"))
    assert (painel.cobertura.vendas_identificadas, painel.cobertura.confiavel) == (2, False)


def test_anuncios_nao_abrem_e_casam_pelo_id_do_anuncio():
    painel = _painel([_insight(AD_A1X, "AD 07 - vídeo", "30")], [_da_campanha_a()], nivel="anuncio", ref=CONFIAVEL)
    (linha,) = painel.linhas
    assert (linha.chave, linha.vendas_total, linha.expansivel) == (AD_A1X, 1, False)


@pytest.mark.parametrize(
    ("nivel", "campanha", "conjunto"),
    [("conjunto", None, None), ("conjunto", "  ", None), ("anuncio", CAMP_A, None), ("anuncio", None, CONJ_A1)],
)
def test_abrir_filhos_sem_dizer_o_pai_e_erro(nivel, campanha, conjunto):
    with pytest.raises(ValueError, match="informe a campanha"):
        svc.pais_do_nivel(nivel, campanha, conjunto)


def test_pais_do_nivel():
    assert svc.pais_do_nivel("campanha", "ignorado", None) == []
    assert svc.pais_do_nivel("conjunto", CAMP_A, None) == [CAMP_A]
    assert svc.pais_do_nivel("anuncio", CAMP_A, f" {CONJ_A1} ") == [CAMP_A, CONJ_A1]


# ============================================================
# Ativas e desativadas
# ============================================================
def test_status_da_linha():
    ativos = {CAMP_A}
    assert svc.status_da_linha(CAMP_A, True, ativos) == "ativa"
    assert svc.status_da_linha(CAMP_B, True, ativos) == "desativada"  # gastou no período e não está no ar
    assert svc.status_da_linha(CAMP_B, False, ativos) is None  # sem gasto no período: o relatório não diz nada
    assert svc.status_da_linha(None, False, ativos) is None  # a venda trouxe só o nome
    assert svc.status_da_linha(CAMP_A, True, None) is None  # o Meta não informou


def test_filtro_de_status_lista_e_soma_so_as_linhas_dele():
    insights = [_insight(CAMP_A, "[DS] VENDAS 01", "100"), _insight(CAMP_B, "[DS] PAUSADA", "40")]
    vendas = [_da_campanha_a(), _so_nome("[DS] PAUSADA"), _venda({"sck": RATOEIRA})]
    ativos = {CAMP_A}
    ref = svc.referencia(vendas, insights)

    def _com(filtro):
        return svc.montar_painel(INICIO, FIM, "campanha", insights, vendas, ref, None, ativos, filtro)

    todas, ativas, desativadas = _com("todas"), _com("ativas"), _com("desativadas")

    assert {l.chave: l.status for l in todas.linhas} == {CAMP_A: "ativa", CAMP_B: "desativada"}
    assert (todas.filtro_status, todas.status_ok) == ("todas", True)
    assert (todas.total.vendas_total, len(todas.fora)) == (3, 1)  # bate com o topo

    assert [l.chave for l in ativas.linhas] == [CAMP_A]
    assert (ativas.total.gasto, ativas.total.vendas_total, ativas.fora) == (Decimal("100"), 1, [])
    assert [l.chave for l in desativadas.linhas] == [CAMP_B]
    assert (desativadas.total.gasto, desativadas.total.vendas_total) == (Decimal("40"), 1)
    assert ativas.cobertura == todas.cobertura  # o aviso de rastreamento é do período inteiro


def test_sem_status_do_meta_o_filtro_nao_e_aplicado():
    insights = [_insight(CAMP_A, "[DS] VENDAS 01", "100")]
    painel = svc.montar_painel(
        INICIO, FIM, "campanha", insights, [_da_campanha_a()], CONFIAVEL, None, None, "ativas"
    )
    assert (painel.filtro_status, painel.status_ok) == ("todas", False)
    assert [(l.chave, l.status) for l in painel.linhas] == [(CAMP_A, None)]


def test_filtro_sem_nenhuma_linha_mantem_o_total_com_gasto_zero():
    insights = [_insight(CAMP_A, "[DS] VENDAS 01", "100")]
    painel = svc.montar_painel(
        INICIO, FIM, "campanha", insights, [], CONFIAVEL, None, {CAMP_A}, "desativadas"
    )
    assert (painel.linhas, painel.total.gasto, painel.total.no_meta) == ([], Decimal("0"), True)


# ============================================================
# Orquestração (banco e Meta falsos)
# ============================================================
class _BancoFalso:
    def __init__(self, perp):
        self._perp = perp

    async def get(self, _modelo, _id):
        return self._perp


@pytest.fixture
def cenario(monkeypatch):
    """Perpétuo com 2 contas do Meta, vendas fixas e cache em memória.
    `chamadas` guarda cada ida ao Meta: (conta, nível, filtro, campanha, conjunto);
    `chamadas_ativos`, cada pergunta de quem está ativo: (conta, nível, campanha, conjunto).
    `periodos` e `janelas_ativos` guardam as datas pedidas; `ttls`, a validade de cada chave."""
    perp = SimpleNamespace(
        data_inicio=INICIO,
        meta_ad_account_id="111",
        meta_filtro_nome="[DS]",
        meta_contas_extras=[{"ad_account_id": "222", "filtro_nome": None}],
    )
    estado = SimpleNamespace(
        db=_BancoFalso(perp),
        perp=perp,
        vendas=[_da_campanha_a(), _da_campanha_a(), _venda({"sck": RATOEIRA})],
        respostas={},
        chamadas=[],
        ativos={},
        chamadas_ativos=[],
        cache={},
        erro=None,
        erro_ativos=None,
        contas_com_erro=set(),
        periodos=[],
        janelas_ativos=[],
        ttls={},
    )

    async def _contexto(_db, _id):
        return SimpleNamespace(ofertas={"x": None})

    async def _vendas(_db, _ctx, _inicio, _fim):
        return estado.vendas

    async def _puxar(conta, inicio, fim, nivel, filtro, campanha_id, conjunto_id):
        estado.chamadas.append((conta, nivel, filtro, campanha_id, conjunto_id))
        estado.periodos.append((conta, inicio, fim))
        if estado.erro:
            raise estado.erro
        if conta in estado.contas_com_erro:
            raise meta.MetaAdsErro("O Meta não respondeu. Tente de novo em instantes.")
        return estado.respostas.get((conta, nivel), [])

    async def _ativos(conta, inicio, fim, nivel, campanha_id, conjunto_id):
        estado.chamadas_ativos.append((conta, nivel, campanha_id, conjunto_id))
        estado.janelas_ativos.append((inicio, fim))
        if estado.erro_ativos:
            raise estado.erro_ativos
        return estado.ativos.get((conta, nivel), [])

    async def _ler(_db, chaves):
        return {c: estado.cache[c] for c in chaves if c in estado.cache}

    async def _gravar(_db, itens, ttl):
        estado.cache.update(itens)
        estado.ttls.update({chave: ttl for chave in itens})

    monkeypatch.setattr(svc.luzi_dados_service, "carregar_contexto", _contexto)
    monkeypatch.setattr(svc, "carregar_vendas", _vendas)
    monkeypatch.setattr(svc.meta_ads_service, "puxar_insights", _puxar)
    monkeypatch.setattr(svc.meta_ads_service, "puxar_ids_ativos", _ativos)
    monkeypatch.setattr(svc.cache_externo, "ler", _ler)
    monkeypatch.setattr(svc.cache_externo, "gravar", _gravar)
    return estado


async def test_painel_junta_as_contas_e_reaproveita_o_cache(cenario):
    cenario.respostas[("111", "campaign")] = [BRUTA]
    cenario.respostas[("222", "campaign")] = [{"campaign_id": CAMP_B, "campaign_name": "extra", "spend": "10"}]

    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM)
    de_novo = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM)

    assert cenario.chamadas == [("111", "campaign", "[DS]", None, None), ("222", "campaign", None, None, None)]
    assert painel == de_novo
    assert (painel.meta_ok, painel.aviso, painel.total.no_meta) == (True, None, True)
    assert [(l.chave, l.vendas_total) for l in painel.linhas] == [(CAMP_A, 2), (CAMP_B, 0)]
    assert painel.total.gasto == Decimal("360.40")
    assert painel.fora[0].motivo == "codigo_externo"


async def test_meta_fora_do_ar_devolve_so_as_vendas_com_aviso(cenario):
    cenario.erro = meta.MetaAdsErro("O Meta não respondeu. Tente de novo em instantes.")
    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM)

    assert painel.meta_ok is False
    assert painel.aviso == "O Meta não respondeu. Tente de novo em instantes. Mostrando só as vendas."
    assert [(l.chave, l.nome, l.no_meta, l.vendas_total) for l in painel.linhas] == [
        (CAMP_A, "[DS] VENDAS 01", False, 2)
    ]
    assert painel.linhas[0].situacao == "neutra"  # vendeu, mas sem o gasto não dá pra dizer que se pagou
    assert painel.total.no_meta is False  # a tela mostra traço, não R$ 0,00
    assert cenario.cache == {}  # erro não vai pro cache


def test_pedacos_do_periodo_separam_o_passado_de_hoje():
    hoje = date(2026, 12, 11)
    ontem, inicio = date(2026, 12, 10), date(2026, 8, 27)
    assert svc.pedacos_do_periodo(inicio, hoje, hoje) == [(inicio, ontem), (hoje, hoje)]
    assert svc.pedacos_do_periodo(hoje, hoje, hoje) == [(hoje, hoje)]  # só hoje
    assert svc.pedacos_do_periodo(inicio, ontem, hoje) == [(inicio, ontem)]  # só passado


async def test_periodo_com_hoje_guarda_o_passado_por_mais_tempo(cenario, monkeypatch):
    monkeypatch.setattr(svc, "hoje_br", lambda: FIM)
    monkeypatch.setattr(vturb, "hoje_br", lambda: FIM)
    cenario.perp.meta_contas_extras = None
    cenario.respostas[("111", "campaign")] = [{"campaign_id": CAMP_A, "campaign_name": "[DS] VENDAS 01", "spend": "10"}]
    ontem = FIM - timedelta(days=1)

    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM)

    assert cenario.periodos == [("111", INICIO, ontem), ("111", FIM, FIM)]
    assert painel.total.gasto == Decimal("20")  # os dois pedaços somam na mesma linha
    assert len(painel.linhas) == 1
    insights = {c: t for c, t in cenario.ttls.items() if c.startswith(svc.PREFIXO_CACHE)}
    assert sorted(insights.values()) == [vturb.TTL_COM_HOJE, vturb.TTL_PASSADO]


async def test_conta_que_falhou_nao_joga_fora_a_resposta_da_outra(cenario):
    cenario.respostas[("111", "campaign")] = [BRUTA]
    cenario.contas_com_erro = {"222"}
    com_falha = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM)
    cenario.contas_com_erro = set()
    depois = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM)

    assert (com_falha.meta_ok, depois.meta_ok) == (False, True)
    # na 2ª vez só a conta que tinha falhado foi de novo ao Meta
    assert [conta for conta, _, _ in cenario.periodos] == ["111", "222", "222"]


async def test_perpetuo_sem_conta_do_meta_nem_chama_o_meta(cenario):
    cenario.perp.meta_ad_account_id = None
    cenario.perp.meta_contas_extras = None
    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM)

    assert cenario.chamadas == []
    assert (painel.meta_ok, painel.total.vendas_total) == (False, 3)
    assert "não tem conta de anúncios do Meta" in painel.aviso


async def test_abrir_campanha_busca_os_conjuntos_dela_e_usa_so_as_vendas_dela(cenario):
    cenario.vendas.append(_so_nome("[DS] OUTRA CAMPANHA"))
    cenario.respostas[("111", "campaign")] = [BRUTA]
    cenario.respostas[("111", "adset")] = [
        {"campaign_id": CAMP_A, "campaign_name": "[DS] VENDAS 01", "adset_id": CONJ_A1, "adset_name": "CONJ ABERTO", "spend": "350.40"}
    ]
    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, "conjunto", CAMP_A)

    assert ("111", "adset", "[DS]", CAMP_A, None) in cenario.chamadas
    assert [(l.chave, l.vendas_total) for l in painel.linhas] == [(CONJ_A1, 2)]
    assert (painel.nivel, painel.total.vendas_total, painel.total.gasto) == ("conjunto", 2, Decimal("350.40"))
    # régua do perpétuo inteiro: (350,40 + 12,5%) ÷ 4 vendas front
    assert painel.cpa_medio == Decimal("394.20") / 4


async def test_abrir_anuncios_filtra_pela_campanha_e_pelo_conjunto(cenario):
    cenario.respostas[("111", "campaign")] = [BRUTA]
    cenario.respostas[("111", "ad")] = [{"ad_id": AD_A1X, "ad_name": "AD 07", "campaign_name": "[DS] VENDAS 01", "spend": "20"}]
    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, "anuncio", CAMP_A, CONJ_A1)

    assert ("111", "ad", "[DS]", CAMP_A, CONJ_A1) in cenario.chamadas
    assert [(l.chave, l.vendas_total, l.expansivel) for l in painel.linhas] == [(AD_A1X, 2, False)]


async def test_campanha_que_so_existe_nas_vendas_abre_sem_ir_ao_meta(cenario):
    cenario.vendas = [_so_nome("lembrete-carrinho"), _so_nome("lembrete-carrinho")]
    chave = "nome:lembrete-carrinho"
    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, "conjunto", chave)

    assert [c[1] for c in cenario.chamadas] == ["campaign", "campaign"]  # só o nível de cima
    assert [(l.nome, l.vendas_total, l.no_meta) for l in painel.linhas] == [("conj b", 2, False)]


async def test_perpetuo_inexistente_devolve_none(cenario, monkeypatch):
    async def _sem_contexto(_db, _id):
        return None

    monkeypatch.setattr(svc.luzi_dados_service, "carregar_contexto", _sem_contexto)
    assert await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM) is None


async def test_status_vem_das_contas_do_perpetuo_e_fica_em_cache(cenario):
    cenario.respostas[("111", "campaign")] = [BRUTA]  # gastou no período e nenhuma conta diz que está ativa

    desativadas = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, status="desativadas")
    ativas = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, status="ativas")

    # uma pergunta por conta; a 2ª vez veio do cache
    assert cenario.chamadas_ativos == [("111", "campaign", None, None), ("222", "campaign", None, None)]
    assert [(l.chave, l.status) for l in desativadas.linhas] == [(CAMP_A, "desativada")]
    assert (desativadas.filtro_status, desativadas.total.vendas_total, desativadas.fora) == ("desativadas", 2, [])
    assert (ativas.linhas, ativas.total.vendas_total) == ([], 0)


async def test_campanha_ativa_agora_entra_no_filtro_das_ativas(cenario):
    cenario.respostas[("111", "campaign")] = [BRUTA]
    cenario.ativos[("111", "campaign")] = [CAMP_A]
    ativas = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, status="ativas")

    assert [(l.chave, l.status) for l in ativas.linhas] == [(CAMP_A, "ativa")]
    assert (ativas.status_ok, ativas.filtro_status) == (True, "ativas")


async def test_quem_esta_ativo_olha_os_ultimos_dias_e_nao_o_periodo_da_tela(cenario):
    cenario.respostas[("111", "campaign")] = [BRUTA]
    await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM)
    await svc.painel_campanhas(cenario.db, uuid4(), INICIO - timedelta(days=30), FIM)

    hoje = svc.hoje_br()
    assert set(cenario.janelas_ativos) == {(hoje - timedelta(days=svc.DIAS_ATIVOS - 1), hoje)}
    assert len(cenario.chamadas_ativos) == 2  # uma por conta: trocar o período reaproveita o cache


async def test_status_dos_conjuntos_filtra_pela_campanha_aberta(cenario):
    cenario.respostas[("111", "campaign")] = [BRUTA]
    cenario.respostas[("111", "adset")] = [
        {"campaign_id": CAMP_A, "campaign_name": "[DS] VENDAS 01", "adset_id": CONJ_A1, "adset_name": "CONJ ABERTO", "spend": "350.40"}
    ]
    cenario.ativos[("111", "adset")] = [CONJ_A1]
    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, "conjunto", CAMP_A)

    assert cenario.chamadas_ativos == [("111", "adset", CAMP_A, None), ("222", "adset", CAMP_A, None)]
    assert [(l.chave, l.status) for l in painel.linhas] == [(CONJ_A1, "ativa")]


async def test_falha_so_no_status_mantem_o_painel_e_ignora_o_filtro(cenario):
    cenario.respostas[("111", "campaign")] = [BRUTA]
    cenario.erro_ativos = meta.MetaAdsErro("O Meta recusou a consulta (erro 403): (#200) Provide valid app ID")
    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, status="ativas")

    assert (painel.meta_ok, painel.aviso) == (True, None)
    assert (painel.status_ok, painel.filtro_status) == (False, "todas")
    assert [(l.chave, l.status) for l in painel.linhas] == [(CAMP_A, None)]


async def test_meta_fora_do_ar_nem_pergunta_o_status(cenario):
    cenario.erro = meta.MetaAdsErro("O Meta não respondeu. Tente de novo em instantes.")
    painel = await svc.painel_campanhas(cenario.db, uuid4(), INICIO, FIM, status="ativas")

    assert cenario.chamadas_ativos == []
    assert (painel.status_ok, painel.filtro_status, len(painel.linhas)) == (False, "todas", 1)
