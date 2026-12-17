import { useEffect, useRef, useState } from 'react'

import { Modal } from '@/components/shared/Modal'
import { extrairErro } from '@/lib/erro'
import { formatBRL, formatNum } from '@/lib/tokens'
import type { OfertaVendida } from '@/types'

/**
 * Drill-down dos gráficos "Receita por dia": ao clicar num dia, mostra as
 * ofertas que venderam nele. Quem usa decide de onde vêm os dados
 * (`carregar`) — dashboard geral ou dashboard de vendas do lançamento.
 */
export function ModalVendasDoDia({
  dia,
  carregar,
  onFechar,
}: {
  /** Dia clicado (YYYY-MM-DD); null = modal fechado. */
  dia: string | null
  carregar: (dia: string) => Promise<OfertaVendida[]>
  onFechar: () => void
}) {
  const [ofertas, setOfertas] = useState<OfertaVendida[] | null>(null)
  const [erro, setErro] = useState('')
  // Ref: a tela recria `carregar` a cada render (ex.: auto-refresh) e isso
  // não pode disparar outra busca — só a troca de dia dispara.
  const carregarRef = useRef(carregar)
  carregarRef.current = carregar

  useEffect(() => {
    if (!dia) return
    let cancelado = false // clicou em outro dia antes da resposta chegar
    setOfertas(null)
    setErro('')
    carregarRef
      .current(dia)
      .then((r) => !cancelado && setOfertas(r))
      .catch((e) => {
        if (cancelado) return
        setErro(extrairErro(e))
        setOfertas([])
      })
    return () => {
      cancelado = true
    }
  }, [dia])

  return (
    <Modal
      aberto={dia !== null}
      titulo={dia ? `Vendas de ${formatarDia(dia)}` : ''}
      onFechar={onFechar}
      largura={640}
    >
      <ConteudoVendasDoDia ofertas={ofertas} erro={erro} />
    </Modal>
  )
}

function formatarDia(dia: string): string {
  return dia.slice(8, 10) + '/' + dia.slice(5, 7) + '/' + dia.slice(0, 4)
}

function ConteudoVendasDoDia({ ofertas, erro }: { ofertas: OfertaVendida[] | null; erro: string }) {
  if (erro) return <p style={{ ...textoModal, color: 'var(--text-error)' }}>{erro}</p>
  if (ofertas === null) return <p style={textoModal}>Carregando…</p>
  if (ofertas.length === 0) return <p style={textoModal}>Sem vendas nesse dia.</p>

  const totalQtd = ofertas.reduce((a, o) => a + o.quantidade, 0)
  const totalReceita = ofertas.reduce((a, o) => a + Number(o.receita), 0)
  return (
    <div>
      <p style={{ margin: '0 0 12px', fontSize: 12, color: 'var(--text-faint)' }}>
        Total: <b style={{ color: 'var(--text)' }}>{formatNum(totalQtd)}</b>{' '}
        {totalQtd === 1 ? 'venda' : 'vendas'} ·{' '}
        <b style={{ color: 'var(--text)' }}>{formatBRL(totalReceita)}</b>
      </p>
      <div style={{ display: 'grid', gap: 8, maxHeight: 480, overflowY: 'auto' }}>
        {ofertas.map((o, i) => (
          <LinhaOfertaDoDia key={`${o.produto}-${o.oferta_codigo ?? ''}-${o.oferta_nome ?? i}`} oferta={o} />
        ))}
      </div>
    </div>
  )
}

function LinhaOfertaDoDia({ oferta: o }: { oferta: OfertaVendida }) {
  const nomeOferta =
    o.oferta_nome || (o.oferta_codigo ? '(oferta sem nome)' : 'Venda sem código de oferta')
  return (
    <div style={linhaDia}>
      <span style={{ width: 3, alignSelf: 'stretch', background: '#7C6AF7', borderRadius: 2 }} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <p style={{ ...textoCortado, fontSize: 13, fontWeight: 500, color: 'var(--text)' }} title={o.produto}>
          {o.produto}
        </p>
        <p style={{ ...textoCortado, margin: '2px 0 0', fontSize: 11, color: 'var(--text-faint)' }} title={nomeOferta}>
          {nomeOferta}
          {o.oferta_codigo && ` · cód ${o.oferta_codigo}`}
        </p>
      </div>
      <span style={{ fontSize: 12, color: 'var(--text-faint)', whiteSpace: 'nowrap', width: 80, textAlign: 'right' }}>
        {formatNum(o.quantidade)} {o.quantidade === 1 ? 'venda' : 'vendas'}
      </span>
      <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--text)', whiteSpace: 'nowrap', width: 100, textAlign: 'right' }}>
        {formatBRL(Number(o.receita))}
      </span>
    </div>
  )
}

const textoModal: React.CSSProperties = { margin: 0, fontSize: 13, color: 'var(--text-faint)' }

const textoCortado: React.CSSProperties = {
  margin: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
}

const linhaDia: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 12,
  padding: '10px 12px',
  background: 'var(--surface-2)',
  border: '1px solid var(--border)',
  borderRadius: 8,
  minWidth: 0,
}
