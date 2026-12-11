import type { Oferta } from '@/types'

/** Oferta fictícia do catálogo da demo. */
export interface OfertaCatalogo {
  codigo: string
  nome: string
  produto: string
  oferta: Oferta
  valor: number
}

function oferta(
  codigo: string,
  produto: string,
  sufixo: string,
  tipo: Oferta,
  valor: number,
): OfertaCatalogo {
  return { codigo, produto, nome: `${produto} — ${sufixo}`, oferta: tipo, valor }
}

// Produto 1 e Produto 2 — vendidos no perpétuo (funil com bumps/upsells)
export const P1 = {
  principal: oferta('p1prin', 'Produto 1', 'Principal', 'Principal', 497),
  bump: oferta('p1bump', 'Produto 1', 'Order Bump', 'Order Bump', 47),
  upsell: oferta('p1up01', 'Produto 1', 'Upsell', 'Upsell', 297),
  upupsell: oferta('p1upup', 'Produto 1', 'UpUpsell', 'Upsell', 197),
  downsell: oferta('p1down', 'Produto 1', 'Downsell', 'Downsell', 147),
}

export const P2 = {
  principal: oferta('p2prin', 'Produto 2', 'Principal', 'Principal', 197),
  bump: oferta('p2bump', 'Produto 2', 'Order Bump', 'Order Bump', 37),
  upsell: oferta('p2up01', 'Produto 2', 'Upsell', 'Upsell', 97),
  downsell: oferta('p2down', 'Produto 2', 'Downsell', 'Downsell', 67),
}

// Produto 3 — ingresso do lançamento pago
export const P3 = {
  ingresso: oferta('p3ingr', 'Produto 3', 'Ingresso', 'Principal', 47),
  bump: oferta('p3bump', 'Produto 3', 'Order Bump Gravações', 'Order Bump', 27),
  vip: oferta('p3vip0', 'Produto 3', 'Upsell Ingresso VIP', 'Upsell', 97),
}

// Produto 4 — produto principal vendido no carrinho do lançamento pago
export const P4 = {
  principal: oferta('p4prin', 'Produto 4', 'Principal', 'Principal', 1997),
  bump: oferta('p4bump', 'Produto 4', 'Order Bump Bônus', 'Order Bump', 197),
  upsell: oferta('p4up01', 'Produto 4', 'Upsell Mentoria', 'Upsell', 997),
  downsell: oferta('p4down', 'Produto 4', 'Downsell Parcelado', 'Downsell', 997),
}

// Produto 5 — assinatura mensal (gera recorrências, que o dash ignora)
export const P5 = {
  mensal: oferta('p5mens', 'Produto 5', 'Assinatura Mensal', 'Principal', 67),
}

// Produto 6 — produto avulso de ticket baixo
export const P6 = {
  principal: oferta('p6prin', 'Produto 6', 'Principal', 'Principal', 37),
}

export const TODAS_OFERTAS: OfertaCatalogo[] = [
  ...Object.values(P1),
  ...Object.values(P2),
  ...Object.values(P3),
  ...Object.values(P4),
  ...Object.values(P5),
  ...Object.values(P6),
]
