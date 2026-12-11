import { arredondar, diaDaVenda, falhar, novoId, responder } from '@/mock/util'
import {
  marcarAlteracao,
  precosOferta,
  vendas,
  vendasEfetivas,
  type VendaEfetiva,
} from '@/mock/vendasMock'
import type {
  DuplicadasPaginado,
  OfertaBreakdown,
  PontoReceita,
  ProdutoRanking,
  ResumoVendas,
  Venda,
  VendaDuplicada,
  VendaManualCreatePayload,
} from '@/types'

// Modo demonstração: mesma interface do service real, mas os dados vêm
// da base fictícia em memória (src/mock). Nenhuma chamada de rede.

export interface FiltroVendas {
  inicio: string // YYYY-MM-DD
  fim: string // YYYY-MM-DD
  produtos?: string[]
  oferta?: string | null
  plataforma?: string | null
  limit?: number
}

function efetivasDoFiltro(f: FiltroVendas): VendaEfetiva[] {
  return vendasEfetivas(f.inicio, f.fim, (v) => {
    if (f.produtos && f.produtos.length > 0 && !f.produtos.includes(v.produto)) return false
    if (f.oferta && v.oferta !== f.oferta) return false
    return true
  })
}

function agruparPor<K>(
  lista: VendaEfetiva[],
  chave: (e: VendaEfetiva) => K,
): Map<K, { quantidade: number; receita: number; max: number }> {
  const mapa = new Map<K, { quantidade: number; receita: number; max: number }>()
  for (const e of lista) {
    const k = chave(e)
    const atual = mapa.get(k) ?? { quantidade: 0, receita: 0, max: 0 }
    atual.quantidade++
    atual.receita += e.valor
    atual.max = Math.max(atual.max, e.valor)
    mapa.set(k, atual)
  }
  return mapa
}

function listarDuplicadas(filtros?: {
  produtos?: string[]
  email?: string
  inicio?: string
  fim?: string
}): VendaDuplicada[] {
  const ordenadas = [...vendas]
    // Recorrências de assinatura (seq>1) não são recompra — ficam de fora
    .filter((v) => v.status === 'aprovada' && v.comprador_email && v.oferta_codigo && (v.recorrencia_seq ?? 1) <= 1)
    .sort((a, b) => a.data_venda.localeCompare(b.data_venda))
  const vistas = new Set<string>()
  const duplicadas: Venda[] = []
  for (const v of ordenadas) {
    const chave = `${v.comprador_email}${v.oferta_codigo}`
    if (vistas.has(chave)) duplicadas.push(v)
    else vistas.add(chave)
  }
  const email = filtros?.email?.trim().toLowerCase()
  return duplicadas
    .filter((v) => {
      const dia = diaDaVenda(v.data_venda)
      if (filtros?.produtos?.length && !filtros.produtos.includes(v.produto)) return false
      if (email && !v.comprador_email?.toLowerCase().includes(email)) return false
      if (filtros?.inicio && dia < filtros.inicio) return false
      if (filtros?.fim && dia > filtros.fim) return false
      return true
    })
    .reverse()
    .map((v) => ({
      id: v.id,
      data_venda: v.data_venda,
      produto: v.produto,
      oferta_nome: v.oferta_nome,
      oferta_codigo: v.oferta_codigo,
      valor: v.valor,
      status: v.status,
      plataforma: v.plataforma,
      comprador_email: v.comprador_email,
      comprador_nome: v.comprador_nome,
      forcar_no_dash: v.forcar_no_dash,
    }))
}

function criarVendaManual(dados: VendaManualCreatePayload): Venda[] {
  const qtd = Math.max(dados.quantidade ?? 1, 1)
  const criadas: Venda[] = []
  for (let i = 0; i < qtd; i++) {
    const data = `${dados.data_venda.slice(0, 10)}T12:00:00-03:00`
    const venda: Venda = {
      id: novoId('venda'),
      plataforma: 'Manual',
      external_id: null,
      produto: dados.produto,
      oferta: dados.oferta ?? null,
      oferta_nome: dados.oferta_nome ?? null,
      oferta_codigo: dados.oferta_codigo ?? null,
      tipo: dados.tipo ?? 'unica',
      recorrencia_seq: dados.recorrencia_seq ?? null,
      assinatura_id: dados.assinatura_id ?? null,
      metodo_pagamento: dados.metodo_pagamento,
      valor: dados.valor,
      status: 'aprovada',
      comprador_nome: dados.comprador_nome ?? null,
      comprador_email: dados.comprador_email ?? null,
      data_venda: data,
      criado_em: new Date().toISOString(),
      forcar_no_dash: false,
    }
    vendas.push(venda)
    criadas.push(venda)
  }
  marcarAlteracao()
  return criadas
}

export const vendasService = {
  listar: (f: FiltroVendas) => {
    const lista = vendas
      .filter((v) => {
        const dia = diaDaVenda(v.data_venda)
        if (dia < f.inicio || dia > f.fim || v.status !== 'aprovada') return false
        if (f.produtos?.length && !f.produtos.includes(v.produto)) return false
        if (f.oferta && v.oferta !== f.oferta) return false
        if (f.plataforma && v.plataforma !== f.plataforma) return false
        return true
      })
      .sort((a, b) => b.data_venda.localeCompare(a.data_venda))
      .slice(0, f.limit ?? 500)
    return responder(lista)
  },

  criarManual: (dados: VendaManualCreatePayload) => {
    if (!dados.produto.trim()) return falhar('produto: campo obrigatório')
    if (!(dados.valor > 0)) return falhar('valor: deve ser maior que zero')
    return responder(criarVendaManual(dados).at(-1) as Venda)
  },

  remover: (id: string) => {
    const idx = vendas.findIndex((v) => v.id === id)
    if (idx < 0) return falhar('Venda não encontrada')
    if (vendas[idx].plataforma !== 'Manual') {
      return falhar('Só é possível remover vendas cadastradas manualmente')
    }
    vendas.splice(idx, 1)
    marcarAlteracao()
    return responder(undefined)
  },

  resumo: (f: FiltroVendas) => {
    const lista = efetivasDoFiltro(f)
    const receita = lista.reduce((s, e) => s + e.valor, 0)
    const resumo: ResumoVendas = {
      receita_total: arredondar(receita),
      quantidade: lista.length,
      ticket_medio: lista.length > 0 ? arredondar(receita / lista.length) : 0,
    }
    return responder(resumo)
  },

  porDia: (f: FiltroVendas) => {
    const mapa = agruparPor(efetivasDoFiltro(f), (e) => e.dia)
    const pontos: PontoReceita[] = [...mapa.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([data, m]) => ({ data, receita: arredondar(m.receita), quantidade: m.quantidade }))
    return responder(pontos)
  },

  porProduto: (f: FiltroVendas) => {
    const mapa = agruparPor(efetivasDoFiltro(f), (e) => e.venda.produto)
    const ranking: ProdutoRanking[] = [...mapa.entries()]
      .map(([produto, m]) => ({ produto, quantidade: m.quantidade, receita: arredondar(m.receita) }))
      .sort((a, b) => b.receita - a.receita)
    return responder(ranking)
  },

  produtos: () => {
    const nomes = new Set(vendas.filter((v) => v.status === 'aprovada').map((v) => v.produto))
    return responder([...nomes].sort((a, b) => a.localeCompare(b, 'pt-BR')))
  },

  ofertasPorProduto: (produto: string, inicio: string, fim: string) => {
    const lista = vendasEfetivas(inicio, fim, (v) => v.produto === produto)
    const mapa = agruparPor(lista, (e) => `${e.venda.oferta_nome ?? ''}|${e.venda.oferta_codigo ?? ''}`)
    const ofertas: OfertaBreakdown[] = [...mapa.entries()]
      .map(([chave, m]) => {
        const [nome, codigo] = chave.split('|')
        return {
          oferta_nome: nome || null,
          oferta_codigo: codigo || null,
          valor_oferta: m.max,
          quantidade: m.quantidade,
          receita: arredondar(m.receita),
          valor_override: codigo ? (precosOferta.get(codigo) ?? null) : null,
        }
      })
      .sort((a, b) => b.receita - a.receita)
    return responder(ofertas)
  },

  definirPrecoOferta: (oferta_codigo: string, oferta_nome: string | null, valor: number) => {
    if (!(valor > 0)) return falhar('valor: deve ser maior que zero')
    precosOferta.set(oferta_codigo, valor)
    marcarAlteracao()
    return responder({ oferta_codigo, oferta_nome, valor })
  },

  duplicadas: (
    page: number,
    size = 15,
    filtros?: {
      produtos?: string[]
      email?: string
      inicio?: string
      fim?: string
    },
  ) => {
    const todas = listarDuplicadas(filtros)
    const resposta: DuplicadasPaginado = {
      items: todas.slice((page - 1) * size, page * size),
      total: todas.length,
      page,
      size,
    }
    return responder(resposta)
  },

  forcarNoDash: (id: string, forcar: boolean) => {
    const venda = vendas.find((v) => v.id === id)
    if (!venda) return falhar('Venda não encontrada')
    venda.forcar_no_dash = forcar
    marcarAlteracao()
    return responder(venda)
  },
}
