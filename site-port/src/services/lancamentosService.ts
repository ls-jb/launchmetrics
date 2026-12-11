import {
  lancamentos,
  utmPorCanal,
  velocidadePorLancamento,
  type LancamentoBase,
} from '@/mock/lancamentosMock'
import { HOJE, arredondar, falhar, novoId, responder, rng } from '@/mock/util'
import type {
  Lancamento,
  NovoLancamentoPayload,
  SendflowLeads,
  StatusLancamento,
} from '@/types'

// Modo demonstração: mesma interface do service real, dados em memória.

export type LancamentoCreatePayload = NovoLancamentoPayload

export interface LancamentoUpdatePayload {
  nome?: string
  status?: StatusLancamento
  data_inicio?: string | null
  data_fim?: string | null
  meta_leads?: number | null
  teto_investimento?: number | null
  meta_roas?: number | null
  meta_receita?: number | null
  meta_ad_account_id?: string | null
  meta_filtro_nome?: string | null
  meta_contas_extras?: { ad_account_id: string; filtro_nome: string | null }[] | null
  sendflow_release_id?: string | null
}

export interface SyncMetaLancamentoResposta {
  investimento: number
  periodo: [string, string] | null
  atualizado: boolean
}

export interface CanalUpdatePayload {
  id: string
  investimento: number
}

/** Calcula os derivados (as fórmulas de negócio do CLAUDE.md). */
function comMetricas(l: LancamentoBase): Lancamento {
  const total_leads = l.canais.reduce((s, c) => s + c.leads, 0)
  const investimento_total = arredondar(l.canais.reduce((s, c) => s + c.investimento, 0))
  return {
    ...l,
    total_leads,
    investimento_total,
    cpl: total_leads > 0 ? arredondar(investimento_total / total_leads) : 0,
    roas: investimento_total > 0 ? arredondar(l.receita_total / investimento_total) : 0,
  }
}

const NAO_ENCONTRADO = 'Lançamento não encontrado'
const buscar = (id: string) => lancamentos.find((l) => l.id === id)

function sincronizar(l: LancamentoBase): SyncMetaLancamentoResposta {
  const meta = l.canais.find((c) => c.nome === 'Meta Ads')
  if (!l.meta_ad_account_id || !meta) return { investimento: 0, periodo: null, atualizado: false }
  meta.investimento = arredondar(meta.investimento * (1 + rng() * 0.03))
  const fim = l.data_fim && l.data_fim < HOJE ? l.data_fim : HOJE
  return { investimento: meta.investimento, periodo: [l.data_inicio ?? fim, fim], atualizado: true }
}

export const lancamentosService = {
  listar: () =>
    responder(
      lancamentos
        .map(comMetricas)
        .sort((a, b) => (b.data_inicio ?? '').localeCompare(a.data_inicio ?? '')),
    ),

  obter: (id: string) => {
    const l = buscar(id)
    return l ? responder(comMetricas(l)) : falhar(NAO_ENCONTRADO)
  },

  criar: (dados: LancamentoCreatePayload) => {
    if (!dados.nome.trim()) return falhar('nome: campo obrigatório')
    const novo: LancamentoBase = {
      id: novoId('lanc'),
      nome: dados.nome.trim(),
      status: 'pre_lancamento',
      data_inicio: dados.data_inicio ?? null,
      data_fim: dados.data_fim ?? null,
      meta_leads: dados.meta_leads ?? null,
      teto_investimento: dados.teto_investimento ?? null,
      meta_roas: null,
      meta_receita: null,
      meta_ad_account_id: null,
      meta_filtro_nome: null,
      meta_contas_extras: null,
      sendflow_release_id: null,
      webhook_token: Math.floor(rng() * 1e16).toString(36),
      criado_em: new Date().toISOString(),
      receita_total: 0,
      canais: [],
    }
    lancamentos.push(novo)
    velocidadePorLancamento.set(novo.id, [])
    return responder(comMetricas(novo))
  },

  atualizar: (id: string, dados: LancamentoUpdatePayload) => {
    const l = buscar(id)
    if (!l) return falhar(NAO_ENCONTRADO)
    Object.assign(l, dados)
    return responder(comMetricas(l))
  },

  deletar: (id: string) => {
    const idx = lancamentos.findIndex((l) => l.id === id)
    if (idx < 0) return falhar(NAO_ENCONTRADO)
    lancamentos.splice(idx, 1)
    return responder(undefined)
  },

  atualizarCanais: (id: string, canais: CanalUpdatePayload[]) => {
    const l = buscar(id)
    if (!l) return falhar(NAO_ENCONTRADO)
    for (const { id: canalId, investimento } of canais) {
      const canal = l.canais.find((c) => c.id === canalId)
      if (canal) canal.investimento = investimento
    }
    return responder(comMetricas(l))
  },

  velocidadeLeads: (id: string) => responder(velocidadePorLancamento.get(id) ?? []),

  leadsPorUtmContent: (_id: string, canalId: string) => responder(utmPorCanal.get(canalId) ?? []),

  sincronizarMeta: (id: string) => {
    const l = buscar(id)
    return l ? responder(sincronizar(l), 900) : falhar(NAO_ENCONTRADO)
  },

  sendflowLeads: (id: string) => {
    const l = buscar(id)
    if (!l) return falhar(NAO_ENCONTRADO)
    if (!l.sendflow_release_id) return falhar('Lançamento sem campanha SendFlow vinculada')
    const total = Math.round(comMetricas(l).total_leads * 0.71)
    const resposta: SendflowLeads = {
      total,
      grupos_count: Math.max(1, Math.ceil(total / 950)),
      release_id: l.sendflow_release_id,
    }
    return responder(resposta)
  },

  debugSendflow: (id: string) =>
    responder<Record<string, unknown>>({
      modo: 'demonstração',
      lancamento_id: id,
      token_configurado: true,
      observacao: 'Nesta versão de portfólio não há conexão real com o SendFlow.',
    }),
}
