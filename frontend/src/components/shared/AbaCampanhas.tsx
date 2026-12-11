import { useState } from 'react'

import { useCampanhas } from '@/hooks/useCampanhas'
import { formatBRLPreciso, formatNum, formatTaxa } from '@/lib/tokens'
import type { PainelCampanhas, SituacaoCampanha } from '@/types'

import { BotaoAtualizar } from './BotaoAtualizar'
import { COR_SITUACAO, avisoAtencao } from './campanhasEstilos'
import { TabelaCampanhas, type ColunaCampanha, type OrdemCampanhas } from './TabelaCampanhas'
import { avisoErro, botaoSecundarioVsl, textoMudoVsl, tituloSecaoVsl } from './vslEstilos'

/** Aba "Campanhas" do perpétuo: um segundo gerenciador de anúncios, com o
 * gasto do Meta e as vendas que o NOSSO rastreamento ligou a cada campanha.
 * Não entra no refresh automático da página: recarrega ao trocar o período
 * ou no botão Atualizar (o backend guarda a resposta do Meta por 10 min). */
export function AbaCampanhas({
  perpetuoId,
  inicio,
  fim,
}: {
  perpetuoId: string
  inicio?: string
  fim?: string
}) {
  const { painel, carregando, erro, filhos, carregar, alternar, tentarDeNovo } = useCampanhas(
    perpetuoId,
    inicio,
    fim,
  )
  const [ordem, setOrdem] = useState<OrdemCampanhas>({ coluna: 'gasto', desc: true })

  // 1º clique numa coluna de número = maior primeiro; no nome = A→Z
  const ordenarPor = (coluna: ColunaCampanha) =>
    setOrdem((atual) =>
      atual.coluna === coluna ? { coluna, desc: !atual.desc } : { coluna, desc: coluna !== 'nome' },
    )

  return (
    <section style={{ marginBottom: '1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginBottom: 12 }}>
        <h3 style={tituloSecaoVsl}>Campanhas</h3>
        <span style={textoMudoVsl}>Gasto do Meta × vendas do nosso rastreamento</span>
        <span style={{ marginLeft: 'auto' }}>
          <BotaoAtualizar onClick={carregar} atualizando={carregando} />
        </span>
      </div>

      {erro && (
        <div style={{ ...avisoErro, marginBottom: 12, display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{ flex: 1 }}>{erro}</span>
          <button type="button" onClick={carregar} style={botaoSecundarioVsl}>
            Tentar de novo
          </button>
        </div>
      )}

      {painel && <Avisos painel={painel} />}
      {painel?.meta_ok && <Legenda painel={painel} />}

      {painel ? (
        <TabelaCampanhas
          painel={painel}
          filhos={filhos}
          ordem={ordem}
          onOrdenar={ordenarPor}
          onAlternar={alternar}
          onTentarDeNovo={tentarDeNovo}
        />
      ) : (
        carregando && <p style={textoMudoVsl}>Carregando campanhas…</p>
      )}
    </section>
  )
}

/** Avisos que mudam a leitura da tabela: Meta fora do ar e rastreamento
 * incompleto (quando só o verde é pintado). */
function Avisos({ painel }: { painel: PainelCampanhas }) {
  const c = painel.cobertura
  const soRatoeira = painel.fora.find((f) => f.motivo === 'codigo_externo')?.vendas_total ?? 0
  return (
    <>
      {painel.aviso && <div style={{ ...avisoAtencao, marginBottom: 12 }}>{painel.aviso}</div>}
      {!c.confiavel && (
        <div style={{ ...avisoAtencao, marginBottom: 12 }}>
          <strong>Rastreamento incompleto neste período.</strong> Só {formatTaxa(c.pct * 100, 0)} das
          vendas têm a origem identificada ({formatNum(c.vendas_identificadas)} de{' '}
          {formatNum(c.vendas_total)}).{' '}
          {painel.meta_ok
            ? 'Com venda faltando, o ROAS de cada campanha aparece menor do que é, então só o verde está sendo pintado.'
            : 'Com venda faltando, as vendas de cada campanha aparecem menores do que são.'}
          {soRatoeira > 0 &&
            ` ${formatNum(soRatoeira)} ${soRatoeira === 1 ? 'venda chegou' : 'vendas chegaram'} só com o código da Ratoeira; isso se resolve quando o script lm-tag.js estiver na página de vendas.`}
        </div>
      )}
    </>
  )
}

function Legenda({ painel }: { painel: PainelCampanhas }) {
  const cpa = painel.cpa_medio === null ? '' : ` (${formatBRLPreciso(painel.cpa_medio)})`
  const itens: { situacao: SituacaoCampanha; texto: string }[] = [
    { situacao: 'lucrativa', texto: 'ROAS ≥ 1: pagou o custo de mídia' },
  ]
  if (painel.cobertura.confiavel) {
    itens.push(
      { situacao: 'abaixo', texto: 'Vendeu, mas ROAS < 1' },
      { situacao: 'sem_venda', texto: `Gastou um CPA médio${cpa} e não vendeu` },
    )
  }
  return (
    <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', marginBottom: 10, fontSize: 12, color: 'var(--text-faint)' }}>
      {itens.map((i) => (
        <span key={i.situacao} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span
            aria-hidden
            style={{ width: 10, height: 10, borderRadius: 3, background: COR_SITUACAO[i.situacao] ?? 'transparent' }}
          />
          {i.texto}
        </span>
      ))}
    </div>
  )
}
