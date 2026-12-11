import {
  CATEGORIAS_INGRESSO,
  gastoMetaPorDia,
  lancPagoAjustes,
  lancPagoOfertas,
  lancamentosPagos,
  type LancPagoOfertaMock,
} from '@/mock/lancamentosPagosMock'
import { arredondar, falhar, novoId, responder } from '@/mock/util'
import { vendasEfetivas } from '@/mock/vendasMock'
import type {
  CategoriaLancPago,
  LancamentoPago,
  LancamentoPagoAjuste,
  LancamentoPagoCompleto,
  LancamentoPagoOferta,
  LancamentoPagoOfertaDetalhe,
  LancamentoPagoTotal,
  OfertaDoDia,
  PontoVendaCategoria,
} from '@/types'

// Modo demonstração: mesma interface do service real, dados em memória.

export interface NovoLancamentoPayload {
  nome: string
  ingresso_inicio: string // YYYY-MM-DD
  ingresso_fim: string
  principal_inicio: string
  principal_fim: string
}

export interface AtualizarLancamentoPayload {
  nome?: string
  ingresso_inicio?: string
  ingresso_fim?: string
  principal_inicio?: string
  principal_fim?: string
  investimento?: number | null
  meta_ad_account_id?: string | null
  meta_filtro_nome?: string | null
  meta_receita?: number | null
  teto_investimento?: number | null
  meta_ingresso_qtd?: number | null
  meta_principal_qtd?: number | null
}

export interface NovaOfertaPayload {
  produto: string
  oferta_nome?: string | null
  oferta_codigo?: string | null
  categoria: CategoriaLancPago
}

export interface NovoAjustePayload {
  quantidade: number
  valor: number
  descricao?: string | null
}

interface Filtro {
  inicio?: string
  fim?: string
}

const ORDEM: CategoriaLancPago[] = [
  'ingresso',
  'order_bump_ingresso',
  'upsell_ingresso',
  'principal',
  'order_bump_principal',
  'upsell',
  'downsell',
]

/** Interseção entre a janela nativa e o filtro do usuário (null = vazia). */
function clip(ini: string, fim: string, f?: Filtro): [string, string] | null {
  const a = f?.inicio && f.inicio > ini ? f.inicio : ini
  const b = f?.fim && f.fim < fim ? f.fim : fim
  return b < a ? null : [a, b]
}

function janelaDaOferta(lanc: LancamentoPago, o: LancPagoOfertaMock, f?: Filtro) {
  return CATEGORIAS_INGRESSO.includes(o.categoria)
    ? clip(lanc.ingresso_inicio, lanc.ingresso_fim, f)
    : clip(lanc.principal_inicio, lanc.principal_fim, f)
}

function detalharOferta(lanc: LancamentoPago, o: LancPagoOfertaMock, f?: Filtro): LancamentoPagoOfertaDetalhe {
  const janela = janelaDaOferta(lanc, o, f)
  const reais = janela && o.oferta_codigo
    ? vendasEfetivas(janela[0], janela[1], (v) => v.oferta_codigo === o.oferta_codigo)
    : []
  const ajustes = lancPagoAjustes
    .filter((a) => a.oferta_id === o.id)
    .map(({ id, quantidade, valor, descricao }) => ({ id, quantidade, valor, descricao }))
  const qtdManual = ajustes.reduce((s, a) => s + a.quantidade, 0)
  const receitaManual = ajustes.reduce((s, a) => s + a.quantidade * a.valor, 0)
  return {
    id: o.id,
    produto: o.produto,
    oferta_nome: o.oferta_nome,
    oferta_codigo: o.oferta_codigo,
    quantidade: reais.length + qtdManual,
    receita: arredondar(reais.reduce((s, e) => s + e.valor, 0) + receitaManual),
    quantidade_manual: qtdManual,
    receita_manual: arredondar(receitaManual),
    ajustes,
  }
}

function totaisPorCategoria(lanc: LancamentoPago, f?: Filtro): LancamentoPagoTotal[] {
  const ofertas = lancPagoOfertas.filter((o) => o.lancamento_id === lanc.id)
  return ORDEM.flatMap((categoria) => {
    const detalhes = ofertas
      .filter((o) => o.categoria === categoria)
      .map((o) => detalharOferta(lanc, o, f))
      .sort((a, b) => b.receita - a.receita || b.quantidade - a.quantidade)
    if (detalhes.length === 0) return []
    return [{
      categoria,
      quantidade: detalhes.reduce((s, d) => s + d.quantidade, 0),
      receita: arredondar(detalhes.reduce((s, d) => s + d.receita, 0)),
      ofertas: detalhes,
    }]
  })
}

function gastoNoPeriodo(lanc: LancamentoPago, f?: Filtro): { dia: string; valor: number }[] {
  const janela = clip(lanc.ingresso_inicio, lanc.ingresso_fim, f)
  const gasto = gastoMetaPorDia.get(lanc.id)
  if (!janela || !gasto || !lanc.meta_ad_account_id) return []
  return [...gasto.entries()]
    .filter(([dia]) => dia >= janela[0] && dia <= janela[1])
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([dia, valor]) => ({ dia, valor }))
}

function montarCompleto(lanc: LancamentoPago, f?: Filtro): LancamentoPagoCompleto {
  const resposta = { ...lanc }
  if ((f?.inicio || f?.fim) && lanc.meta_ad_account_id) {
    resposta.investimento = arredondar(gastoNoPeriodo(lanc, f).reduce((s, g) => s + g.valor, 0))
  }
  return { lancamento: resposta, totais_por_categoria: totaisPorCategoria(lanc, f) }
}

function vendasPorDiaCategoria(lanc: LancamentoPago, f?: Filtro): PontoVendaCategoria[] {
  const mapa = new Map<string, PontoVendaCategoria>()
  for (const o of lancPagoOfertas.filter((x) => x.lancamento_id === lanc.id && x.oferta_codigo)) {
    const janela = janelaDaOferta(lanc, o, f)
    if (!janela) continue
    for (const e of vendasEfetivas(janela[0], janela[1], (v) => v.oferta_codigo === o.oferta_codigo)) {
      const chave = `${e.dia}|${o.categoria}`
      const p = mapa.get(chave) ?? { dia: e.dia, categoria: o.categoria, quantidade: 0, receita: 0 }
      p.quantidade++
      p.receita = arredondar(p.receita + e.valor)
      mapa.set(chave, p)
    }
  }
  return [...mapa.values()].sort((a, b) => a.dia.localeCompare(b.dia))
}

function ofertasDoDia(lanc: LancamentoPago, dia: string): OfertaDoDia[] {
  const itens: OfertaDoDia[] = []
  for (const o of lancPagoOfertas.filter((x) => x.lancamento_id === lanc.id && x.oferta_codigo)) {
    if (!janelaDaOferta(lanc, o, { inicio: dia, fim: dia })) continue
    const doDia = vendasEfetivas(dia, dia, (v) => v.oferta_codigo === o.oferta_codigo)
    if (doDia.length === 0) continue
    itens.push({
      produto: o.produto,
      oferta_nome: o.oferta_nome,
      oferta_codigo: o.oferta_codigo,
      categoria: o.categoria,
      quantidade: doDia.length,
      receita: arredondar(doDia.reduce((s, e) => s + e.valor, 0)),
    })
  }
  return itens.sort((a, b) => b.receita - a.receita)
}

const NAO_ENCONTRADO = 'Lançamento não encontrado'
const buscar = (id: string) => lancamentosPagos.find((l) => l.id === id)

export const lancamentosPagosService = {
  listar: () =>
    responder([...lancamentosPagos].sort((a, b) => b.ingresso_inicio.localeCompare(a.ingresso_inicio))),

  obter: (id: string, filtro?: Filtro) => {
    const lanc = buscar(id)
    return lanc ? responder(montarCompleto(lanc, filtro), 350) : falhar(NAO_ENCONTRADO)
  },

  criar: (dados: NovoLancamentoPayload) => {
    if (!dados.nome.trim()) return falhar('nome: campo obrigatório')
    const lanc: LancamentoPago = {
      id: novoId('lp'),
      ...dados,
      investimento: 0,
      meta_ad_account_id: null,
      meta_filtro_nome: null,
      meta_receita: null,
      teto_investimento: null,
      meta_ingresso_qtd: null,
      meta_principal_qtd: null,
    }
    lancamentosPagos.push(lanc)
    return responder(lanc)
  },

  atualizar: (id: string, dados: AtualizarLancamentoPayload) => {
    const lanc = buscar(id)
    if (!lanc) return falhar(NAO_ENCONTRADO)
    const { investimento, ...resto } = dados
    Object.assign(lanc, resto)
    if (investimento !== undefined) lanc.investimento = investimento ?? 0
    return responder(lanc)
  },

  vendasPorDia: (id: string, filtro?: Filtro) => {
    const lanc = buscar(id)
    return responder(lanc ? vendasPorDiaCategoria(lanc, filtro) : [], 350)
  },

  vendasDoDia: (id: string, dia: string) => {
    const lanc = buscar(id)
    return responder(lanc ? ofertasDoDia(lanc, dia) : [])
  },

  remover: (id: string) => {
    const idx = lancamentosPagos.findIndex((l) => l.id === id)
    if (idx < 0) return falhar(NAO_ENCONTRADO)
    lancamentosPagos.splice(idx, 1)
    return responder(undefined)
  },

  adicionarOferta: (lancamentoId: string, dados: NovaOfertaPayload) => {
    const nova: LancPagoOfertaMock = {
      id: novoId('lpof'),
      lancamento_id: lancamentoId,
      produto: dados.produto,
      oferta_nome: dados.oferta_nome ?? null,
      oferta_codigo: dados.oferta_codigo ?? null,
      categoria: dados.categoria,
    }
    lancPagoOfertas.push(nova)
    const { lancamento_id: _ignorado, ...resposta } = nova
    return responder<LancamentoPagoOferta>(resposta)
  },

  removerOferta: (ofertaId: string) => {
    const idx = lancPagoOfertas.findIndex((o) => o.id === ofertaId)
    if (idx < 0) return falhar('Oferta não encontrada')
    lancPagoOfertas.splice(idx, 1)
    return responder(undefined)
  },

  adicionarAjuste: (ofertaId: string, dados: NovoAjustePayload) => {
    const ajuste: LancamentoPagoAjuste = {
      id: novoId('ajuste'),
      quantidade: dados.quantidade,
      valor: dados.valor,
      descricao: dados.descricao ?? null,
    }
    lancPagoAjustes.push({ ...ajuste, oferta_id: ofertaId })
    return responder(ajuste)
  },

  removerAjuste: (ajusteId: string) => {
    const idx = lancPagoAjustes.findIndex((a) => a.id === ajusteId)
    if (idx < 0) return falhar('Ajuste não encontrado')
    lancPagoAjustes.splice(idx, 1)
    return responder(undefined)
  },

  // Simula o sync: soma o gasto Meta fictício da janela de ingresso.
  sincronizarMeta: (lancamentoId: string) => {
    const lanc = buscar(lancamentoId)
    if (!lanc || !lanc.meta_ad_account_id) {
      return responder({ investimento: 0 as number | string, periodo: null as [string, string] | null, atualizado: false })
    }
    lanc.investimento = arredondar(gastoNoPeriodo(lanc).reduce((s, g) => s + g.valor, 0))
    return responder(
      {
        investimento: lanc.investimento as number | string,
        periodo: [lanc.ingresso_inicio, lanc.ingresso_fim] as [string, string] | null,
        atualizado: true,
      },
      900,
    )
  },

  investimentoPorDia: (lancamentoId: string, filtro?: Filtro) => {
    const lanc = buscar(lancamentoId)
    return responder(lanc ? gastoNoPeriodo(lanc, filtro) : [], 350)
  },
}
