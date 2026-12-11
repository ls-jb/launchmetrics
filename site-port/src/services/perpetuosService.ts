import {
  DESCRICAO_META,
  categoriaEfetiva,
  perpetuoAportes,
  perpetuoOfertas,
  perpetuos,
  type PerpetuoOfertaMock,
} from '@/mock/perpetuosMock'
import { HOJE, arredondar, diasEntre, falhar, novoId, responder, rng, somarDias } from '@/mock/util'
import { vendas, vendasEfetivas } from '@/mock/vendasMock'
import type {
  CategoriaPerpetuo,
  OfertaDisponivel,
  OfertaDoDiaPerp,
  Perpetuo,
  PerpetuoAporte,
  PerpetuoCompleto,
  PerpetuoOfertaDetalhe,
  PontoInvestimentoDia,
  PontoVendaCategoriaPerp,
} from '@/types'

// Modo demonstração: mesma interface do service real, dados em memória.

export interface NovoPerpetuoPayload {
  nome: string
  data_inicio: string // YYYY-MM-DD
  investimento?: number | null
}

export interface AtualizarPerpetuoPayload {
  nome?: string
  data_inicio?: string
  investimento?: number | null
  meta_ad_account_id?: string | null
  meta_filtro_nome?: string | null
}

export interface NovoAportePayload {
  dia: string // YYYY-MM-DD
  valor: number
  descricao?: string | null
}

export interface NovaOfertaPayload {
  oferta_codigo: string
  oferta_nome?: string | null
  /** Categoria explícita. Se omitida ou null, usa a heurística pelo nome. */
  categoria?: CategoriaPerpetuo | null
}

export interface AtualizarOfertaPayload {
  /** null limpa a categoria explícita — volta à heurística. */
  categoria: CategoriaPerpetuo | null
}

interface Janela {
  perp: Perpetuo
  inicio: string
  fim: string
  ofertas: PerpetuoOfertaMock[]
}

function janela(id: string, inicio?: string, fim?: string): Janela | null {
  const perp = perpetuos.find((p) => p.id === id)
  if (!perp) return null
  const ofertas = perpetuoOfertas.filter((o) => o.perpetuo_id === id)
  return { perp, inicio: inicio ?? perp.data_inicio, fim: fim ?? HOJE, ofertas }
}

function efetivasDoPerpetuo(j: Janela, inicio = j.inicio, fim = j.fim) {
  const codigos = new Set(j.ofertas.map((o) => o.oferta_codigo))
  return vendasEfetivas(inicio, fim, (v) => codigos.has(v.oferta_codigo ?? ''))
}

function detalharOfertas(j: Janela): PerpetuoOfertaDetalhe[] {
  const efetivas = efetivasDoPerpetuo(j)
  return j.ofertas.map((o) => {
    const daOferta = efetivas.filter((e) => e.venda.oferta_codigo === o.oferta_codigo)
    const receita = daOferta.reduce((s, e) => s + e.valor, 0)
    const hotmart = daOferta.filter((e) => e.venda.plataforma === 'Hotmart')
    return {
      id: o.id,
      oferta_codigo: o.oferta_codigo,
      oferta_nome: o.oferta_nome,
      categoria: categoriaEfetiva(o),
      quantidade: daOferta.length,
      receita: arredondar(receita),
      receita_hotmart: arredondar(hotmart.reduce((s, e) => s + e.valor, 0)),
    }
  })
}

function montarCompleto(j: Janela): PerpetuoCompleto {
  const ofertas = detalharOfertas(j)
  const aportes = perpetuoAportes
    .filter((a) => a.perpetuo_id === j.perp.id)
    .sort((a, b) => a.dia.localeCompare(b.dia))
    .map(({ id, dia, valor, descricao }) => ({ id, dia, valor, descricao }))
  const investimento = aportes
    .filter((a) => a.dia >= j.inicio && a.dia <= j.fim)
    .reduce((s, a) => s + a.valor, 0)
  return {
    perpetuo: j.perp,
    inicio: j.inicio,
    fim: j.fim,
    ofertas,
    aportes,
    investimento_total: arredondar(investimento),
    receita_total: arredondar(ofertas.reduce((s, o) => s + o.receita, 0)),
    quantidade_total: ofertas.reduce((s, o) => s + o.quantidade, 0),
  }
}

function vendasPorDiaCategoria(j: Janela): PontoVendaCategoriaPerp[] {
  const catPorCodigo = new Map(j.ofertas.map((o) => [o.oferta_codigo, categoriaEfetiva(o)]))
  const mapa = new Map<string, PontoVendaCategoriaPerp>()
  for (const e of efetivasDoPerpetuo(j)) {
    const categoria = catPorCodigo.get(e.venda.oferta_codigo ?? '') ?? 'Outros'
    const chave = `${e.dia}|${categoria}`
    const ponto = mapa.get(chave) ?? { dia: e.dia, categoria, quantidade: 0, receita: 0 }
    ponto.quantidade++
    ponto.receita = arredondar(ponto.receita + e.valor)
    mapa.set(chave, ponto)
  }
  return [...mapa.values()].sort((a, b) => a.dia.localeCompare(b.dia))
}

function ofertasDoDia(j: Janela, dia: string): OfertaDoDiaPerp[] {
  const porCodigo = new Map(j.ofertas.map((o) => [o.oferta_codigo, o]))
  const mapa = new Map<string, OfertaDoDiaPerp>()
  for (const e of efetivasDoPerpetuo(j, dia, dia)) {
    const o = porCodigo.get(e.venda.oferta_codigo ?? '')
    if (!o) continue
    const categoria = categoriaEfetiva(o)
    const chave = `${e.venda.produto}|${o.oferta_nome}|${categoria}`
    const item = mapa.get(chave) ?? {
      produto: e.venda.produto,
      oferta_nome: o.oferta_nome,
      oferta_codigo: o.oferta_codigo,
      categoria,
      quantidade: 0,
      receita: 0,
    }
    item.quantidade++
    item.receita = arredondar(item.receita + e.valor)
    mapa.set(chave, item)
  }
  return [...mapa.values()].sort((a, b) => b.receita - a.receita)
}

function listarOfertasDisponiveis(): OfertaDisponivel[] {
  const mapa = new Map<string, OfertaDisponivel>()
  for (const v of vendas) {
    if (v.status !== 'aprovada' || !v.oferta_codigo || mapa.has(v.oferta_codigo)) continue
    mapa.set(v.oferta_codigo, { oferta_codigo: v.oferta_codigo, oferta_nome: v.oferta_nome, produto: v.produto })
  }
  return [...mapa.values()].sort(
    (a, b) => (a.produto ?? '').localeCompare(b.produto ?? '') || (a.oferta_nome ?? '').localeCompare(b.oferta_nome ?? ''),
  )
}

/** Simula o sync com Meta Ads: reescreve os aportes automáticos dos últimos N dias. */
function sincronizar(perp: Perpetuo, dias: number) {
  const inicio = somarDias(HOJE, -Math.max(dias, 0))
  let total = 0
  for (const dia of diasEntre(inicio, HOJE)) {
    const existente = perpetuoAportes.find(
      (a) => a.perpetuo_id === perp.id && a.dia === dia && a.descricao === DESCRICAO_META,
    )
    const base = existente?.valor ?? 1200
    const valor = arredondar(base * (0.97 + rng() * 0.08))
    if (existente) existente.valor = valor
    else perpetuoAportes.push({ id: novoId('aporte'), perpetuo_id: perp.id, dia, valor, descricao: DESCRICAO_META })
    total += valor
  }
  return { dias: dias + 1, total: arredondar(total), periodo: [inicio, HOJE] as [string, string] }
}

const NAO_ENCONTRADO = 'Perpétuo não encontrado'

export const perpetuosService = {
  listar: () => responder([...perpetuos].sort((a, b) => b.data_inicio.localeCompare(a.data_inicio))),

  obter: (id: string, inicio?: string, fim?: string) => {
    const j = janela(id, inicio, fim)
    return j ? responder(montarCompleto(j), 350) : falhar(NAO_ENCONTRADO)
  },

  criar: (dados: NovoPerpetuoPayload) => {
    if (!dados.nome.trim()) return falhar('nome: campo obrigatório')
    const perp: Perpetuo = {
      id: novoId('perp'),
      nome: dados.nome.trim(),
      data_inicio: dados.data_inicio,
      investimento: dados.investimento ?? 0,
      meta_ad_account_id: null,
      meta_filtro_nome: null,
    }
    perpetuos.push(perp)
    return responder(perp)
  },

  atualizar: (id: string, dados: AtualizarPerpetuoPayload) => {
    const perp = perpetuos.find((p) => p.id === id)
    if (!perp) return falhar(NAO_ENCONTRADO)
    if (dados.nome !== undefined) perp.nome = dados.nome
    if (dados.data_inicio !== undefined) perp.data_inicio = dados.data_inicio
    if (dados.investimento !== undefined) perp.investimento = dados.investimento ?? 0
    if (dados.meta_ad_account_id !== undefined) perp.meta_ad_account_id = dados.meta_ad_account_id
    if (dados.meta_filtro_nome !== undefined) perp.meta_filtro_nome = dados.meta_filtro_nome
    return responder(perp)
  },

  remover: (id: string) => {
    const idx = perpetuos.findIndex((p) => p.id === id)
    if (idx < 0) return falhar(NAO_ENCONTRADO)
    perpetuos.splice(idx, 1)
    return responder(undefined)
  },

  adicionarOferta: (perpetuoId: string, dados: NovaOfertaPayload) => {
    const ja = perpetuoOfertas.some((o) => o.perpetuo_id === perpetuoId && o.oferta_codigo === dados.oferta_codigo)
    if (ja) return falhar('Essa oferta já está cadastrada neste perpétuo')
    const nova: PerpetuoOfertaMock = {
      id: novoId('perpof'),
      perpetuo_id: perpetuoId,
      oferta_codigo: dados.oferta_codigo,
      oferta_nome: dados.oferta_nome ?? null,
      categoria: dados.categoria ?? null,
    }
    perpetuoOfertas.push(nova)
    return responder({ id: nova.id, oferta_codigo: nova.oferta_codigo, oferta_nome: nova.oferta_nome })
  },

  atualizarOferta: (ofertaId: string, dados: AtualizarOfertaPayload) => {
    const o = perpetuoOfertas.find((x) => x.id === ofertaId)
    if (!o) return falhar('Oferta não encontrada')
    o.categoria = dados.categoria
    return responder({ id: o.id, oferta_codigo: o.oferta_codigo, oferta_nome: o.oferta_nome, categoria: o.categoria })
  },

  removerOferta: (ofertaId: string) => {
    const idx = perpetuoOfertas.findIndex((o) => o.id === ofertaId)
    if (idx < 0) return falhar('Oferta não encontrada')
    perpetuoOfertas.splice(idx, 1)
    return responder(undefined)
  },

  ofertasDisponiveis: () => responder(listarOfertasDisponiveis()),

  vendasPorDia: (id: string, inicio?: string, fim?: string) => {
    const j = janela(id, inicio, fim)
    return j ? responder(vendasPorDiaCategoria(j), 350) : responder([])
  },

  investimentoPorDia: (id: string, inicio?: string, fim?: string) => {
    const j = janela(id, inicio, fim)
    if (!j) return responder([] as PontoInvestimentoDia[])
    const porDia = new Map<string, number>()
    for (const a of perpetuoAportes) {
      if (a.perpetuo_id !== id || a.dia < j.inicio || a.dia > j.fim) continue
      porDia.set(a.dia, arredondar((porDia.get(a.dia) ?? 0) + a.valor))
    }
    const pontos: PontoInvestimentoDia[] = [...porDia.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([dia, valor]) => ({ dia, valor }))
    return responder(pontos, 350)
  },

  vendasDoDia: (id: string, dia: string) => {
    const j = janela(id)
    return j ? responder(ofertasDoDia(j, dia)) : responder([])
  },

  adicionarAporte: (perpetuoId: string, dados: NovoAportePayload) => {
    if (!(dados.valor > 0)) return falhar('valor: deve ser maior que zero')
    const aporte: PerpetuoAporte = {
      id: novoId('aporte'),
      dia: dados.dia,
      valor: dados.valor,
      descricao: dados.descricao ?? null,
    }
    perpetuoAportes.push({ ...aporte, perpetuo_id: perpetuoId })
    return responder(aporte)
  },

  removerAporte: (aporteId: string) => {
    const idx = perpetuoAportes.findIndex((a) => a.id === aporteId)
    if (idx < 0) return falhar('Aporte não encontrado')
    perpetuoAportes.splice(idx, 1)
    return responder(undefined)
  },

  sincronizarMeta: (perpetuoId: string, dias = 3) => {
    const perp = perpetuos.find((p) => p.id === perpetuoId)
    if (!perp) return falhar(NAO_ENCONTRADO)
    if (!perp.meta_ad_account_id) return falhar('Perpétuo sem conta Meta Ads configurada')
    return responder(sincronizar(perp, dias), 900)
  },
}
