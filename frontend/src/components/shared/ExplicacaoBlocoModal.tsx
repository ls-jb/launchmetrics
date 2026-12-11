import { Modal } from '@/components/shared/Modal'
import type { ExplicacaoBloco, LinhaConta } from '@/lib/explicacoesPerpetuo'

const tituloSecao = {
  margin: '0 0 8px',
  fontSize: 11,
  fontWeight: 700,
  color: 'var(--text-faint)',
  textTransform: 'uppercase' as const,
  letterSpacing: '0.08em',
}

/**
 * Pop-up do (?) de um bloco: o que é, a conta com os números do período
 * e o que vale saber. `explicacao` nulo = fechado.
 */
export function ExplicacaoBlocoModal({
  explicacao,
  onFechar,
}: {
  explicacao: ExplicacaoBloco | null
  onFechar: () => void
}) {
  return (
    <Modal
      aberto={explicacao !== null}
      titulo={explicacao?.titulo ?? ''}
      onFechar={onFechar}
      largura={560}
    >
      {explicacao && (
        <div style={{ display: 'grid', gap: 20 }}>
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: 'var(--text)' }}>
            {explicacao.oQueE}
          </p>
          <section>
            <p style={tituloSecao}>A conta neste período</p>
            <Conta linhas={explicacao.conta} />
          </section>
          <section>
            <p style={tituloSecao}>Vale saber</p>
            <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 8 }}>
              {explicacao.notas.map((nota) => (
                <li key={nota} style={{ fontSize: 13, lineHeight: 1.5, color: 'var(--text-muted)' }}>
                  {nota}
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </Modal>
  )
}

function Conta({ linhas }: { linhas: LinhaConta[] }) {
  return (
    <div
      style={{
        background: 'var(--surface-2)',
        border: '1px solid var(--border)',
        borderRadius: 8,
        padding: '4px 14px',
      }}
    >
      {linhas.map((linha) => (
        <LinhaDaConta key={linha.rotulo} linha={linha} />
      ))}
    </div>
  )
}

function LinhaDaConta({ linha }: { linha: LinhaConta }) {
  const total = linha.operador === '='
  return (
    <div
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'baseline',
        gap: 16,
        padding: '9px 0',
        borderTop: total ? '1px solid var(--border-strong)' : 'none',
        fontSize: 13,
        fontWeight: total ? 700 : 400,
        color: total ? 'var(--text)' : 'var(--text-muted)',
      }}
    >
      <span>
        <span style={{ display: 'inline-block', width: 18, color: 'var(--text-faint)' }}>
          {linha.operador}
        </span>
        {linha.rotulo}
      </span>
      <span style={{ whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums' }}>{linha.valor}</span>
    </div>
  )
}
