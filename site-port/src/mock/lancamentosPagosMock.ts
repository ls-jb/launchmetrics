import type { CategoriaLancPago, LancamentoPago, LancamentoPagoAjuste } from '@/types'

import { P3, P4, type OfertaCatalogo } from './catalogo'
import { HOJE, arredondar, diasEntre, menorDia, novoId, rng } from './util'
import {
  JANELA_LP_ANTERIOR,
  JANELA_LP_ATUAL,
  vendasEfetivas,
  type JanelaLancPago,
} from './vendasMock'

export interface LancPagoOfertaMock {
  id: string
  lancamento_id: string
  produto: string
  oferta_nome: string | null
  oferta_codigo: string | null
  categoria: CategoriaLancPago
}

export interface LancPagoAjusteMock extends LancamentoPagoAjuste {
  oferta_id: string
}

export const CATEGORIAS_INGRESSO: CategoriaLancPago[] = ['ingresso', 'order_bump_ingresso', 'upsell_ingresso']
export const CATEGORIAS_PRINCIPAL: CategoriaLancPago[] = ['principal', 'order_bump_principal', 'upsell', 'downsell']

export const lancamentosPagos: LancamentoPago[] = []
export const lancPagoOfertas: LancPagoOfertaMock[] = []
export const lancPagoAjustes: LancPagoAjusteMock[] = []
/** Gasto Meta Ads por dia (só na janela de ingresso), por lançamento. */
export const gastoMetaPorDia = new Map<string, Map<string, number>>()

const OFERTAS_PADRAO: [OfertaCatalogo, CategoriaLancPago][] = [
  [P3.ingresso, 'ingresso'],
  [P3.bump, 'order_bump_ingresso'],
  [P3.vip, 'upsell_ingresso'],
  [P4.principal, 'principal'],
  [P4.bump, 'order_bump_principal'],
  [P4.upsell, 'upsell'],
  [P4.downsell, 'downsell'],
]

/** Gasto diário ≈ receita de ingresso do dia / ROAS de captação (~0,9). */
function gerarGasto(lanc: LancamentoPago): number {
  const codigos = [P3.ingresso.codigo, P3.bump.codigo, P3.vip.codigo]
  const fim = menorDia(lanc.ingresso_fim, HOJE)
  const receita = new Map<string, number>()
  for (const e of vendasEfetivas(lanc.ingresso_inicio, fim, (v) => codigos.includes(v.oferta_codigo ?? ''))) {
    receita.set(e.dia, (receita.get(e.dia) ?? 0) + e.valor)
  }
  const gasto = new Map<string, number>()
  let total = 0
  for (const dia of diasEntre(lanc.ingresso_inicio, fim)) {
    const valor = arredondar(((receita.get(dia) ?? 0) / 0.92) * (0.88 + rng() * 0.24))
    gasto.set(dia, valor)
    total += valor
  }
  gastoMetaPorDia.set(lanc.id, gasto)
  return arredondar(total)
}

function criarLancPago(
  nome: string,
  janela: JanelaLancPago,
  metas: { receita: number; teto: number; ingresso: number; principal: number },
): LancamentoPago {
  const lanc: LancamentoPago = {
    id: novoId('lp'),
    nome,
    ...janela,
    investimento: 0,
    meta_ad_account_id: 'act_1000000003',
    meta_filtro_nome: nome.toUpperCase().replace(/\s+/g, '_'),
    meta_receita: metas.receita,
    teto_investimento: metas.teto,
    meta_ingresso_qtd: metas.ingresso,
    meta_principal_qtd: metas.principal,
  }
  lancamentosPagos.push(lanc)
  for (const [o, categoria] of OFERTAS_PADRAO) {
    lancPagoOfertas.push({
      id: novoId('lpof'),
      lancamento_id: lanc.id,
      produto: o.produto,
      oferta_nome: o.nome,
      oferta_codigo: o.codigo,
      categoria,
    })
  }
  lanc.investimento = gerarGasto(lanc)
  return lanc
}

criarLancPago('Lançamento Pago — Edição 1', JANELA_LP_ANTERIOR, {
  receita: 450_000,
  teto: 60_000,
  ingresso: 1_000,
  principal: 150,
})

const atual = criarLancPago('Lançamento Pago — Edição 2', JANELA_LP_ATUAL, {
  receita: 600_000,
  teto: 75_000,
  ingresso: 1_200,
  principal: 200,
})

// Ajuste manual de exemplo (vendas fechadas fora das plataformas)
const principalAtual = lancPagoOfertas.find((o) => o.lancamento_id === atual.id && o.categoria === 'principal')
if (principalAtual) {
  lancPagoAjustes.push({
    id: novoId('ajuste'),
    oferta_id: principalAtual.id,
    quantidade: 3,
    valor: 1997,
    descricao: 'Vendas fechadas no evento presencial',
  })
}
