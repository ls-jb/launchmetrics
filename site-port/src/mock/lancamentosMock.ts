import type { Lancamento, LeadsPorUtmContent, PontoVelocidade, StatusLancamento } from '@/types'

import { HOJE, arredondar, diaRelativo, diasEntre, menorDia, novoId, poisson, rng } from './util'

/** Lançamento "cru" — os derivados (totais, CPL, ROAS) são calculados na leitura. */
export type LancamentoBase = Omit<Lancamento, 'total_leads' | 'investimento_total' | 'cpl' | 'roas'>

export const lancamentos: LancamentoBase[] = []
export const velocidadePorLancamento = new Map<string, PontoVelocidade[]>()
export const utmPorCanal = new Map<string, LeadsPorUtmContent[]>()

interface CanalConfig {
  nome: string
  share: number
  cpl: number
  utms: string[]
}

const CRIATIVOS = Array.from({ length: 8 }, (_, i) => `criativo-${String(i + 1).padStart(2, '0')}`)

const CANAIS: CanalConfig[] = [
  { nome: 'Meta Ads', share: 0.58, cpl: 3.4, utms: CRIATIVOS },
  { nome: 'Google Ads', share: 0.14, cpl: 5.1, utms: ['pesquisa-marca', 'pesquisa-tema', 'display'] },
  { nome: 'YouTube', share: 0.1, cpl: 4.3, utms: ['video-aula-01', 'video-aula-02', 'shorts'] },
  { nome: 'Instagram Orgânico', share: 0.09, cpl: 0, utms: ['bio', 'stories', 'reels'] },
  { nome: 'E-mail', share: 0.06, cpl: 0, utms: ['newsletter', 'reengajamento'] },
  { nome: 'Outros', share: 0.03, cpl: 0, utms: ['indicacao', 'sem-utm'] },
]

/** Divide `total` em partes com pesos decrescentes (efeito "cauda longa"). */
function distribuir(total: number, rotulos: string[]): LeadsPorUtmContent[] {
  const pesos = rotulos.map((_, i) => (1 / (i + 1.3)) * (0.7 + rng() * 0.6))
  const soma = pesos.reduce((s, p) => s + p, 0)
  let restante = total
  const itens = rotulos.map((utm_content, i) => {
    const quantidade = i === rotulos.length - 1 ? restante : Math.round((total * pesos[i]) / soma)
    restante -= quantidade
    return { utm_content, quantidade: Math.max(quantidade, 0) }
  })
  return itens.sort((a, b) => b.quantidade - a.quantidade)
}

/** Curva de captação: pico nos primeiros dias, platô e retomada no fim. */
function gerarVelocidade(inicio: string, fim: string, mediaDia: number): PontoVelocidade[] {
  const dias = diasEntre(inicio, menorDia(fim, HOJE))
  const total = diasEntre(inicio, fim).length
  return dias.map((dia, i) => {
    const t = i / Math.max(total - 1, 1)
    const curva = 1.35 - 0.9 * t + 1.1 * Math.pow(t, 4)
    return { dia, leads: poisson(mediaDia * curva) }
  })
}

interface NovoLancMock {
  nome: string
  status: StatusLancamento
  inicio: number
  fim: number
  mediaDia: number
  metaLeads: number
  teto: number
  metaRoas: number
  metaReceita: number
  receita: number
  sendflow?: boolean
}

function criarLancamento(cfg: NovoLancMock): void {
  const id = novoId('lanc')
  const data_inicio = diaRelativo(cfg.inicio)
  const data_fim = diaRelativo(cfg.fim)
  const serie = data_inicio <= HOJE ? gerarVelocidade(data_inicio, data_fim, cfg.mediaDia) : []
  const totalLeads = serie.reduce((s, p) => s + p.leads, 0)
  velocidadePorLancamento.set(id, serie)

  let restante = totalLeads
  const canais = totalLeads === 0 ? [] : CANAIS.map((c, i) => {
    const canalId = novoId('canal')
    const leads = i === CANAIS.length - 1 ? restante : Math.round(totalLeads * c.share)
    restante -= leads
    utmPorCanal.set(canalId, distribuir(leads, c.utms))
    const investimento = arredondar(leads * c.cpl * (0.9 + rng() * 0.2))
    return { id: canalId, nome: c.nome, leads, investimento }
  })

  lancamentos.push({
    id,
    nome: cfg.nome,
    status: cfg.status,
    data_inicio,
    data_fim,
    meta_leads: cfg.metaLeads,
    teto_investimento: cfg.teto,
    meta_roas: cfg.metaRoas,
    meta_receita: cfg.metaReceita,
    meta_ad_account_id: 'act_1000000004',
    meta_filtro_nome: cfg.nome.toUpperCase().replace(/\s+/g, '_'),
    meta_contas_extras: null,
    sendflow_release_id: cfg.sendflow ? `release-demo-${id.slice(-4)}` : null,
    webhook_token: Math.floor(rng() * 1e16).toString(36) + Math.floor(rng() * 1e16).toString(36),
    criado_em: `${diaRelativo(cfg.inicio - 12)}T10:00:00-03:00`,
    receita_total: cfg.receita,
    canais,
  })
}

criarLancamento({
  nome: 'Lançamento 1', status: 'encerrado', inicio: -140, fim: -112, mediaDia: 900,
  metaLeads: 25_000, teto: 110_000, metaRoas: 3, metaReceita: 320_000, receita: 341_870,
})
criarLancamento({
  nome: 'Lançamento 2', status: 'encerrado', inicio: -96, fim: -70, mediaDia: 1_050,
  metaLeads: 28_000, teto: 120_000, metaRoas: 3, metaReceita: 380_000, receita: 356_420,
})
criarLancamento({
  nome: 'Lançamento 3', status: 'carrinho', inicio: -24, fim: -3, mediaDia: 1_180,
  metaLeads: 30_000, teto: 130_000, metaRoas: 3.2, metaReceita: 420_000, receita: 188_340, sendflow: true,
})
criarLancamento({
  nome: 'Lançamento 4', status: 'captacao', inicio: -8, fim: 18, mediaDia: 760,
  metaLeads: 22_000, teto: 90_000, metaRoas: 3, metaReceita: 280_000, receita: 0, sendflow: true,
})
criarLancamento({
  nome: 'Lançamento 5', status: 'pre_lancamento', inicio: 25, fim: 52, mediaDia: 800,
  metaLeads: 26_000, teto: 100_000, metaRoas: 3, metaReceita: 300_000, receita: 0,
})
