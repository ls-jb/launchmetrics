import type { CSSProperties } from 'react'

import { ABAS_PERPETUO, type AbaPerpetuo } from '@/hooks/useAbasPerpetuo'

const ROTULO_ABA: Record<AbaPerpetuo, string> = {
  ofertas: 'Ofertas',
  vsls: 'VSLs',
  campanhas: 'Campanhas',
}

/** Barra de abas do detalhe do perpétuo. Fica abaixo dos blocos do topo,
 * que valem pra todas as abas. Com a aba de VSLs oculta, sobra um "+ VSLs"
 * discreto no fim da barra pra trazer de volta. */
export function AbasPerpetuo({
  aba,
  onMudar,
  vslOculta,
  onMostrarVsl,
}: {
  aba: AbaPerpetuo
  onMudar: (aba: AbaPerpetuo) => void
  vslOculta: boolean
  onMostrarVsl: () => void
}) {
  const visiveis = ABAS_PERPETUO.filter((a) => a !== 'vsls' || !vslOculta)
  return (
    <div role="tablist" aria-label="Seções do perpétuo" style={barra}>
      {visiveis.map((a) => (
        <button
          key={a}
          type="button"
          role="tab"
          aria-selected={a === aba}
          onClick={() => onMudar(a)}
          style={estiloAba(a === aba)}
        >
          {ROTULO_ABA[a]}
        </button>
      ))}
      {vslOculta && (
        <button
          type="button"
          onClick={onMostrarVsl}
          style={botaoMostrar}
          title="Mostrar de novo a aba de VSLs"
        >
          + VSLs
        </button>
      )}
    </div>
  )
}

const barra: CSSProperties = {
  display: 'flex',
  alignItems: 'flex-end',
  gap: 4,
  borderBottom: '1px solid var(--border)',
  margin: '0.25rem 0 1.25rem',
}

function estiloAba(ativa: boolean): CSSProperties {
  return {
    background: 'transparent',
    border: 'none',
    borderBottom: `2px solid ${ativa ? '#7C6AF7' : 'transparent'}`,
    marginBottom: -1,
    padding: '10px 16px',
    fontSize: 13,
    fontWeight: 600,
    color: ativa ? 'var(--text-strong)' : 'var(--text-faint)',
    cursor: 'pointer',
  }
}

const botaoMostrar: CSSProperties = {
  marginLeft: 'auto',
  marginBottom: 6,
  background: 'transparent',
  border: '1px dashed var(--border-strong)',
  borderRadius: 99,
  padding: '4px 10px',
  fontSize: 11,
  fontWeight: 600,
  color: 'var(--text-faint)',
  cursor: 'pointer',
}
