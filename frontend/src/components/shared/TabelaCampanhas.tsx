import { Fragment, type CSSProperties, type ReactNode } from 'react'

import { chaveDoCaminho, type FilhosCampanha } from '@/hooks/useCampanhas'
import { formatBRL, formatBRLPreciso, formatNum, formatTaxa } from '@/lib/tokens'
import type {
  FiltroStatusCampanha,
  LinhaCampanha,
  LinhaForaCampanha,
  PainelCampanhas,
  StatusCampanha,
} from '@/types'

import {
  LARGURA_MINIMA_CAMPANHAS,
  RECUO_NIVEL,
  celulaNumeroCampanha,
  corDaLinha,
  linhaCampanha,
  pontoStatus,
} from './campanhasEstilos'
import { botaoSecundarioVsl, rotuloGrupo } from './vslEstilos'

export type ColunaCampanha =
  | 'nome'
  | 'gasto'
  | 'cpc'
  | 'ctr'
  | 'connect_rate'
  | 'custo_por_checkout'
  | 'vendas'
  | 'cpa'
  | 'faturamento'
  | 'roas'
  | 'compras_meta'

export interface OrdemCampanhas {
  coluna: ColunaCampanha
  desc: boolean
}

/** Chave da linha "Conjunto/Anúncio não identificado" (definida no backend). */
const CHAVE_NAO_IDENTIFICADO = 'nao-identificado'
const TRACO = '—'
const FRACO = 'var(--text-faint)'
const MESMA_CONTA = 'Mesma conta dos blocos do topo.'
const EM_ITALICO = 'Em itálico: número do Meta, quando o nosso rastreamento não achou venda da linha.'

/** Como a linha de total e o aviso de lista vazia chamam cada filtro. */
const TEXTO_FILTRO: Record<FiltroStatusCampanha, { total: string; vazio: string }> = {
  todas: {
    total: 'Total do período',
    vazio: 'Nenhuma campanha com gasto ou venda no período.',
  },
  ativas: {
    total: 'Total das ativas',
    vazio: 'Nenhuma campanha ativa no Meta teve gasto no período.',
  },
  desativadas: {
    total: 'Total das desativadas',
    vazio: 'Nenhuma campanha desativada no Meta teve gasto no período.',
  },
}

const duasCasas = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})
const brl = (v: number | null) => (v === null ? TRACO : formatBRLPreciso(v))
/** Taxa 0–1 do backend → "2,35%". */
const pct = (v: number | null, casas: number) => formatTaxa(v === null ? null : v * 100, casas)

interface Coluna {
  id: Exclude<ColunaCampanha, 'nome'>
  titulo: string
  dica: string
  /** Valor usado pra ordenar. */
  valor: (l: LinhaCampanha) => number | null
  celula: (l: LinhaCampanha) => ReactNode
}

// Linha que o Meta não devolveu não tem métrica do Meta: mostra traço em
// vez de zero, pra não parecer "gastou R$ 0 e teve CPA de R$ 0".
const COLUNAS: Coluna[] = [
  {
    id: 'gasto',
    titulo: 'Gasto',
    dica: 'Valor gasto no Meta no período, igual ao gerenciador (sem os 12,5% de imposto).',
    valor: (l) => l.gasto,
    celula: (l) => (l.no_meta ? brl(l.gasto) : TRACO),
  },
  {
    id: 'cpc',
    titulo: 'CPC',
    dica: 'Gasto ÷ cliques no link.',
    valor: (l) => l.cpc,
    celula: (l) => <span title={`${formatNum(l.cliques)} cliques no link`}>{brl(l.cpc)}</span>,
  },
  {
    id: 'ctr',
    titulo: 'CTR',
    dica: 'Cliques no link ÷ impressões.',
    valor: (l) => l.ctr,
    celula: (l) => <span title={`${formatNum(l.impressoes)} impressões`}>{pct(l.ctr, 2)}</span>,
  },
  {
    id: 'connect_rate',
    titulo: 'Connect',
    dica: 'Connect rate: visualizações da página ÷ cliques no link. Baixo = página lenta ou clique sem querer.',
    valor: (l) => l.connect_rate,
    celula: (l) => (
      <span title={`${formatNum(l.visualizacoes_pagina)} visualizações da página`}>
        {pct(l.connect_rate, 0)}
      </span>
    ),
  },
  {
    id: 'custo_por_checkout',
    titulo: 'Custo/IC',
    dica: 'Gasto ÷ checkouts iniciados (evento do pixel do Meta).',
    valor: (l) => l.custo_por_checkout,
    celula: (l) => (
      <span title={`${formatNum(l.checkouts)} checkouts iniciados`}>{brl(l.custo_por_checkout)}</span>
    ),
  },
  {
    id: 'vendas',
    titulo: 'Vendas',
    dica: `Vendas do produto principal que o NOSSO rastreamento ligou a esta linha. O "+N" são order bumps, upsells e downsells. ${EM_ITALICO}`,
    valor: (l) => (l.atribuicao_meta ? l.atribuicao_meta.compras : l.vendas_front),
    celula: (l) =>
      l.atribuicao_meta ? (
        <DoMeta detalhe="Compras que o Meta atribuiu a esta linha.">
          {formatNum(l.atribuicao_meta.compras)}
        </DoMeta>
      ) : (
        <Vendas front={l.vendas_front} total={l.vendas_total} />
      ),
  },
  {
    id: 'cpa',
    titulo: 'CPA',
    dica: `(Gasto + 12,5% de imposto) ÷ vendas do produto principal. ${MESMA_CONTA} ${EM_ITALICO}`,
    valor: (l) => (l.atribuicao_meta ? l.atribuicao_meta.cpa : l.cpa),
    celula: (l) => {
      if (l.atribuicao_meta) {
        return (
          <DoMeta detalhe="(Gasto + 12,5% de imposto) ÷ compras que o Meta atribuiu.">
            {brl(l.atribuicao_meta.cpa)}
          </DoMeta>
        )
      }
      return l.no_meta ? brl(l.cpa) : TRACO
    },
  },
  {
    id: 'faturamento',
    titulo: 'Fat. líq.',
    dica: `Valor das vendas − taxa da Hotmart (4% + R$ 1 por venda). ${MESMA_CONTA} ${EM_ITALICO}`,
    valor: (l) => (l.atribuicao_meta ? l.atribuicao_meta.faturamento_liquido : l.faturamento_liquido),
    celula: (l) => {
      const meta = l.atribuicao_meta
      if (meta) {
        return (
          <DoMeta detalhe={`Valor das compras segundo o Meta (${brl(meta.valor)}) − taxa da Hotmart.`}>
            {meta.faturamento_liquido === null ? TRACO : formatBRL(meta.faturamento_liquido)}
          </DoMeta>
        )
      }
      return (
        <span title={`Bruto: ${formatBRLPreciso(l.faturamento_bruto)}`}>
          {formatBRL(l.faturamento_liquido)}
        </span>
      )
    },
  },
  {
    id: 'roas',
    titulo: 'ROAS',
    dica: `Faturamento líquido ÷ (gasto + 12,5% de imposto). ${MESMA_CONTA} ${EM_ITALICO}`,
    valor: (l) => (l.atribuicao_meta ? l.atribuicao_meta.roas : l.roas),
    celula: (l) => {
      const meta = l.atribuicao_meta
      if (meta) {
        return (
          <DoMeta detalhe="Faturamento líquido pelo Meta ÷ (gasto + 12,5% de imposto).">
            {meta.roas === null ? TRACO : duasCasas.format(meta.roas)}
          </DoMeta>
        )
      }
      return <strong>{l.roas === null ? TRACO : duasCasas.format(l.roas)}</strong>
    },
  },
  {
    id: 'compras_meta',
    titulo: 'Compras Meta',
    dica: 'Compras que o próprio Meta atribuiu a esta linha. Só pra comparar: a coluna Vendas é a que vale.',
    valor: (l) => l.compras_meta,
    celula: (l) => (
      <span style={{ color: FRACO }}>{l.no_meta ? formatNum(l.compras_meta) : TRACO}</span>
    ),
  },
]

/** O que as linhas precisam saber, em qualquer nível. */
interface Contexto {
  filhos: Record<string, FilhosCampanha>
  ordem: OrdemCampanhas
  metaOk: boolean
  onAlternar: (caminho: string[]) => void
  onTentarDeNovo: (caminho: string[]) => void
}

/** Tabela estilo gerenciador de anúncios: total em cima, uma linha por
 * campanha (que abre em conjuntos e anúncios) e, no fim, as vendas que não
 * pertencem a nenhuma campanha. Todos os números vêm prontos do backend. */
export function TabelaCampanhas({
  painel,
  filhos,
  ordem,
  onOrdenar,
  onAlternar,
  onTentarDeNovo,
}: {
  painel: PainelCampanhas
  filhos: Record<string, FilhosCampanha>
  ordem: OrdemCampanhas
  onOrdenar: (coluna: ColunaCampanha) => void
  onAlternar: (caminho: string[]) => void
  onTentarDeNovo: (caminho: string[]) => void
}) {
  const ctx: Contexto = { filhos, ordem, metaOk: painel.meta_ok, onAlternar, onTentarDeNovo }
  return (
    <div style={{ overflowX: 'auto' }}>
      <div style={{ minWidth: LARGURA_MINIMA_CAMPANHAS, display: 'grid', gap: 4 }}>
        <Cabecalho ordem={ordem} onOrdenar={onOrdenar} />
        <LinhaTotal linha={painel.total} rotulo={TEXTO_FILTRO[painel.filtro_status].total} />
        <Linhas linhas={painel.linhas} caminho={[]} ctx={ctx} />
        {painel.linhas.length === 0 && (
          <p style={mensagem}>{TEXTO_FILTRO[painel.filtro_status].vazio}</p>
        )}
        <ForaDasCampanhas fora={painel.fora} />
      </div>
    </div>
  )
}

// ============================================================
// Cabeçalho e ordenação
// ============================================================
function Cabecalho({
  ordem,
  onOrdenar,
}: {
  ordem: OrdemCampanhas
  onOrdenar: (coluna: ColunaCampanha) => void
}) {
  const titulos: { id: ColunaCampanha; titulo: string; dica: string }[] = [
    { id: 'nome', titulo: 'Campanha', dica: 'Clique na seta de uma linha pra abrir os conjuntos e os anúncios.' },
    ...COLUNAS,
  ]
  return (
    <div style={{ ...linhaCampanha, background: 'transparent', border: 'none' }}>
      {titulos.map((t) => {
        const ativa = ordem.coluna === t.id
        return (
          <button
            key={t.id}
            type="button"
            onClick={() => onOrdenar(t.id)}
            title={`${t.dica} Clique pra ordenar.`}
            aria-sort={ativa ? (ordem.desc ? 'descending' : 'ascending') : undefined}
            style={{
              ...botaoTitulo,
              textAlign: t.id === 'nome' ? 'left' : 'right',
              color: ativa ? 'var(--text-strong)' : FRACO,
            }}
          >
            {t.titulo}
            {ativa && <span aria-hidden> {ordem.desc ? '▼' : '▲'}</span>}
          </button>
        )
      })}
    </div>
  )
}

/** Ordena pela coluna escolhida. Sem valor vai pro fim; a linha "não
 * identificado" fica sempre por último. */
function ordenar(linhas: LinhaCampanha[], ordem: OrdemCampanhas): LinhaCampanha[] {
  const coluna = COLUNAS.find((c) => c.id === ordem.coluna)
  const sentido = ordem.desc ? -1 : 1
  const resto = (l: LinhaCampanha) => (l.chave === CHAVE_NAO_IDENTIFICADO ? 1 : 0)
  return [...linhas].sort((a, b) => {
    if (resto(a) !== resto(b)) return resto(a) - resto(b)
    if (!coluna) return sentido * a.nome.localeCompare(b.nome, 'pt-BR')
    const va = coluna.valor(a)
    const vb = coluna.valor(b)
    if (va === null || vb === null) return va === vb ? 0 : va === null ? 1 : -1
    return sentido * (va - vb)
  })
}

// ============================================================
// Linhas
// ============================================================
function Linhas({
  linhas,
  caminho,
  ctx,
}: {
  linhas: LinhaCampanha[]
  /** Chaves dos pais abertos acima destas linhas. */
  caminho: string[]
  ctx: Contexto
}) {
  return (
    <>
      {ordenar(linhas, ctx.ordem).map((linha) => {
        const proprio = [...caminho, linha.chave]
        const aberto = ctx.filhos[chaveDoCaminho(proprio)]
        return (
          <Fragment key={linha.chave}>
            <ItemLinha
              linha={linha}
              profundidade={caminho.length}
              aberta={aberto !== undefined}
              metaOk={ctx.metaOk}
              onAlternar={() => ctx.onAlternar(proprio)}
            />
            {aberto && <Filhos estado={aberto} caminho={proprio} ctx={ctx} />}
          </Fragment>
        )
      })}
    </>
  )
}

function Filhos({
  estado,
  caminho,
  ctx,
}: {
  estado: FilhosCampanha
  caminho: string[]
  ctx: Contexto
}) {
  const recuo: CSSProperties = { ...mensagem, paddingLeft: 12 + caminho.length * RECUO_NIVEL + 24 }
  const oQue = caminho.length === 1 ? 'conjuntos' : 'anúncios'
  if (estado.carregando) return <p style={recuo}>Carregando {oQue}…</p>
  if (estado.erro || !estado.painel) {
    return (
      <p style={{ ...recuo, display: 'flex', alignItems: 'center', gap: 10 }}>
        <span style={{ color: 'var(--text-error)' }}>{estado.erro || `Não deu pra carregar os ${oQue}.`}</span>
        <button type="button" onClick={() => ctx.onTentarDeNovo(caminho)} style={botaoSecundarioVsl}>
          Tentar de novo
        </button>
      </p>
    )
  }
  if (estado.painel.linhas.length === 0) return <p style={recuo}>Nenhum dos {oQue} teve gasto ou venda no período.</p>
  return <Linhas linhas={estado.painel.linhas} caminho={caminho} ctx={ctx} />
}

function ItemLinha({
  linha,
  profundidade,
  aberta,
  metaOk,
  onAlternar,
}: {
  linha: LinhaCampanha
  profundidade: number
  aberta: boolean
  metaOk: boolean
  onAlternar: () => void
}) {
  const detalhe = detalheSemMeta(linha, metaOk)
  const desligada = linha.status === 'desativada'
  const nome = (
    <span style={{ minWidth: 0, display: 'grid' }}>
      <span
        style={{ ...nomeDaLinha, color: desligada ? 'var(--text-muted)' : undefined }}
        title={linha.nome}
      >
        {linha.nome}
      </span>
      {detalhe && <span style={{ fontSize: 11, color: FRACO }}>{detalhe}</span>}
    </span>
  )
  return (
    <div style={{ ...linhaCampanha, ...corDaLinha(linha.situacao) }}>
      <span style={{ minWidth: 0, paddingLeft: profundidade * RECUO_NIVEL }}>
        {linha.expansivel ? (
          <button type="button" onClick={onAlternar} aria-expanded={aberta} style={botaoAbrir}>
            <Seta aberta={aberta} />
            <PontoStatus status={linha.status} />
            {nome}
          </button>
        ) : (
          <span style={{ ...botaoAbrir, cursor: 'default' }}>
            <span style={{ flex: `0 0 ${TAMANHO_SETA}px` }} />
            <PontoStatus status={linha.status} />
            {nome}
          </span>
        )}
      </span>
      {COLUNAS.map((c) => (
        <span key={c.id} style={celulaNumeroCampanha}>
          {c.celula(linha)}
        </span>
      ))}
    </div>
  )
}

/** Seta de abrir a linha: aponta pra direita fechada e pra baixo aberta. */
function Seta({ aberta }: { aberta: boolean }) {
  return (
    <svg
      aria-hidden
      width={TAMANHO_SETA}
      height={TAMANHO_SETA}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={2.2}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ ...seta, transform: aberta ? 'rotate(90deg)' : 'none' }}
    >
      <path d="M6 3.5 10.5 8 6 12.5" />
    </svg>
  )
}

/** Ativa ou não no Meta agora. Sem status (linha sem gasto no período, ou
 * o Meta não informou) não desenha nada. */
function PontoStatus({ status }: { status: StatusCampanha | null }) {
  if (!status) return null
  const ligada = status === 'ativa'
  return (
    <span
      role="img"
      aria-label={ligada ? 'Ativa' : 'Desativada'}
      title={
        ligada
          ? 'Ativa no Meta agora.'
          : 'Não está ativa no Meta agora: pausada (ou com a campanha/conjunto de cima pausado), arquivada ou sem veicular.'
      }
      style={pontoStatus(ligada)}
    />
  )
}

/** Linha que só existe nas vendas: explica por que não tem número do Meta. */
function detalheSemMeta(linha: LinhaCampanha, metaOk: boolean): string {
  if (linha.no_meta || linha.chave === CHAVE_NAO_IDENTIFICADO) return ''
  const canal = linha.canal ? `canal: ${linha.canal}` : ''
  if (!metaOk) return canal
  return ['sem gasto no Meta no período', canal].filter(Boolean).join(' · ')
}

function LinhaTotal({ linha, rotulo }: { linha: LinhaCampanha; rotulo: string }) {
  return (
    <div style={{ ...linhaCampanha, background: 'var(--surface-2)', fontWeight: 700 }}>
      <span style={{ paddingLeft: 24 }}>{rotulo}</span>
      {COLUNAS.map((c) => (
        <span key={c.id} style={celulaNumeroCampanha}>
          {c.celula(linha)}
        </span>
      ))}
    </div>
  )
}

/** Número que veio do Meta e não do nosso rastreamento: itálico e mais
 * apagado, pra ninguém confundir com venda confirmada. */
function DoMeta({ detalhe, children }: { detalhe: string; children: ReactNode }) {
  return (
    <em
      title={`Número do Meta, não do nosso rastreamento (que não achou venda desta linha no período). ${detalhe}`}
      style={numeroDoMeta}
    >
      {children}
    </em>
  )
}

function Vendas({ front, total }: { front: number; total: number }) {
  const extras = total - front
  return (
    <span title={`${formatNum(front)} do produto principal + ${formatNum(extras)} de order bump, upsell e downsell`}>
      {formatNum(front)}
      {extras > 0 && <small style={{ color: FRACO }}> +{formatNum(extras)}</small>}
    </span>
  )
}

// ============================================================
// Vendas sem campanha
// ============================================================
function ForaDasCampanhas({ fora }: { fora: LinhaForaCampanha[] }) {
  if (fora.length === 0) return null
  const celula = (f: LinhaForaCampanha, id: Coluna['id']): ReactNode => {
    if (id === 'vendas') return <Vendas front={f.vendas_front} total={f.vendas_total} />
    if (id === 'faturamento') return formatBRL(f.faturamento_liquido)
    return ''
  }
  return (
    <>
      <p
        style={{ ...rotuloGrupo, margin: '14px 0 2px' }}
        title="Vendas do período que não dá pra ligar a nenhuma campanha. Entram no total, pra soma bater com os blocos do topo."
      >
        Fora das campanhas
      </p>
      {fora.map((f) => (
        <div key={f.motivo} style={{ ...linhaCampanha, color: 'var(--text-muted)' }}>
          <span style={{ paddingLeft: 24 }}>{f.rotulo}</span>
          {COLUNAS.map((c) => (
            <span key={c.id} style={celulaNumeroCampanha}>
              {celula(f, c.id)}
            </span>
          ))}
        </div>
      ))}
    </>
  )
}

// ============================================================
// Estilos
// ============================================================
const botaoTitulo: CSSProperties = {
  background: 'transparent',
  border: 'none',
  padding: 0,
  font: 'inherit',
  fontWeight: 600,
  cursor: 'pointer',
  whiteSpace: 'nowrap',
}

const botaoAbrir: CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 8,
  width: '100%',
  minWidth: 0,
  background: 'transparent',
  border: 'none',
  padding: 0,
  font: 'inherit',
  color: 'inherit',
  textAlign: 'left',
  cursor: 'pointer',
}

/** Até 2 linhas: os nomes das campanhas costumam mudar só no final. */
const nomeDaLinha: CSSProperties = {
  display: '-webkit-box',
  WebkitLineClamp: 2,
  WebkitBoxOrient: 'vertical',
  overflow: 'hidden',
  overflowWrap: 'anywhere',
  lineHeight: 1.35,
  fontWeight: 600,
}

export const numeroDoMeta: CSSProperties = {
  fontStyle: 'italic',
  color: 'var(--text-muted)',
}

const TAMANHO_SETA = 16

const seta: CSSProperties = {
  flex: `0 0 ${TAMANHO_SETA}px`,
  color: 'var(--text)',
  transition: 'transform 120ms ease',
}

const mensagem: CSSProperties = {
  margin: 0,
  padding: '8px 12px',
  fontSize: 12,
  color: FRACO,
}
