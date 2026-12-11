"""Testes do leitor de origem da venda (`purchase.origin` da Hotmart).

Os exemplos reproduzem os formatos que chegam de verdade no webhook, com os
nomes de campanha trocados quando necessário. Os formatos antigos (xcod JSON
e UTMify) continuam cobertos em test_luzi_dados.py.
"""
import json

import pytest

from app.services.origem_venda import (
    LIMITE_HOTMART,
    SEM_ORIGEM,
    SEPARADOR_UTMIFY,
    OrigemVenda,
    extrair_origem,
)

CODIGO_RATOEIRA = "vSt14013e825090476a975a34e76b9dce5f"
SCK_QUERY = (
    "utm_source=FB"
    "&amp;utm_medium=00 - [BR] [M-25-55] ABERTO ADV|120249793132810480"
    "&amp;utm_campaign=[ALM] [DIREÇÃO-SUAVE] [VENDAS] [VSL] [08.10.26] 02|120249793132690480"
    "&amp;utm_content=AD11FS - VID - Criativo 7|120249793132790480"
    "&amp;utm_term=Instagram_Reels"
)
SCK_PIPE = (
    "s=Metaads|c=DR | ARQUETIPOS | VENDAS | ASC | Teste aberto 05 - 2708"
    "|m=abert-adv — Cópia|co=DR_ARQ_AD0015_NEW_V1|t=Instagram_Feed"
)


def _no_limite(prefixo: str, final: str) -> str:
    """Monta um texto que termina em `final` exatamente no limite da Hotmart."""
    enchimento = "x" * (LIMITE_HOTMART + 1 - len(prefixo) - len(final))
    return prefixo + enchimento + final


# ============================================================
# sck em querystring (Direção Suave)
# ============================================================
def test_sck_querystring_completo_com_codigo_da_ratoeira_no_xcod():
    origem = extrair_origem({"sck": SCK_QUERY, "xcod": CODIGO_RATOEIRA})
    assert origem.canal == "FB"
    assert origem.campanha == "[ALM] [DIREÇÃO-SUAVE] [VENDAS] [VSL] [08.10.26] 02"
    assert origem.campanha_id == "120249793132690480"
    assert origem.conjunto == "00 - [BR] [M-25-55] ABERTO ADV"
    assert origem.conjunto_id == "120249793132810480"
    assert origem.criativo == "AD11FS - VID - Criativo 7"
    assert origem.anuncio_id == "120249793132790480"
    assert origem.posicionamento == "Instagram_Reels"
    assert origem.codigo_externo is True
    assert origem.leitura == "identificada"


def test_sck_querystring_cortado_no_id_descarta_o_id_e_mantem_o_nome():
    sck = _no_limite("utm_source=FB&utm_campaign=", "|120250130942590480&utm_content=AD22FS - Pat 9|120250")
    origem = extrair_origem({"sck": sck})
    assert origem.criativo == "AD22FS - Pat 9"
    assert origem.anuncio_id == SEM_ORIGEM
    assert origem.campanha_id == "120250130942590480"


def test_sck_querystring_cortado_no_nome_ganha_reticencias():
    sck = _no_limite("utm_source=FB&utm_campaign=", "|120250130942590480&utm_content=AD28FS - criativo 3 - te")
    origem = extrair_origem({"sck": sck})
    assert origem.criativo == "AD28FS - criativo 3 - te…"
    assert origem.anuncio_id == SEM_ORIGEM


def test_sck_querystring_abaixo_do_limite_nao_e_tratado_como_corte():
    origem = extrair_origem({"sck": "utm_source=FB&utm_content=AD22FS - Pat 9|120250"})
    assert origem.criativo == "AD22FS - Pat 9"
    assert origem.anuncio_id == "120250"


def test_sck_querystring_preserva_mais_e_e_comercial_dentro_do_nome():
    sck = "utm_source=meta&amp;utm_campaign=A &amp; B|123&amp;utm_medium=00-F-ABERTO-ADV+"
    origem = extrair_origem({"sck": sck})
    assert origem.campanha == "A & B"
    assert origem.campanha_id == "123"
    assert origem.conjunto == "00-F-ABERTO-ADV+"


def test_sck_querystring_com_e_comercial_codificado_duas_vezes():
    sck = "utm_source=comercial%26utm_medium=comercial%26utm_campaign=ppto-set-26%26utm_content=FULANA"
    origem = extrair_origem({"sck": sck})
    assert origem.canal == "comercial"
    assert origem.campanha == "ppto-set-26"
    assert origem.criativo == "FULANA"


def test_sck_querystring_do_google_so_com_ids():
    sck = "utm_source=google&utm_campaign=21987654321&utm_medium=165432198765&utm_content=701234567890"
    origem = extrair_origem({"sck": sck})
    assert origem.canal == "google"
    assert (origem.campanha, origem.campanha_id) == ("21987654321", "21987654321")
    assert origem.conjunto_id == "165432198765"
    assert origem.anuncio_id == "701234567890"


def test_macro_nao_trocada_vira_sem_origem():
    sck = "utm_source=FB&utm_content={{ad.name}}|{{ad.id}}&utm_campaign={campaignid}"
    origem = extrair_origem({"sck": sck})
    assert origem.canal == "FB"
    assert origem.criativo == SEM_ORIGEM
    assert origem.anuncio_id == SEM_ORIGEM
    assert origem.campanha == SEM_ORIGEM


# ============================================================
# sck em pipe (Arquétipos até out/2026) e sck simples
# ============================================================
def test_sck_pipe_com_barras_dentro_do_nome_da_campanha():
    origem = extrair_origem({"sck": SCK_PIPE})
    assert origem.canal == "Metaads"
    assert origem.campanha == "DR | ARQUETIPOS | VENDAS | ASC | Teste aberto 05 - 2708"
    assert origem.conjunto == "abert-adv — Cópia"
    assert origem.criativo == "DR_ARQ_AD0015_NEW_V1"
    assert origem.posicionamento == "Instagram_Feed"
    assert origem.leitura == "identificada"


def test_xcod_json_com_macro_crua_e_completado_pelo_sck():
    xcod = {
        "co": "{{ad.name}}", "vid": "{{ad.id}}", "vsrc": "paid_metaads",
        "u": "28230957", "url": "arquetiposdariqueza.exemplo.com.br/", "r": "l.instagram.com/", "v": 1,
    }
    origem = extrair_origem({"sck": SCK_PIPE, "xcod": json.dumps(xcod)})
    assert origem.canal == "paid_metaads"  # o xcod tem prioridade
    assert origem.criativo == "DR_ARQ_AD0015_NEW_V1"  # macro descartada, veio do sck
    assert origem.anuncio_id == SEM_ORIGEM
    assert origem.campanha.startswith("DR | ARQUETIPOS")
    assert origem.pagina == "arquetiposdariqueza.exemplo.com.br"
    assert origem.referencia == "l.instagram.com"


@pytest.mark.parametrize("sck", ["HOTMART_SALES_AGENT", "recuperacao", "s=youtube"])
def test_sck_simples_vira_canal(sck):
    origem = extrair_origem({"sck": sck})
    assert origem.canal == sck.removeprefix("s=")
    assert origem.leitura == "identificada"


def test_utmify_dentro_do_sck():
    sck = SEPARADOR_UTMIFY.join([
        "Metaads", "M-PAR-VENDAS-F-VSL-CBO - TESTE A/B", "00-F-ABERTO-ADV+",
        "Teste - PAR_Funil02-ADS02", "Facebook_Mobile_Feed",
    ])
    origem = extrair_origem({"sck": sck})
    assert origem.canal == "Metaads"
    assert origem.campanha == "M-PAR-VENDAS-F-VSL-CBO - TESTE A/B"
    assert origem.conjunto == "00-F-ABERTO-ADV+"
    assert origem.criativo == "Teste - PAR_Funil02-ADS02"
    assert origem.posicionamento == "Facebook_Mobile_Feed"


def test_xcod_utmify_cortado_marca_o_ultimo_campo():
    xcod = _no_limite(f"FB{SEPARADOR_UTMIFY}", f"{SEPARADOR_UTMIFY}CONJ|1{SEPARADOR_UTMIFY}AD|2{SEPARADOR_UTMIFY}Facebook_Mobi")
    origem = extrair_origem({"xcod": xcod})
    assert origem.posicionamento == "Facebook_Mobi…"
    assert origem.anuncio_id == "2"


# ============================================================
# Código da Ratoeira e ausência de origem
# ============================================================
def test_so_codigo_da_ratoeira_e_codigo_externo():
    origem = extrair_origem({"sck": CODIGO_RATOEIRA, "xcod": CODIGO_RATOEIRA})
    assert origem.canal == SEM_ORIGEM
    assert origem.criativo == SEM_ORIGEM
    assert origem.leitura == "codigo_externo"


def test_sem_nada_e_sem_origem():
    assert extrair_origem({}).leitura == "sem_origem"
    assert extrair_origem(None).leitura == "sem_origem"


def test_so_pagina_nao_conta_como_identificada():
    xcod = {"u": "x", "url": "exemplo.com.br/upsell-1/", "r": "hotmart.com/", "v": 1}
    origem = extrair_origem({"xcod": json.dumps(xcod)})
    assert origem.pagina == "exemplo.com.br/upsell-1"
    assert origem.leitura == "sem_origem"


@pytest.mark.parametrize("origin", [{"sck": 123, "xcod": ["a"]}, {"sck": {"a": 1}}, {"xcod": 4.2}])
def test_tipos_inesperados_nao_quebram(origin):
    origem = extrair_origem(origin)
    assert origem.canal == SEM_ORIGEM
    assert origem.leitura == "sem_origem"


def test_leitura_de_origem_montada_a_mao():
    origem = OrigemVenda("FB", SEM_ORIGEM, SEM_ORIGEM, SEM_ORIGEM, SEM_ORIGEM, None, None)
    assert origem.leitura == "identificada"


# ============================================================
# Tag LaunchMetrics (lm2|…)
# ============================================================
TAG_PRINCIPAL = (
    "lm2|s=FB|ci=120250130942590480|mi=120250130942650480|ai=120250130942660480"
    "|t=Instagram_Reels|co=AD28FS - VID - Direção Suave - criativo 3 - teste"
)
TAG_EXTRA = (
    "lm2|s=FB|ai=120250130942660480|c=[ALM] [DIREÇÃO-SUAVE] TESTE ADS | L4"
    "|m=00 - [BR] ABERTO ADV|p=direcaosuave.exemplo.com.br/vsl|r=instagram.com"
)


def test_tag_em_sck_e_xcod_junta_os_dois():
    origem = extrair_origem({"sck": TAG_PRINCIPAL, "xcod": TAG_EXTRA})
    assert origem.canal == "FB"
    assert origem.campanha == "[ALM] [DIREÇÃO-SUAVE] TESTE ADS | L4"
    assert origem.campanha_id == "120250130942590480"
    assert origem.conjunto == "00 - [BR] ABERTO ADV"
    assert origem.conjunto_id == "120250130942650480"
    assert origem.criativo == "AD28FS - VID - Direção Suave - criativo 3 - teste"
    assert origem.anuncio_id == "120250130942660480"
    assert origem.posicionamento == "Instagram_Reels"
    assert origem.pagina == "direcaosuave.exemplo.com.br/vsl"
    assert origem.referencia == "instagram.com"
    assert origem.codigo_externo is False
    assert origem.leitura == "identificada"


def test_tag_so_no_xcod_convivendo_com_a_ratoeira_no_sck():
    origem = extrair_origem({"sck": CODIGO_RATOEIRA, "xcod": TAG_PRINCIPAL})
    assert origem.anuncio_id == "120250130942660480"
    assert origem.criativo.startswith("AD28FS")
    assert origem.codigo_externo is True
    assert origem.leitura == "identificada"


def test_tag_de_visita_sem_utm():
    origem = extrair_origem({"sck": "lm2|s=(direto)|p=exemplo.com.br/pagina/|r=google.com/"})
    assert origem.canal == "(direto)"
    assert origem.pagina == "exemplo.com.br/pagina"
    assert origem.referencia == "google.com"
    assert origem.criativo == SEM_ORIGEM
    assert origem.leitura == "identificada"


def test_tag_com_e_comercial_escapado_pela_hotmart():
    origem = extrair_origem({"sck": "lm2|s=FB|ai=1202501|co=Criativo A &amp; B"})
    assert origem.criativo == "Criativo A & B"
    assert origem.anuncio_id == "1202501"
