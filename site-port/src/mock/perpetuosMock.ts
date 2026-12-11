import type { CategoriaPerpetuo, Perpetuo, PerpetuoAporte } from '@/types'

import { P1, P2, type OfertaCatalogo } from './catalogo'
import { HOJE, arredondar, diaRelativo, diasEntre, novoId, rng } from './util'
import { vendasEfetivas } from './vendasMock'

export interface PerpetuoOfertaMock {
  id: string
  perpetuo_id: string
  oferta_codigo: string
  oferta_nome: string | null
  categoria: CategoriaPerpetuo | null
}

export interface PerpetuoAporteMock extends PerpetuoAporte {
  perpetuo_id: string
}

export const DESCRICAO_META = 'Meta Ads — sync automático'

export const perpetuos: Perpetuo[] = []
export const perpetuoOfertas: PerpetuoOfertaMock[] = []
export const perpetuoAportes: PerpetuoAporteMock[] = []

/** Mesma heurística do backend: categoria pelo nome da oferta. */
export function categoriaPeloNome(nome: string | null): CategoriaPerpetuo {
  const n = (nome ?? '').toLowerCase()
  if (n.includes('order bump') || n.includes('orderbump')) return 'Order Bump'
  if (n.includes('upupsell') || n.includes('up upsell')) return 'UpUpsell'
  if (n.includes('upsell')) return 'Upsell'
  if (n.includes('downsell')) return 'Downsell'
  if (n.includes('principal')) return 'Principal'
  return 'Outros'
}

export function categoriaEfetiva(o: PerpetuoOfertaMock): CategoriaPerpetuo {
  return o.categoria ?? categoriaPeloNome(o.oferta_nome)
}

/** Gera 1 aporte por dia ≈ receita do dia / ROAS alvo (com ruído). */
function gerarAportes(perp: Perpetuo, codigos: string[], roasAlvo: number): void {
  const receitaDia = new Map<string, number>()
  for (const e of vendasEfetivas(perp.data_inicio, HOJE, (v) => codigos.includes(v.oferta_codigo ?? ''))) {
    receitaDia.set(e.dia, (receitaDia.get(e.dia) ?? 0) + e.valor)
  }
  let suavizado = 0
  for (const dia of diasEntre(perp.data_inicio, HOJE)) {
    const receita = receitaDia.get(dia) ?? 0
    suavizado = suavizado === 0 ? receita : suavizado * 0.6 + receita * 0.4
    const valor = arredondar((suavizado / roasAlvo) * (0.85 + rng() * 0.3))
    perpetuoAportes.push({ id: novoId('aporte'), perpetuo_id: perp.id, dia, valor, descricao: DESCRICAO_META })
  }
}

function criarPerpetuo(
  nome: string,
  inicioOffset: number,
  ofertas: OfertaCatalogo[],
  metaConta: string,
  roasAlvo: number,
): Perpetuo {
  const perp: Perpetuo = {
    id: novoId('perp'),
    nome,
    data_inicio: diaRelativo(inicioOffset),
    investimento: 0,
    meta_ad_account_id: metaConta,
    meta_filtro_nome: 'PERPETUO',
  }
  perpetuos.push(perp)
  for (const o of ofertas) {
    perpetuoOfertas.push({
      id: novoId('perpof'),
      perpetuo_id: perp.id,
      oferta_codigo: o.codigo,
      oferta_nome: o.nome,
      categoria: null,
    })
  }
  gerarAportes(perp, ofertas.map((o) => o.codigo), roasAlvo)
  return perp
}

criarPerpetuo('Perpétuo — Produto 1', -120, Object.values(P1), 'act_1000000001', 2.1)
criarPerpetuo('Perpétuo — Produto 2', -75, Object.values(P2), 'act_1000000002', 1.75)
