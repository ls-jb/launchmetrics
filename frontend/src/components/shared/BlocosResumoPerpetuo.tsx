import { useState } from 'react'

import { ExplicacaoBlocoModal } from '@/components/shared/ExplicacaoBlocoModal'
import { KPICard } from '@/components/shared/KPICard'
import { Modal } from '@/components/shared/Modal'
import {
  COR_CATEGORIA_PERPETUO,
  ROTULO_CATEGORIA_PERPETUO,
} from '@/lib/categoriasPerpetuo'
import {
  explicarBloco,
  explicarValorEtapa,
  formatRoas,
  rotuloTaxaHotmart,
} from '@/lib/explicacoesPerpetuo'
import type { ChaveBloco, ExplicacaoBloco } from '@/lib/explicacoesPerpetuo'
import { formatBRLPreciso, formatNum } from '@/lib/tokens'
import type {
  CategoriaPerpetuo,
  PerpetuoOfertaDetalhe,
  ResumoPerpetuo,
} from '@/types'

const VERDE = '#3ECFB2'
const VERMELHO = '#EF4444'

/** Grid estilo Ratoeira: 2 colunas no celular, 5 no desktop. */
const GRID = 'grid grid-cols-2 lg:grid-cols-5 gap-3'

/** Texto do botão (?) de cada bloco. */
const VER_EXPLICACAO = 'Ver explicação'

/** Qual explicação está aberta: um bloco fixo ou o "Valor" de uma etapa. */
type Alvo = ChaveBloco | { etapa: CategoriaPerpetuo }
type Explicar = (alvo: Alvo) => void

function pct(fracao: number): string {
  return `${(fracao * 100).toLocaleString('pt-BR', { maximumFractionDigits: 2 })}%`
}

function brlOuTraco(valor: number | null): string {
  return valor === null ? '—' : formatBRLPreciso(valor)
}

/** Linha de apoio do Faturamento Líquido quando há venda em dólar/euro. */
function subInternacional(resumo: ResumoPerpetuo): string | undefined {
  const qtd = resumo.vendas_internacionais ?? 0
  if (qtd === 0) return undefined
  const vendas = qtd === 1 ? '1 venda internacional' : `${formatNum(qtd)} vendas internacionais`
  return `Inclui ${vendas}, convertidas pra reais`
}

/** Monta a explicação com os números atuais do resumo (acompanha o
 * auto-refresh mesmo com o pop-up aberto). */
function explicacaoDoAlvo(alvo: Alvo | null, resumo: ResumoPerpetuo): ExplicacaoBloco | null {
  if (alvo === null) return null
  if (typeof alvo === 'string') return explicarBloco(alvo, resumo)
  const etapa = resumo.por_categoria.find((e) => e.categoria === alvo.etapa)
  return etapa ? explicarValorEtapa(etapa, resumo) : null
}

/**
 * Blocos do topo do perpétuo. Todos os números vêm prontos do backend
 * (perpetuo_resumo_service) — aqui só formata. O (?) de cada bloco abre
 * um pop-up com a explicação e a conta (lib/explicacoesPerpetuo).
 */
export function BlocosResumoPerpetuo({
  resumo,
  ofertas,
}: {
  resumo: ResumoPerpetuo
  /** Ofertas cadastradas — alimentam o (?) de cada etapa do funil. */
  ofertas: PerpetuoOfertaDetalhe[]
}) {
  const [alvo, setAlvo] = useState<Alvo | null>(null)
  return (
    <div style={{ display: 'grid', gap: 12, marginBottom: '1.5rem' }}>
      <BlocosPrincipais resumo={resumo} explicar={setAlvo} />
      <BlocosCustos resumo={resumo} explicar={setAlvo} />
      <BlocosEtapas resumo={resumo} ofertas={ofertas} explicar={setAlvo} />
      <ExplicacaoBlocoModal
        explicacao={explicacaoDoAlvo(alvo, resumo)}
        onFechar={() => setAlvo(null)}
      />
    </div>
  )
}

function BlocosPrincipais({ resumo, explicar }: { resumo: ResumoPerpetuo; explicar: Explicar }) {
  const positivo = resumo.resultado >= 0
  return (
    <div className={GRID}>
      <KPICard
        label="Resultado"
        valor={formatBRLPreciso(resumo.resultado)}
        corValor={positivo ? VERDE : VERMELHO}
        onAjuda={() => explicar('resultado')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label="ROAS"
        valor={formatRoas(resumo.roas)}
        corValor={resumo.roas === null ? 'var(--text-dim)' : '#7C6AF7'}
        onAjuda={() => explicar('roas')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label="CPA"
        valor={brlOuTraco(resumo.cpa)}
        onAjuda={() => explicar('cpa')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label="Ticket Médio"
        valor={brlOuTraco(resumo.ticket_medio)}
        onAjuda={() => explicar('ticket_medio')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label="Faturamento Líquido"
        valor={formatBRLPreciso(resumo.faturamento_liquido)}
        corValor={VERDE}
        sub={subInternacional(resumo)}
        onAjuda={() => explicar('faturamento_liquido')}
        tituloAjuda={VER_EXPLICACAO}
      />
    </div>
  )
}

function BlocosCustos({ resumo, explicar }: { resumo: ResumoPerpetuo; explicar: Explicar }) {
  return (
    <div className={GRID}>
      <KPICard
        label="Faturamento Bruto"
        valor={formatBRLPreciso(resumo.faturamento_bruto)}
        onAjuda={() => explicar('faturamento_bruto')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label="Custo Total"
        valor={formatBRLPreciso(resumo.custo_total)}
        onAjuda={() => explicar('custo_total')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label="Custo de Anúncios"
        valor={formatBRLPreciso(resumo.custo_anuncios)}
        corValor="#F59E0B"
        onAjuda={() => explicar('custo_anuncios')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label="Impostos Totais"
        valor={formatBRLPreciso(resumo.impostos_totais)}
        onAjuda={() => explicar('impostos_totais')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label={`Taxa Hotmart (${rotuloTaxaHotmart(resumo)})`}
        valor={formatBRLPreciso(resumo.taxas_hotmart)}
        onAjuda={() => explicar('taxa_hotmart')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label={`Taxa Meta (${pct(resumo.pct_taxa_meta)})`}
        valor={formatBRLPreciso(resumo.taxa_meta)}
        onAjuda={() => explicar('taxa_meta')}
        tituloAjuda={VER_EXPLICACAO}
      />
      <KPICard
        label={`Taxa Empresa (${pct(resumo.pct_taxa_empresa)})`}
        valor={formatBRLPreciso(resumo.taxa_empresa)}
        onAjuda={() => explicar('taxa_empresa')}
        tituloAjuda={VER_EXPLICACAO}
      />
    </div>
  )
}

/** Uma linha com a qtd de vendas por etapa e outra com o valor líquido,
 * alinhadas (mesmo nº de colunas). O (?) das vendas abre as ofertas da
 * etapa (o que é Upsell 1, Downsell 2 etc.); o (?) do valor, a explicação. */
function BlocosEtapas({
  resumo,
  ofertas,
  explicar,
}: {
  resumo: ResumoPerpetuo
  ofertas: PerpetuoOfertaDetalhe[]
  explicar: Explicar
}) {
  const [etapaAberta, setEtapaAberta] = useState<CategoriaPerpetuo | null>(null)
  if (resumo.por_categoria.length === 0) return null
  const colunas = {
    gridTemplateColumns: `repeat(auto-fit, minmax(150px, 1fr))`,
  }
  return (
    <>
      <div className="grid gap-3" style={colunas}>
        {resumo.por_categoria.map((e) => (
          <KPICard
            key={`qtd-${e.categoria}`}
            label={`Vendas ${ROTULO_CATEGORIA_PERPETUO[e.categoria]}`}
            valor={formatNum(e.quantidade)}
            corValor={COR_CATEGORIA_PERPETUO[e.categoria]}
            onAjuda={() => setEtapaAberta(e.categoria)}
            tituloAjuda="Ver produto e ofertas dessa etapa"
          />
        ))}
      </div>
      <Modal
        aberto={etapaAberta !== null}
        titulo={etapaAberta ? `${ROTULO_CATEGORIA_PERPETUO[etapaAberta]} — ofertas` : ''}
        onFechar={() => setEtapaAberta(null)}
        largura={560}
      >
        {etapaAberta && (
          <OfertasDaEtapa ofertas={ofertas.filter((o) => o.categoria === etapaAberta)} />
        )}
      </Modal>
      <div className="grid gap-3" style={colunas}>
        {resumo.por_categoria.map((e) => (
          <KPICard
            key={`valor-${e.categoria}`}
            label={`Valor ${ROTULO_CATEGORIA_PERPETUO[e.categoria]}`}
            valor={formatBRLPreciso(e.valor)}
            onAjuda={() => explicar({ etapa: e.categoria })}
            tituloAjuda={VER_EXPLICACAO}
          />
        ))}
      </div>
    </>
  )
}

/** Ticket da oferta: preço cadastrado; sem ele, a média paga no período. */
function ticketDaOferta(o: PerpetuoOfertaDetalhe): string {
  if (o.preco_oferta !== null && o.preco_oferta !== undefined) {
    return formatBRLPreciso(o.preco_oferta)
  }
  if (o.quantidade > 0) {
    return `${formatBRLPreciso(o.valor_vendas / o.quantidade)} (média)`
  }
  return '—'
}

/** Conteúdo do pop-up do (?): ofertas da etapa agrupadas por produto. */
function OfertasDaEtapa({ ofertas }: { ofertas: PerpetuoOfertaDetalhe[] }) {
  if (ofertas.length === 0) {
    return <p style={{ margin: 0, fontSize: 13, color: 'var(--text-faint)' }}>Nenhuma oferta nessa etapa.</p>
  }
  const porProduto = new Map<string, PerpetuoOfertaDetalhe[]>()
  for (const o of ofertas) {
    const produto = o.produto ?? 'Produto sem venda ainda'
    porProduto.set(produto, [...(porProduto.get(produto) ?? []), o])
  }
  return (
    <div style={{ display: 'grid', gap: 14 }}>
      {[...porProduto.entries()].map(([produto, lista]) => (
        <div key={produto}>
          <p style={{ margin: '0 0 6px', fontSize: 12, fontWeight: 700, color: 'var(--text)' }}>
            {produto}
          </p>
          <div style={{ display: 'grid', gap: 6 }}>
            {lista.map((o) => (
              <LinhaOferta key={o.id} oferta={o} />
            ))}
          </div>
        </div>
      ))}
      <p style={{ margin: 0, fontSize: 11, color: 'var(--text-faint)' }}>
        Ticket = preço cadastrado da oferta (ou a média paga no período, quando não há preço
        cadastrado). Vendas = no período filtrado.
      </p>
    </div>
  )
}

function LinhaOferta({ oferta: o }: { oferta: PerpetuoOfertaDetalhe }) {
  return (
    <div
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        gap: 12,
        padding: '8px 12px',
        background: 'var(--surface-2)',
        border: '1px solid var(--border)',
        borderRadius: 8,
        opacity: o.oculta ? 0.6 : 1,
      }}
    >
      <div style={{ minWidth: 0 }}>
        <p style={{ margin: 0, fontSize: 13, color: 'var(--text)' }}>
          {o.oferta_nome ?? o.oferta_codigo}
          {o.oculta ? ' (oculta)' : ''}
        </p>
        <p style={{ margin: 0, fontSize: 11, color: 'var(--text-faint)' }}>
          cód: {o.oferta_codigo} · {formatNum(o.quantidade)}{' '}
          {o.quantidade === 1 ? 'venda' : 'vendas'}
        </p>
      </div>
      <p style={{ margin: 0, fontSize: 14, fontWeight: 700, color: 'var(--text)', whiteSpace: 'nowrap' }}>
        {ticketDaOferta(o)}
      </p>
    </div>
  )
}
