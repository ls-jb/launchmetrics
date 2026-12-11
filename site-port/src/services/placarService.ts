import { P4 } from '@/mock/catalogo'
import { arredondar, falhar, inteiroEntre, novoId, responder } from '@/mock/util'
import { vendasEfetivas } from '@/mock/vendasMock'
import type {
  PlacarCompleto,
  PlacarContagem,
  PlacarLancamento,
  PlacarOferta,
  PlacarRankingItem,
  PlacarTotal,
  PlacarVendedor,
} from '@/types'

// Modo demonstração: mesma interface do service real, dados em memória.
// Regra: total_real vem das VENDAS; total_closers vem das MARCAÇÕES.

export interface OfertaPayload {
  produto: string
  oferta?: string | null
  oferta_codigo?: string | null
  valor: number
}

interface MarcacaoResponse {
  vendedor_id: string
  oferta_id: string
  quantidade: number
}

type OfertaMock = PlacarOferta & { lancamento_id: string }
type VendedorMock = PlacarVendedor & { lancamento_id: string }

const lancamentos: PlacarLancamento[] = []
const ofertas: OfertaMock[] = []
const vendedores: VendedorMock[] = []
const contagens: PlacarContagem[] = []

const VENDEDORES_DEMO = ['Ana', 'Bruno', 'Carla', 'Diego', 'Elisa', 'Felipe']

function semear(nome: string, ativo: boolean, escala: number): void {
  const lanc: PlacarLancamento = { id: novoId('plc'), nome, ativo }
  lancamentos.push(lanc)
  const catalogo = [P4.principal, P4.upsell, P4.downsell]
  const ofs = catalogo.map((o) => ({
    id: novoId('plof'),
    lancamento_id: lanc.id,
    produto: o.produto,
    oferta: o.nome.split(' — ')[1] ?? null,
    oferta_codigo: o.codigo,
    valor: o.valor,
  }))
  ofertas.push(...ofs)
  VENDEDORES_DEMO.forEach((vNome, i) => {
    const v = { id: novoId('vend'), lancamento_id: lanc.id, nome: vNome }
    vendedores.push(v)
    const desempenho = escala * (1.6 - i * 0.22)
    contagens.push({ vendedor_id: v.id, oferta_id: ofs[0].id, quantidade: Math.max(0, Math.round(inteiroEntre(6, 10) * desempenho)) })
    contagens.push({ vendedor_id: v.id, oferta_id: ofs[1].id, quantidade: Math.max(0, Math.round(inteiroEntre(1, 4) * desempenho)) })
    contagens.push({ vendedor_id: v.id, oferta_id: ofs[2].id, quantidade: Math.max(0, Math.round(inteiroEntre(0, 3) * desempenho)) })
  })
}

semear('Placar — Edição 2', true, 1)
semear('Placar — Edição 1', false, 1.1)

/** Total REAL: vendas efetivas das ofertas do placar (histórico todo). */
function totalReal(ofs: OfertaMock[]): PlacarTotal {
  const codigos = new Set(ofs.filter((o) => o.oferta_codigo).map((o) => o.oferta_codigo))
  const produtos = new Set(ofs.filter((o) => !o.oferta_codigo).map((o) => o.produto))
  const lista = vendasEfetivas('0000-01-01', '9999-12-31', (v) =>
    codigos.has(v.oferta_codigo) || produtos.has(v.produto),
  )
  return { quantidade: lista.length, receita: arredondar(lista.reduce((s, e) => s + e.valor, 0)) }
}

function ranking(vends: VendedorMock[], ofs: OfertaMock[]): PlacarRankingItem[] {
  const valorOferta = new Map(ofs.map((o) => [o.id, o.valor]))
  return vends
    .map((v) => {
      const doVendedor = contagens.filter((c) => c.vendedor_id === v.id && valorOferta.has(c.oferta_id))
      return {
        vendedor_id: v.id,
        nome: v.nome,
        quantidade_total: doVendedor.reduce((s, c) => s + c.quantidade, 0),
        receita_total: arredondar(doVendedor.reduce((s, c) => s + c.quantidade * (valorOferta.get(c.oferta_id) ?? 0), 0)),
      }
    })
    .sort((a, b) => b.receita_total - a.receita_total || b.quantidade_total - a.quantidade_total || a.nome.localeCompare(b.nome))
}

function montarPlacar(lanc: PlacarLancamento): PlacarCompleto {
  const ofs = ofertas.filter((o) => o.lancamento_id === lanc.id)
  const vends = vendedores.filter((v) => v.lancamento_id === lanc.id).sort((a, b) => a.nome.localeCompare(b.nome))
  const idsVend = new Set(vends.map((v) => v.id))
  const rank = ranking(vends, ofs)
  return {
    lancamento: lanc,
    ofertas: ofs.map(({ lancamento_id: _l, ...o }) => o),
    vendedores: vends.map(({ lancamento_id: _l, ...v }) => v),
    ranking: rank,
    contagens: contagens.filter((c) => idsVend.has(c.vendedor_id) && c.quantidade > 0),
    total_real: totalReal(ofs),
    total_closers: {
      quantidade: rank.reduce((s, r) => s + r.quantidade_total, 0),
      receita: arredondar(rank.reduce((s, r) => s + r.receita_total, 0)),
    },
  }
}

export const placarService = {
  listarLancamentos: () =>
    responder([...lancamentos].sort((a, b) => Number(b.ativo) - Number(a.ativo))),

  obter: (lancamentoId: string) => {
    const lanc = lancamentos.find((l) => l.id === lancamentoId)
    return lanc ? responder(montarPlacar(lanc)) : falhar('Lançamento não encontrado')
  },

  marcar: (vendedor_id: string, oferta_id: string, delta: 1 | -1) => {
    let c = contagens.find((x) => x.vendedor_id === vendedor_id && x.oferta_id === oferta_id)
    if (!c) {
      c = { vendedor_id, oferta_id, quantidade: 0 }
      contagens.push(c)
    }
    c.quantidade = Math.max(0, c.quantidade + delta)
    return responder<MarcacaoResponse>({ ...c }, 120)
  },

  criarLancamento: (nome: string) => {
    if (!nome.trim()) return falhar('nome: campo obrigatório')
    const lanc: PlacarLancamento = { id: novoId('plc'), nome: nome.trim(), ativo: false }
    lancamentos.push(lanc)
    return responder(lanc)
  },

  atualizarLancamento: (id: string, dados: { nome?: string; ativo?: boolean }) => {
    const lanc = lancamentos.find((l) => l.id === id)
    if (!lanc) return falhar('Lançamento não encontrado')
    if (dados.nome !== undefined) lanc.nome = dados.nome
    if (dados.ativo !== undefined) {
      // só um ativo por vez
      if (dados.ativo) lancamentos.forEach((l) => (l.ativo = false))
      lanc.ativo = dados.ativo
    }
    return responder(lanc)
  },

  removerLancamento: (id: string) => {
    const idx = lancamentos.findIndex((l) => l.id === id)
    if (idx < 0) return falhar('Lançamento não encontrado')
    lancamentos.splice(idx, 1)
    return responder(undefined)
  },

  adicionarOferta: (lancamentoId: string, dados: OfertaPayload) => {
    const nova: OfertaMock = {
      id: novoId('plof'),
      lancamento_id: lancamentoId,
      produto: dados.produto,
      oferta: dados.oferta ?? null,
      oferta_codigo: dados.oferta_codigo ?? null,
      valor: dados.valor,
    }
    ofertas.push(nova)
    const { lancamento_id: _l, ...resposta } = nova
    return responder<PlacarOferta>(resposta)
  },

  removerOferta: (ofertaId: string) => {
    const idx = ofertas.findIndex((o) => o.id === ofertaId)
    if (idx < 0) return falhar('Oferta não encontrada')
    ofertas.splice(idx, 1)
    return responder(undefined)
  },

  adicionarVendedor: (lancamentoId: string, nome: string) => {
    if (!nome.trim()) return falhar('nome: campo obrigatório')
    const novo: VendedorMock = { id: novoId('vend'), lancamento_id: lancamentoId, nome: nome.trim() }
    vendedores.push(novo)
    return responder<PlacarVendedor>({ id: novo.id, nome: novo.nome })
  },

  removerVendedor: (vendedorId: string) => {
    const idx = vendedores.findIndex((v) => v.id === vendedorId)
    if (idx < 0) return falhar('Vendedor não encontrado')
    vendedores.splice(idx, 1)
    return responder(undefined)
  },
}
