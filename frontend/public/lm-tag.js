// @ts-check
/**
 * Tag LaunchMetrics — leva a origem do visitante (UTMs do anúncio) até o
 * checkout da Hotmart, pra cada venda chegar no dashboard com campanha,
 * conjunto e anúncio.
 *
 * Instalação, no <head> da página de venda:
 *   <script defer src="https://ENDERECO-DO-DASH/lm-tag.js"></script>
 *
 * Atributos opcionais na própria tag <script>:
 *   data-params="sck,xcod"           campos do checkout que a tag preenche
 *   data-checkout="pay.hotmart.com"  domínios de checkout, separados por vírgula
 *   data-dias="7"                    por quantos dias vale o último clique com UTM
 *
 * O que ela escreve no link do checkout (quem lê é
 * backend/app/services/origem_venda.py):
 *   sck  = lm2|s=<source>|ci=<id campanha>|mi=<id conjunto>|ai=<id anúncio>|t=<posicionamento>|co=<anúncio>
 *   xcod = lm2|s=<source>|ai=<id anúncio>|c=<campanha>|m=<conjunto>|p=<página>|r=<referência>
 * Com um campo só em data-params, vai tudo nele, por ordem de prioridade.
 *
 * Nunca mexe em `src` (usado pelo VTurb) e não envia dado pra servidor nenhum:
 * a origem viaja dentro do próprio link e volta pelo webhook da Hotmart.
 */
(function () {
  'use strict';

  /**
   * @typedef {Object} Origem
   * @property {string} s   utm_source
   * @property {string} c   nome da campanha
   * @property {string} ci  id da campanha
   * @property {string} m   nome do conjunto
   * @property {string} mi  id do conjunto
   * @property {string} co  nome do anúncio
   * @property {string} ai  id do anúncio
   * @property {string} t   posicionamento (utm_term)
   * @property {string} p   página em que o visitante chegou
   * @property {string} r   site de onde ele veio
   */

  /** @typedef {[chave: string, valor: string, teto?: number]} Parte */

  var PREFIXO = 'lm2';
  /** A Hotmart corta sck e xcod em 255 caracteres; fica uma folga. */
  var LIMITE = 240;
  var CHAVE_STORAGE = 'lm_origem';
  var DIA_MS = 24 * 60 * 60 * 1000;
  var SEM_UTM = '(direto)';
  /** Chaves do formato: um `|` seguido de uma delas é separador de campo. */
  var SEPARADOR_DE_CAMPO = /\|(?=(?:s|c|m|co|t|ci|mi|ai|p|r)=)/g;
  var MACRO_CRUA = /\{\{?\s*[\w.]+\s*\}?\}/;
  /** Ids nunca são abreviados: ou cabem inteiros, ou ficam de fora. */
  var SO_INTEIRO = { ci: true, mi: true, ai: true };

  var tag = /** @type {HTMLScriptElement | null} */ (document.currentScript);

  /**
   * @param {string} nome
   * @param {string} padrao
   * @returns {string}
   */
  function atributo(nome, padrao) {
    var valor = tag ? tag.getAttribute('data-' + nome) : null;
    return valor && valor.trim() ? valor.trim() : padrao;
  }

  /**
   * @param {string} texto
   * @returns {string[]}
   */
  function lista(texto) {
    return texto
      .split(',')
      .map(function (item) { return item.trim().toLowerCase(); })
      .filter(Boolean);
  }

  var PARAMS = lista(atributo('params', 'sck,xcod')).filter(function (campo) {
    return campo === 'sck' || campo === 'xcod';
  });
  var CHECKOUTS = lista(atributo('checkout', 'pay.hotmart.com'));
  var DIAS = Number(atributo('dias', '7')) || 7;

  // ------------------------------------------------------------
  // Leitura da origem
  // ------------------------------------------------------------

  /**
   * @param {string | null | undefined} valor
   * @returns {string}
   */
  function limpar(valor) {
    var texto = String(valor || '').replace(/\s+/g, ' ').trim();
    if (MACRO_CRUA.test(texto)) return '';
    return texto.replace(SEPARADOR_DE_CAMPO, '/');
  }

  /**
   * 'Nome|1202…' → ['Nome', '1202…']. Valor só de dígitos (Google manda o id
   * puro) → ['', id].
   * @param {string} valor
   * @returns {[nome: string, id: string]}
   */
  function separarNomeId(valor) {
    var corte = valor.lastIndexOf('|');
    var final = corte >= 0 ? valor.slice(corte + 1).trim() : '';
    if (final && /^\d+$/.test(final)) return [valor.slice(0, corte).trim(), final];
    if (/^\d{8,}$/.test(valor)) return ['', valor];
    return [valor, ''];
  }

  /** @returns {string} */
  function pagina() {
    return (location.hostname + location.pathname).replace(/^www\./, '').replace(/\/+$/, '');
  }

  /** @returns {string} */
  function referencia() {
    try {
      if (!document.referrer) return '';
      var host = new URL(document.referrer).hostname.replace(/^www\./, '');
      return host === location.hostname.replace(/^www\./, '') ? '' : host;
    } catch (erro) {
      return '';
    }
  }

  /**
   * Origem que está na URL desta visita, ou null se ela veio sem UTM.
   * @returns {Origem | null}
   */
  function lerDaUrl() {
    var query = new URLSearchParams(location.search);
    var source = limpar(query.get('utm_source'));
    var campanha = separarNomeId(limpar(query.get('utm_campaign')));
    var conjunto = separarNomeId(limpar(query.get('utm_medium')));
    var anuncio = separarNomeId(limpar(query.get('utm_content')));
    var clique = query.has('gclid') || query.has('gbraid') || query.has('wbraid') ? 'google'
      : query.has('fbclid') ? 'meta'
      : query.has('ttclid') ? 'tiktok'
      : '';
    var temUtm = source || campanha[0] || campanha[1] || conjunto[0] || conjunto[1] || anuncio[0] || anuncio[1];
    if (!temUtm && !clique) return null;
    return {
      s: source || clique,
      c: campanha[0], ci: campanha[1],
      m: conjunto[0], mi: conjunto[1],
      co: anuncio[0], ai: anuncio[1],
      t: limpar(query.get('utm_term')),
      p: pagina(),
      r: referencia(),
    };
  }

  /** @param {Origem} origem */
  function salvar(origem) {
    try {
      localStorage.setItem(CHAVE_STORAGE, JSON.stringify({ o: origem, ts: Date.now() }));
    } catch (erro) { /* navegação privada: segue sem guardar */ }
  }

  /** @returns {Origem | null} */
  function carregar() {
    try {
      var bruto = localStorage.getItem(CHAVE_STORAGE);
      var dado = bruto ? JSON.parse(bruto) : null;
      if (!dado || !dado.o || Date.now() - Number(dado.ts) > DIAS * DIA_MS) return null;
      return /** @type {Origem} */ (dado.o);
    } catch (erro) {
      return null;
    }
  }

  /**
   * Último clique com UTM vence: a visita atual, se tiver UTM; senão a que
   * ficou guardada; senão, visita direta.
   * @returns {Origem}
   */
  function resolverOrigem() {
    var daUrl = lerDaUrl();
    if (daUrl) {
      salvar(daUrl);
      return daUrl;
    }
    return carregar() || {
      s: SEM_UTM, c: '', ci: '', m: '', mi: '', co: '', ai: '', t: '', p: pagina(), r: referencia(),
    };
  }

  // ------------------------------------------------------------
  // Montagem do texto que vai no checkout
  // ------------------------------------------------------------

  /**
   * Junta as partes na ordem dada até o limite. Nomes são abreviados pra
   * caber; ids nunca.
   * @param {Parte[]} partes
   * @returns {string}
   */
  function montar(partes) {
    var texto = PREFIXO;
    partes.forEach(function (parte) {
      var chave = parte[0];
      var valor = parte[1];
      if (!valor) return;
      var cabe = Math.min(parte[2] || LIMITE, LIMITE - texto.length - chave.length - 2);
      if (cabe < 4 || (cabe < valor.length && SO_INTEIRO[chave])) return;
      // Nome abreviado termina em reticências, pra ficar visível no dash.
      texto += '|' + chave + '=' + (cabe < valor.length ? valor.slice(0, cabe - 1).trim() + '…' : valor);
    });
    return texto;
  }

  /**
   * @param {Origem} o
   * @returns {Record<string, string>} valor de cada campo do checkout
   */
  function montarValores(o) {
    /** @type {Record<string, string>} */
    var valores = {};
    if (PARAMS.length === 1) {
      valores[PARAMS[0]] = montar([
        ['s', o.s, 30], ['ci', o.ci], ['mi', o.mi], ['ai', o.ai], ['t', o.t, 40],
        ['co', o.co, 50], ['p', o.p, 30], ['c', o.c, 35], ['m', o.m, 20], ['r', o.r, 15],
      ]);
      return valores;
    }
    if (PARAMS.indexOf('sck') >= 0) {
      valores.sck = montar([
        ['s', o.s, 30], ['ci', o.ci], ['mi', o.mi], ['ai', o.ai], ['t', o.t, 40], ['co', o.co],
      ]);
    }
    if (PARAMS.indexOf('xcod') >= 0) {
      valores.xcod = montar([
        ['s', o.s, 30], ['ai', o.ai], ['c', o.c, 90], ['m', o.m, 60], ['p', o.p, 60], ['r', o.r, 30],
      ]);
    }
    return valores;
  }

  // ------------------------------------------------------------
  // Carimbo nos links de checkout
  // ------------------------------------------------------------

  /**
   * @param {string} hostname
   * @returns {boolean}
   */
  function ehCheckout(hostname) {
    var host = hostname.toLowerCase();
    return CHECKOUTS.some(function (dominio) {
      return host === dominio || host.slice(-dominio.length - 1) === '.' + dominio;
    });
  }

  /**
   * Devolve o endereço com a origem carimbada. Endereço que não é de
   * checkout, ou que já está carimbado, volta igual.
   * @param {string} endereco
   * @returns {string}
   */
  function carimbarUrl(endereco) {
    /** @type {URL} */
    var url;
    try {
      url = new URL(endereco, location.href);
    } catch (erro) {
      return endereco;
    }
    if (!ehCheckout(url.hostname)) return endereco;
    var mudou = false;
    Object.keys(VALORES).forEach(function (campo) {
      if (url.searchParams.get(campo) === VALORES[campo]) return;
      url.searchParams.set(campo, VALORES[campo]);
      mudou = true;
    });
    if (!mudou) return endereco;
    // Espaço como %20: nem todo checkout entende o '+' do formato de formulário.
    return url.origin + url.pathname + url.search.replace(/\+/g, '%20') + url.hash;
  }

  /** @param {Element} elemento */
  function carimbarLink(elemento) {
    var link = /** @type {HTMLAnchorElement} */ (elemento);
    if (typeof link.href !== 'string' || !link.href) return;
    var novo = carimbarUrl(link.href);
    if (novo !== link.href) link.href = novo;
  }

  /** @param {ParentNode} raiz */
  function carimbarDentro(raiz) {
    if (!raiz.querySelectorAll) return;
    Array.prototype.forEach.call(raiz.querySelectorAll('a[href]'), carimbarLink);
  }

  /**
   * Garantia final, na hora do toque: cobre link que o site trocou depois e
   * botão dentro de componente (o do VTurb fica em shadow DOM).
   * @param {Event} evento
   */
  function aoInteragir(evento) {
    var caminho = evento.composedPath ? evento.composedPath() : [evento.target];
    for (var i = 0; i < caminho.length; i++) {
      var no = /** @type {Element} */ (caminho[i]);
      if (no && no.tagName === 'A') {
        carimbarLink(no);
        return;
      }
    }
  }

  function observarNovosLinks() {
    if (typeof MutationObserver !== 'function') return;
    new MutationObserver(function (mudancas) {
      mudancas.forEach(function (mudanca) {
        Array.prototype.forEach.call(mudanca.addedNodes, function (/** @type {Node} */ no) {
          if (no.nodeType !== 1) return;
          var elemento = /** @type {Element} */ (no);
          if (elemento.tagName === 'A') carimbarLink(elemento);
          carimbarDentro(elemento);
        });
      });
    }).observe(document.documentElement, { childList: true, subtree: true });
  }

  function iniciar() {
    carimbarDentro(document);
    observarNovosLinks();
  }

  // ------------------------------------------------------------
  // Início
  // ------------------------------------------------------------
  if (!PARAMS.length || typeof URL !== 'function' || typeof URLSearchParams !== 'function') return;

  var ORIGEM = resolverOrigem();
  var VALORES = montarValores(ORIGEM);

  document.addEventListener('pointerdown', aoInteragir, true);
  document.addEventListener('click', aoInteragir, true);
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }

  // Pra conferir no console (`lmTag`) e pra botões que redirecionam por
  // código: `location.href = lmTag.carimbarUrl(urlDoCheckout)`.
  /** @type {any} */ (window).lmTag = {
    versao: PREFIXO,
    origem: ORIGEM,
    valores: VALORES,
    carimbarUrl: carimbarUrl,
  };
})();
