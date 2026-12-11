"""
Origem da venda — interpreta `data.purchase.origin` do webhook da Hotmart.

A Hotmart devolve em `sck`, `xcod` e `src` o que o script da página de venda
escreveu no link do checkout. `sck` e `xcod` são cortados em 255 caracteres.
Formatos lidos (o mesmo perpétuo pode ter mais de um ao longo do tempo):

  - Tag LaunchMetrics (`frontend/public/lm-tag.js`), em `sck` e/ou `xcod`:
      lm2|s=FB|ci=<id campanha>|mi=<id conjunto>|ai=<id anúncio>|t=<posic.>|co=<anúncio>
      lm2|s=FB|ai=<id anúncio>|c=<campanha>|m=<conjunto>|p=<página>|r=<referência>
  - xcod UTMify: source SEP campanha|id SEP conjunto|id SEP anúncio|id SEP
    posicionamento (SEP = SEPARADOR_UTMIFY). Às vezes vem no `sck`.
  - xcod JSON (rastreamento antigo da página): vsrc (canal), co ("código|id"),
    vid (id do anúncio), url (página), r (referenciador).
  - sck querystring: utm_source=..&utm_campaign=nome|id&utm_medium=nome|id
    &utm_content=nome|id&utm_term=.. (a Hotmart entrega os `&` como `&amp;`).
  - sck pipe: s=..|c=<campanha>|m=<conjunto>|co=<anúncio>|t=<posicionamento>.
  - sck simples (ex.: HOTMART_SALES_AGENT, recuperacao): vira o canal.
  - Código opaco `vSt…` (tag da Ratoeira Ads): a tradução para campanha e
    criativo fica na ferramenta, não na venda. Marcado como código externo.

Quando `xcod` e `sck` trazem dados, o `xcod` tem prioridade e o `sck` completa
o que faltar. Funções puras, sem banco — nunca levantam exceção.
"""
import html
import json
import re
from dataclasses import dataclass
from typing import Any, Literal

SEM_ORIGEM = "(sem origem)"
SEPARADOR_UTMIFY = "hQwK21wXxR"
PREFIXO_TAG = "lm2|"
LIMITE_HOTMART = 254
"""A Hotmart corta `sck` e `xcod` em 255 caracteres (sobra 254 quando o corte
cai num espaço). A partir desse tamanho, o último campo chegou incompleto."""

Leitura = Literal["identificada", "codigo_externo", "sem_origem"]
Campos = dict[str, str]
"""Campos da origem já encontrados (parcial): canal, campanha, campanha_id,
conjunto, conjunto_id, criativo, anuncio_id, posicionamento, pagina, referencia."""

_CAMPOS_DE_ANUNCIO = ("canal", "campanha", "conjunto", "criativo", "anuncio_id")
_PARES_NOME_ID = (
    ("campanha", "campanha_id"),
    ("conjunto", "conjunto_id"),
    ("criativo", "anuncio_id"),
)
_CHAVES_UTM = {
    "utm_source": "canal",
    "utm_campaign": "campanha",
    "utm_medium": "conjunto",
    "utm_content": "criativo",
    "utm_term": "posicionamento",
}
_CHAVES_PIPE = {
    "s": "canal",
    "c": "campanha",
    "m": "conjunto",
    "co": "criativo",
    "t": "posicionamento",
    "ci": "campanha_id",
    "mi": "conjunto_id",
    "ai": "anuncio_id",
    "p": "pagina",
    "r": "referencia",
}
_ALTERNATIVAS_PIPE = "s|c|m|co|t|ci|mi|ai|p|r"
_RE_INICIO_PIPE = re.compile(rf"^(?:{_ALTERNATIVAS_PIPE})=")
_RE_SEPARADOR_PIPE = re.compile(rf"\|(?=(?:{_ALTERNATIVAS_PIPE})=)")
"""Só separa no `|` seguido de uma chave conhecida: nomes de campanha
costumam ter ` | ` no meio (ex.: 'DR | ARQUETIPOS | VENDAS')."""
_RE_SEPARADOR_QUERY = re.compile(r"&(?=[A-Za-z_][\w.\-]*=)")
"""Idem para o `&`: 'A & B' dentro de um nome não é separador."""
_RE_MACRO = re.compile(r"\{\{?\s*[\w.]+\s*\}?\}")
"""Macro do anúncio que não foi trocada, ex.: {{ad.name}} ou {campaignid}."""
_RE_CODIGO_EXTERNO = re.compile(r"^(?:vSt[0-9a-fA-F]{16,}|[vV][sS][tT]_\S+)$")
_DIGITOS_MINIMOS_ID_SOLTO = 8


@dataclass(frozen=True)
class OrigemVenda:
    canal: str
    criativo: str
    anuncio_id: str
    pagina: str
    referencia: str
    src: str | None
    sck: str | None
    campanha: str = SEM_ORIGEM
    conjunto: str = SEM_ORIGEM
    posicionamento: str = SEM_ORIGEM
    campanha_id: str = SEM_ORIGEM
    conjunto_id: str = SEM_ORIGEM
    codigo_externo: bool = False
    """A venda traz o código de uma ferramenta de fora (Ratoeira)."""

    @property
    def leitura(self) -> Leitura:
        """'identificada' = dá pra saber de qual canal/campanha/anúncio veio.
        'codigo_externo' = só tem o código de uma ferramenta de fora.
        'sem_origem' = não chegou nada (página e referência não contam)."""
        if any(getattr(self, campo) != SEM_ORIGEM for campo in _CAMPOS_DE_ANUNCIO):
            return "identificada"
        return "codigo_externo" if self.codigo_externo else "sem_origem"


# ============================================================
# Porta de entrada
# ============================================================
def extrair_origem(origin: dict[str, Any] | None) -> OrigemVenda:
    """Interpreta `purchase.origin` do payload Hotmart em qualquer dos
    formatos do cabeçalho. Campos ausentes viram SEM_ORIGEM."""
    origin = origin if isinstance(origin, dict) else {}
    sck, xcod = origin.get("sck"), origin.get("xcod")
    campos = _mesclar(
        _campos_tag(sck), _campos_tag(xcod), _campos_xcod(xcod), _campos_sck(sck)
    )
    return OrigemVenda(
        canal=_ou_sem_origem(campos.get("canal")),
        criativo=_ou_sem_origem(campos.get("criativo")),
        anuncio_id=_ou_sem_origem(campos.get("anuncio_id")),
        pagina=_ou_sem_origem(campos.get("pagina")),
        referencia=_ou_sem_origem(campos.get("referencia")),
        src=origin.get("src") or None,
        sck=sck or None,
        campanha=_ou_sem_origem(campos.get("campanha")),
        conjunto=_ou_sem_origem(campos.get("conjunto")),
        posicionamento=_ou_sem_origem(campos.get("posicionamento")),
        campanha_id=_ou_sem_origem(campos.get("campanha_id")),
        conjunto_id=_ou_sem_origem(campos.get("conjunto_id")),
        codigo_externo=_eh_codigo_externo(sck) or _eh_codigo_externo(xcod),
    )


def _origin_do_payload(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """`data.purchase.origin` do payload bruto, tolerando chaves ausentes."""
    atual: Any = payload
    for chave in ("data", "purchase", "origin"):
        if not isinstance(atual, dict):
            return None
        atual = atual.get(chave)
    return atual if isinstance(atual, dict) else None


# ============================================================
# Um leitor por campo do payload
# ============================================================
def _campos_tag(valor: Any) -> Campos:
    """Formato da tag LaunchMetrics (`lm2|…`), em `sck` ou em `xcod`."""
    texto = _texto(valor)
    if not texto.startswith(PREFIXO_TAG):
        return {}
    return _normalizar(_campos_pipe(texto[len(PREFIXO_TAG):]))


def _campos_xcod(xcod: Any) -> Campos:
    if isinstance(xcod, dict):
        return _normalizar(_campos_json(xcod))
    texto = _texto(xcod)
    if not texto or texto.startswith(PREFIXO_TAG):
        return {}
    if SEPARADOR_UTMIFY in texto:
        return _normalizar(_tratar_corte(_campos_utmify(texto), texto))
    return _normalizar(_campos_json(_parse_json(texto)))


def _campos_sck(sck: Any) -> Campos:
    texto = _texto(sck)
    if not texto or texto.startswith(PREFIXO_TAG) or _eh_codigo_externo(texto):
        return {}
    if SEPARADOR_UTMIFY in texto:
        campos = _campos_utmify(texto)
    elif _RE_INICIO_PIPE.match(texto):
        campos = _campos_pipe(texto)
    elif "utm_" in texto and "=" in texto:
        campos = _campos_querystring(texto)
    elif "=" not in texto:
        campos = {"canal": texto}
    else:
        campos = {}
    return _normalizar(_tratar_corte(campos, texto))


# ============================================================
# Um leitor por formato (devolvem os valores crus)
# ============================================================
def _campos_json(xcod: dict[str, Any]) -> Campos:
    """Rastreamento antigo da página: `co` vem como 'código|id do anúncio'."""
    criativo, _, anuncio_do_co = str(xcod.get("co") or "").partition("|")
    return {
        "canal": str(xcod.get("vsrc") or ""),
        "criativo": criativo,
        "anuncio_id": str(xcod.get("vid") or anuncio_do_co or ""),
        "pagina": str(xcod.get("url") or ""),
        "referencia": str(xcod.get("r") or ""),
    }


def _campos_utmify(texto: str) -> Campos:
    """source SEP campanha|id SEP conjunto|id SEP anúncio|id SEP posicionamento."""
    partes = (texto.split(SEPARADOR_UTMIFY) + [""] * 5)[:5]
    canal, campanha, conjunto, criativo, posicionamento = (p.strip() for p in partes)
    return {
        "canal": canal,
        "campanha": campanha,
        "conjunto": conjunto,
        "criativo": criativo,
        "posicionamento": posicionamento,
    }


def _campos_querystring(texto: str) -> Campos:
    """`utm_source=..&utm_campaign=..`. O valor já chega decodificado, então
    não passa por parse_qs (que trocaria '+' por espaço, ex.: 'ABERTO-ADV+').
    Links montados com o `&` codificado duas vezes chegam com `%26` no lugar."""
    campos: Campos = {}
    for par in _RE_SEPARADOR_QUERY.split(texto.replace("%26utm_", "&utm_")):
        chave, _, valor = par.partition("=")
        campo = _CHAVES_UTM.get(chave.strip().lower())
        if campo and valor.strip():
            campos.setdefault(campo, valor.strip())
    return campos


def _campos_pipe(texto: str) -> Campos:
    """`s=..|c=..|m=..|co=..|t=..` (e as chaves extras da tag LaunchMetrics)."""
    campos: Campos = {}
    for parte in _RE_SEPARADOR_PIPE.split(texto):
        chave, _, valor = parte.partition("=")
        campo = _CHAVES_PIPE.get(chave.strip())
        if campo and valor.strip():
            campos.setdefault(campo, valor.strip())
    return campos


# ============================================================
# Tratamento comum
# ============================================================
def _tratar_corte(campos: Campos, texto: str) -> Campos:
    """Texto no limite da Hotmart: o último campo chegou cortado. Se o corte
    caiu no id (`nome|dígitos`), o id incompleto é descartado e o nome fica;
    se caiu no nome, ele ganha reticências pra ficar visível que não é o
    nome inteiro."""
    if len(texto) < LIMITE_HOTMART:
        return campos
    for campo, valor in campos.items():
        if not valor or not texto.endswith(valor):
            continue
        nome, separador, final = valor.rpartition("|")
        if separador and final.strip().isdigit():
            return {**campos, campo: nome}
        return {**campos, campo: valor + "…"}
    return campos


def _normalizar(campos: Campos) -> Campos:
    """Descarta macros cruas, separa `nome|id` e padroniza página/referência."""
    limpos = {
        campo: valor.strip()
        for campo, valor in campos.items()
        if valor and valor.strip() and not _RE_MACRO.search(valor)
    }
    for campo_nome, campo_id in _PARES_NOME_ID:
        nome, identificador = _separar_nome_id(limpos.get(campo_nome, ""))
        if identificador:
            limpos[campo_nome] = nome
            limpos.setdefault(campo_id, identificador)
    if "pagina" in limpos:
        limpos["pagina"] = limpos["pagina"].split("?")[0].rstrip("/")
    if "referencia" in limpos:
        limpos["referencia"] = limpos["referencia"].rstrip("/")
    return {campo: valor for campo, valor in limpos.items() if valor}


def _separar_nome_id(valor: str) -> tuple[str, str]:
    """'Nome do anúncio|1202…' → ('Nome do anúncio', '1202…'). Um valor só de
    dígitos (Google manda `{campaignid}` puro) é nome e id ao mesmo tempo."""
    nome, separador, final = valor.rpartition("|")
    if separador and final.strip().isdigit():
        return nome.strip(), final.strip()
    if valor.isdigit() and len(valor) >= _DIGITOS_MINIMOS_ID_SOLTO:
        return valor, valor
    return valor, ""


def _mesclar(*fontes: Campos) -> Campos:
    """Junta as fontes em ordem de prioridade: a primeira que tiver o campo vence."""
    final: Campos = {}
    for fonte in fontes:
        for campo, valor in fonte.items():
            final.setdefault(campo, valor)
    return final


def _eh_codigo_externo(valor: Any) -> bool:
    """Código opaco da tag da Ratoeira Ads (`vSt` + id da página vista)."""
    return isinstance(valor, str) and bool(_RE_CODIGO_EXTERNO.match(valor.strip()))


def _parse_json(texto: str) -> dict[str, Any]:
    try:
        valor = json.loads(texto)
    except ValueError:
        return {}
    return valor if isinstance(valor, dict) else {}


def _texto(valor: Any) -> str:
    """Texto limpo do campo, com as entidades HTML da Hotmart desfeitas."""
    return html.unescape(valor).strip() if isinstance(valor, str) else ""


def _ou_sem_origem(valor: Any) -> str:
    texto = str(valor or "").strip()
    return texto or SEM_ORIGEM
