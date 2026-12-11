import type { CSSProperties } from 'react'

import type { SituacaoCampanha } from '@/types'

/** Cor de cada situação da linha (a situação vem decidida do backend).
 * Mesmos tons de sucesso / atenção / erro do resto do dash. */
export const COR_SITUACAO: Record<SituacaoCampanha, string | null> = {
  lucrativa: '#3ECFB2',
  abaixo: '#F59E0B',
  sem_venda: '#EF4444',
  neutra: null,
}

/** Nome + 10 colunas de número. */
export const GRADE_CAMPANHAS = 'minmax(340px, 3.6fr) repeat(10, minmax(76px, 1fr))'
export const LARGURA_MINIMA_CAMPANHAS = 1220
/** Recuo de cada nível (campanha → conjunto → anúncio). */
export const RECUO_NIVEL = 20

export const linhaCampanha: CSSProperties = {
  display: 'grid',
  gridTemplateColumns: GRADE_CAMPANHAS,
  gap: 8,
  alignItems: 'center',
  background: 'var(--surface)',
  border: '1px solid var(--border)',
  borderRadius: 8,
  padding: '9px 12px',
  fontSize: 12,
  color: 'var(--text)',
}

/** Fundo e faixa lateral da linha conforme a situação. */
export function corDaLinha(situacao: SituacaoCampanha): CSSProperties {
  const cor = COR_SITUACAO[situacao]
  if (!cor) return {}
  return {
    background: `${cor}26`,
    borderColor: `${cor}66`,
    boxShadow: `inset 3px 0 0 ${cor}`,
  }
}

export const celulaNumeroCampanha: CSSProperties = {
  textAlign: 'right',
  fontVariantNumeric: 'tabular-nums',
  whiteSpace: 'nowrap',
}

export const avisoAtencao: CSSProperties = {
  background: '#F59E0B11',
  border: '1px solid #F59E0B44',
  borderRadius: 8,
  padding: '10px 14px',
  color: 'var(--text)',
  fontSize: 13,
  lineHeight: 1.5,
}
