import type { MetodoPagamento, Plataforma, StatusVenda, Venda } from '@/types'

import { P1, P2, P3, P4, P5, P6, type OfertaCatalogo } from './catalogo'
import {
  HOJE,
  chance,
  diaDaVenda,
  diaRelativo,
  diasEntre,
  escolher,
  horarioAleatorio,
  inteiroEntre,
  menorDia,
  novoId,
  poisson,
  rng,
  somarDias,
} from './util'

/**
 * Base de vendas fictícias. É a "tabela vendas" da demo: todos os
 * agregados (dashboard, perpétuos, lançamento pago, placar) saem daqui.
 */
export const vendas: Venda[] = []

/** Override de preço por oferta_codigo (tabela ofertas_precos). */
export const precosOferta = new Map<string, number>()

let versao = 0
export function marcarAlteracao(): void {
  versao++
}

// ------------------------------------------------------------
// Janelas dos lançamentos pagos (usadas também em lancamentosPagosMock)
// ------------------------------------------------------------
export interface JanelaLancPago {
  ingresso_inicio: string
  ingresso_fim: string
  principal_inicio: string
  principal_fim: string
}

export const JANELA_LP_ANTERIOR: JanelaLancPago = {
  ingresso_inicio: diaRelativo(-82),
  ingresso_fim: diaRelativo(-62),
  principal_inicio: diaRelativo(-61),
  principal_fim: diaRelativo(-55),
}

export const JANELA_LP_ATUAL: JanelaLancPago = {
  ingresso_inicio: diaRelativo(-19),
  ingresso_fim: diaRelativo(-6),
  principal_inicio: diaRelativo(-5),
  principal_fim: diaRelativo(1),
}

// ------------------------------------------------------------
// Compradores e sorteios
// ------------------------------------------------------------
interface Comprador {
  nome: string
  email: string
}

let seqCliente = 0
function novoComprador(): Comprador {
  seqCliente++
  const n = String(seqCliente).padStart(5, '0')
  return { nome: `Cliente ${n}`, email: `cliente${n}@exemplo.com` }
}

function sortearStatus(): StatusVenda {
  const r = rng()
  if (r < 0.92) return 'aprovada'
  if (r < 0.96) return 'reembolsada'
  if (r < 0.99) return 'cancelada'
  return 'pendente'
}

function sortearMetodo(): MetodoPagamento {
  const r = rng()
  if (r < 0.58) return 'cartao'
  if (r < 0.66) return 'cartao_2x'
  if (r < 0.92) return 'pix'
  return 'boleto'
}

function registrar(
  o: OfertaCatalogo,
  dia: string,
  comprador: Comprador,
  plataformas: readonly Plataforma[],
  extra: Partial<Venda> = {},
): Venda {
  const data = extra.data_venda ?? horarioAleatorio(dia)
  const venda: Venda = {
    id: novoId('venda'),
    plataforma: escolher(plataformas),
    external_id: `HP${inteiroEntre(10_000_000, 99_999_999)}`,
    produto: o.produto,
    oferta: o.oferta,
    oferta_nome: o.nome,
    oferta_codigo: o.codigo,
    tipo: 'unica',
    recorrencia_seq: null,
    assinatura_id: null,
    metodo_pagamento: sortearMetodo(),
    valor: o.valor,
    status: sortearStatus(),
    comprador_nome: comprador.nome,
    comprador_email: comprador.email,
    data_venda: data,
    criado_em: data,
    forcar_no_dash: false,
    ...extra,
  }
  vendas.push(venda)
  return venda
}

// ------------------------------------------------------------
// Funis
// ------------------------------------------------------------
interface ConfigFunil {
  principal: OfertaCatalogo
  bump?: [OfertaCatalogo, number]
  upsell?: [OfertaCatalogo, number]
  upupsell?: [OfertaCatalogo, number]
  downsell?: [OfertaCatalogo, number]
  plataformas: readonly Plataforma[]
  /** Probabilidade de o cliente recomprar a mesma oferta (gera duplicada). */
  pDuplicada?: number
}

function venderFunil(dia: string, cfg: ConfigFunil): void {
  const c = novoComprador()
  const plats = cfg.plataformas
  registrar(cfg.principal, dia, c, plats)
  if (cfg.bump && chance(cfg.bump[1])) registrar(cfg.bump[0], dia, c, plats)
  if (cfg.upsell && chance(cfg.upsell[1])) {
    registrar(cfg.upsell[0], dia, c, plats)
    if (cfg.upupsell && chance(cfg.upupsell[1])) registrar(cfg.upupsell[0], dia, c, plats)
  } else if (cfg.downsell && chance(cfg.downsell[1])) {
    registrar(cfg.downsell[0], dia, c, plats)
  }
  if (cfg.pDuplicada && chance(cfg.pDuplicada)) {
    const diaRecompra = menorDia(somarDias(dia, inteiroEntre(1, 4)), HOJE)
    registrar(cfg.principal, diaRecompra, c, plats, { status: 'aprovada' })
  }
}

// Sazonalidade semanal: domingo=0 … sábado=6
const FATOR_SEMANA = [0.78, 1.1, 1.06, 1.0, 1.02, 0.94, 0.72]

function mediaDoDia(dia: string, base: number, crescimentoTotal: number, inicio: string): number {
  const semana = FATOR_SEMANA[new Date(`${dia}T12:00:00`).getDay()]
  const total = Math.max(diasEntre(inicio, HOJE).length, 1)
  const progresso = diasEntre(inicio, dia).length / total
  return base * semana * (1 + crescimentoTotal * progresso)
}

const PLAT_PERPETUO: Plataforma[] = ['Hotmart', 'Hotmart', 'Hotmart', 'Guru']
const PLAT_LANCAMENTO: Plataforma[] = ['Hotmart', 'Hotmart', 'PagMe', 'PagTrust']

const FUNIL_P1: ConfigFunil = {
  principal: P1.principal,
  bump: [P1.bump, 0.36],
  upsell: [P1.upsell, 0.19],
  upupsell: [P1.upupsell, 0.32],
  downsell: [P1.downsell, 0.14],
  plataformas: PLAT_PERPETUO,
  pDuplicada: 0.015,
}

const FUNIL_P2: ConfigFunil = {
  principal: P2.principal,
  bump: [P2.bump, 0.42],
  upsell: [P2.upsell, 0.22],
  downsell: [P2.downsell, 0.12],
  plataformas: PLAT_PERPETUO,
  pDuplicada: 0.012,
}

function gerarPerpetuos(): void {
  const inicioP1 = diaRelativo(-150)
  const inicioP2 = diaRelativo(-80)
  for (const dia of diasEntre(inicioP1, HOJE)) {
    const n1 = poisson(mediaDoDia(dia, 6.5, 0.45, inicioP1))
    for (let i = 0; i < n1; i++) venderFunil(dia, FUNIL_P1)
    if (dia >= inicioP2) {
      const n2 = poisson(mediaDoDia(dia, 9, 0.6, inicioP2))
      for (let i = 0; i < n2; i++) venderFunil(dia, FUNIL_P2)
    }
    const n6 = poisson(mediaDoDia(dia, 3, 0.1, inicioP1))
    for (let i = 0; i < n6; i++) registrar(P6.principal, dia, novoComprador(), PLAT_PERPETUO)
  }
}

// ------------------------------------------------------------
// Lançamentos pagos: ingresso (curva crescente) + carrinho (picos)
// ------------------------------------------------------------
function gerarIngresso(janela: JanelaLancPago, escala: number): void {
  const dias = diasEntre(janela.ingresso_inicio, menorDia(janela.ingresso_fim, HOJE))
  const total = diasEntre(janela.ingresso_inicio, janela.ingresso_fim).length
  dias.forEach((dia, i) => {
    const curva = 0.55 + 1.6 * Math.pow(i / Math.max(total - 1, 1), 2)
    const n = poisson(38 * escala * curva)
    for (let k = 0; k < n; k++) {
      const c = novoComprador()
      registrar(P3.ingresso, dia, c, PLAT_LANCAMENTO)
      if (chance(0.41)) registrar(P3.bump, dia, c, PLAT_LANCAMENTO)
      if (chance(0.13)) registrar(P3.vip, dia, c, PLAT_LANCAMENTO)
    }
  })
}

const FUNIL_P4: ConfigFunil = {
  principal: P4.principal,
  bump: [P4.bump, 0.33],
  upsell: [P4.upsell, 0.16],
  downsell: [P4.downsell, 0.09],
  plataformas: PLAT_LANCAMENTO,
}

function gerarCarrinho(janela: JanelaLancPago, escala: number): void {
  const todos = diasEntre(janela.principal_inicio, janela.principal_fim)
  const dias = todos.filter((d) => d <= HOJE)
  dias.forEach((dia, i) => {
    const pico = i === 0 ? 3.2 : i === todos.length - 1 ? 2.6 : 1
    const n = poisson(11 * escala * pico)
    for (let k = 0; k < n; k++) venderFunil(dia, FUNIL_P4)
    // Vendas manuais (PIX direto com o time comercial)
    const manuais = poisson(1.4 * escala)
    for (let k = 0; k < manuais; k++) {
      registrar(P4.principal, dia, novoComprador(), ['Manual'], {
        metodo_pagamento: 'pix',
        status: 'aprovada',
        external_id: null,
      })
    }
  })
}

// ------------------------------------------------------------
// Assinatura (recorrências seq>1 — o dash só conta a 1ª cobrança)
// ------------------------------------------------------------
function gerarAssinaturas(): void {
  for (const dia of diasEntre(diaRelativo(-150), HOJE)) {
    const novas = poisson(2.2)
    for (let i = 0; i < novas; i++) {
      const c = novoComprador()
      const assinatura = novoId('assin')
      let seq = 1
      for (let d = dia; d <= HOJE; d = somarDias(d, 30)) {
        registrar(P5.mensal, d, c, ['Guru'], {
          tipo: seq === 1 ? 'unica' : 'recorrencia',
          recorrencia_seq: seq,
          assinatura_id: assinatura,
          metodo_pagamento: 'cartao',
          status: 'aprovada',
        })
        if (!chance(0.86)) break
        seq++
      }
    }
  }
}

function gerarBase(): void {
  gerarPerpetuos()
  gerarIngresso(JANELA_LP_ANTERIOR, 0.85)
  gerarCarrinho(JANELA_LP_ANTERIOR, 0.85)
  gerarIngresso(JANELA_LP_ATUAL, 1)
  gerarCarrinho(JANELA_LP_ATUAL, 1)
  gerarAssinaturas()
  vendas.sort((a, b) => a.data_venda.localeCompare(b.data_venda))
  // Um preço corrigido manualmente (demonstra o override de ofertas)
  precosOferta.set(P2.downsell.codigo, 57)
}

gerarBase()

// ------------------------------------------------------------
// Regra de "venda efetiva" — espelho do backend
// ------------------------------------------------------------
export interface VendaEfetiva {
  venda: Venda
  valor: number
  dia: string
}

let cache: { versao: number; lista: VendaEfetiva[] } | null = null

function chaveDedup(v: Venda): string {
  if (v.forcar_no_dash) return v.id
  if (v.comprador_email && v.oferta_codigo) return v.comprador_email + v.oferta_codigo
  return v.id
}

/** Todas as vendas efetivas (aprovada, seq<=1, dedup histórico, override). */
function efetivasGlobais(): VendaEfetiva[] {
  if (cache && cache.versao === versao) return cache.lista
  const ordenadas = [...vendas].sort((a, b) => a.data_venda.localeCompare(b.data_venda))
  const vistas = new Set<string>()
  const lista: VendaEfetiva[] = []
  for (const v of ordenadas) {
    if (v.status !== 'aprovada') continue
    if (v.recorrencia_seq !== null && v.recorrencia_seq !== 1) continue
    const chave = chaveDedup(v)
    if (vistas.has(chave)) continue
    vistas.add(chave)
    const override = v.oferta_codigo ? precosOferta.get(v.oferta_codigo) : undefined
    lista.push({ venda: v, valor: override ?? v.valor, dia: diaDaVenda(v.data_venda) })
  }
  cache = { versao, lista }
  return lista
}

/**
 * Vendas efetivas filtradas. O dedup é global (histórico todo), e o
 * filtro de data vem depois — igual ao backend.
 */
export function vendasEfetivas(
  inicio: string,
  fim: string,
  filtro: (v: Venda) => boolean = () => true,
): VendaEfetiva[] {
  return efetivasGlobais().filter((e) => e.dia >= inicio && e.dia <= fim && filtro(e.venda))
}
