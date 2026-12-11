import { useState, type CSSProperties } from 'react'

import { FILTROS_STATUS_CAMPANHA, useCampanhas } from '@/hooks/useCampanhas'
import { formatBRLPreciso, formatNum, formatTaxa } from '@/lib/tokens'
import type { FiltroStatusCampanha, PainelCampanhas, SituacaoCampanha } from '@/types'

import { BotaoAtualizar } from './BotaoAtualizar'
import { COR_SITUACAO, avisoAtencao, pontoStatus } from './campanhasEstilos'
import { FiltroData, estiloAtalhoFiltro } from './FiltroData'
import {
  TabelaCampanhas,
  numeroDoMeta,
  type ColunaCampanha,
  type OrdemCampanhas,
} from './TabelaCampanhas'
import { avisoErro, botaoSecundarioVsl, textoMudoVsl, tituloSecaoVsl } from './vslEstilos'

const ROTULO_FILTRO_STATUS: Record<FiltroStatusCampanha, string> = {
  todas: 'Todas',
  ativas: 'Ativas',
  desativadas: 'Desativadas',
}

/** Aba "Campanhas" do perpétuo: um segundo gerenciador de anúncios, com o
 * gasto do Meta e as vendas que o NOSSO rastreamento ligou a cada campanha.
 * Não entra no refresh automático da página: recarrega ao trocar o período,
 * o filtro de status ou no botão Atualizar (o backend guarda a resposta do
 * Meta por 10 min).
 *
 * O período é o MESMO da página (blocos do topo): o filtro daqui e o de
 * cima mexem no mesmo período, pra soma da tabela bater com os blocos.
 * Quem guarda o período e o filtro de status é a página, que também define
 * o padrão de entrada (7 dias, só as ativas). */
export function AbaCampanhas({
  perpetuoId,
  inicio,
  fim,
  inicioMaximo,
  onMudarPeriodo,
  status,
  onMudarStatus,
}: {
  perpetuoId: string
  inicio?: string
  fim?: string
  /** Primeiro dia do perpétuo: o atalho "Máximo" vai dele até hoje. */
  inicioMaximo?: string
  onMudarPeriodo: (inicio: string, fim: string) => void
  status: FiltroStatusCampanha
  onMudarStatus: (novo: FiltroStatusCampanha) => void
}) {
  const { painel, carregando, erro, filhos, carregar, alternar, tentarDeNovo } = useCampanhas(
    perpetuoId,
    inicio,
    fim,
    status,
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

      <div style={barraFiltros}>
        <FiltroData
          inicioInicial={inicio}
          fimInicial={fim}
          inicioMaximo={inicioMaximo}
          onChange={onMudarPeriodo}
        />
        <FiltroStatus
          valor={status}
          onMudar={onMudarStatus}
          disponivel={!painel || painel.status_ok}
        />
      </div>
      <p style={{ ...textoMudoVsl, margin: '0 0 12px' }}>
        O período é o mesmo dos blocos do topo.
        {painel && painel.filtro_status !== 'todas' &&
          ` Mostrando só as campanhas ${painel.filtro_status} no Meta agora, entre as que gastaram no período: o total da tabela soma só elas, os blocos do topo continuam com tudo.`}
      </p>

      {erro && (
        <div style={{ ...avisoErro, marginBottom: 12, display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{ flex: 1 }}>{erro}</span>
          <button type="button" onClick={carregar} style={botaoSecundarioVsl}>
            Tentar de novo
          </button>
        </div>
      )}

      {painel && <Avisos painel={painel} filtroPedido={status} />}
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

/** Todas / Ativas / Desativadas: quem está ativo no Meta AGORA. Sem essa
 * informação do Meta (`disponivel` false) só "Todas" funciona. */
function FiltroStatus({
  valor,
  onMudar,
  disponivel,
}: {
  valor: FiltroStatusCampanha
  onMudar: (novo: FiltroStatusCampanha) => void
  disponivel: boolean
}) {
  return (
    <div>
      <span style={rotuloFiltro}>Campanhas</span>
      <div role="group" aria-label="Filtrar campanhas pelo status no Meta" style={{ display: 'flex', gap: 6 }}>
        {FILTROS_STATUS_CAMPANHA.map((f) => {
          const travado = f !== 'todas' && !disponivel
          return (
            <button
              key={f}
              type="button"
              aria-pressed={f === valor}
              disabled={travado}
              onClick={() => onMudar(f)}
              title={
                travado
                  ? 'O Meta não informou quais campanhas estão ativas.'
                  : 'Ativas ou não no Meta agora (não no período). Vale pra quem teve gasto no período.'
              }
              style={estiloAtalhoFiltro(f === valor, travado)}
            >
              {ROTULO_FILTRO_STATUS[f]}
            </button>
          )
        })}
      </div>
    </div>
  )
}

/** Alguma linha (ou o total) está mostrando o que o Meta marcou no lugar
 * das vendas que o nosso rastreamento não achou. */
function temNumeroDoMeta(painel: PainelCampanhas): boolean {
  return Boolean(painel.total.atribuicao_meta) || painel.linhas.some((l) => l.atribuicao_meta)
}

/** Avisos que mudam a leitura da tabela: Meta fora do ar, filtro de status
 * que não pôde ser aplicado e rastreamento incompleto (quando só o verde é
 * pintado). */
function Avisos({
  painel,
  filtroPedido,
}: {
  painel: PainelCampanhas
  filtroPedido: FiltroStatusCampanha
}) {
  const c = painel.cobertura
  const soRatoeira = painel.fora.find((f) => f.motivo === 'codigo_externo')?.vendas_total ?? 0
  const filtroIgnorado = painel.meta_ok && filtroPedido !== 'todas' && !painel.status_ok
  return (
    <>
      {painel.aviso && <div style={{ ...avisoAtencao, marginBottom: 12 }}>{painel.aviso}</div>}
      {filtroIgnorado && (
        <div style={{ ...avisoAtencao, marginBottom: 12 }}>
          O Meta não informou quais campanhas estão ativas agora. Mostrando todas.
        </div>
      )}
      {!c.confiavel && (
        <div style={{ ...avisoAtencao, marginBottom: 12 }}>
          <strong>Rastreamento incompleto neste período.</strong> Só {formatTaxa(c.pct * 100, 0)} das
          vendas têm a origem identificada ({formatNum(c.vendas_identificadas)} de{' '}
          {formatNum(c.vendas_total)}).{' '}
          {painel.meta_ok
            ? 'Com venda faltando, o ROAS de cada campanha aparece menor do que é, então só o verde está sendo pintado.'
            : 'Com venda faltando, as vendas de cada campanha aparecem menores do que são.'}
          {temNumeroDoMeta(painel) &&
            ' Onde o nosso rastreamento não achou nenhuma venda, a tabela mostra em itálico o que o Meta marcou: serve de referência, não é venda confirmada.'}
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
      {painel.status_ok && (
        <>
          <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span aria-hidden style={pontoStatus(true)} />
            Ativa no Meta agora
          </span>
          <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span aria-hidden style={pontoStatus(false)} />
            Desativada
          </span>
        </>
      )}
      {temNumeroDoMeta(painel) && (
        <span>
          <em style={numeroDoMeta}>12</em> em itálico: número do Meta, sem venda nossa na linha
        </span>
      )}
    </div>
  )
}

const barraFiltros: CSSProperties = {
  display: 'flex',
  flexWrap: 'wrap',
  alignItems: 'flex-end',
  gap: '12px 28px',
  background: 'var(--surface)',
  border: '1px solid var(--border)',
  borderRadius: 12,
  padding: '0.75rem 1rem',
  marginBottom: 8,
}

/** Mesmo rótulo dos campos "Início" e "Fim" do filtro de data. */
const rotuloFiltro: CSSProperties = {
  display: 'block',
  fontSize: 11,
  color: 'var(--text-faint)',
  marginBottom: 6,
}
