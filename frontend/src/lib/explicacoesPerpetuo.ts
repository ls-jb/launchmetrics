/**
 * Textos do pop-up (?) de cada bloco do topo do perpétuo.
 *
 * Só monta texto: os números vêm prontos do backend (ResumoPerpetuo) e
 * aqui são apenas formatados dentro da conta, pra pessoa ver de onde saiu
 * o valor do bloco no período que está na tela.
 */
import { ROTULO_CATEGORIA_PERPETUO } from '@/lib/categoriasPerpetuo'
import { formatBRLPreciso, formatNum } from '@/lib/tokens'
import type { ResumoEtapaPerpetuo, ResumoPerpetuo } from '@/types'

export type ChaveBloco =
  | 'resultado'
  | 'roas'
  | 'cpa'
  | 'ticket_medio'
  | 'faturamento_liquido'
  | 'faturamento_bruto'
  | 'custo_total'
  | 'custo_anuncios'
  | 'impostos_totais'
  | 'taxa_hotmart'
  | 'taxa_meta'
  | 'taxa_empresa'

/** Uma linha da conta: "− Custo Total ........ R$ 94.994,00". */
export interface LinhaConta {
  /** Sinal na frente da linha ('' na primeira, '=' na do resultado). */
  operador: '' | '+' | '−' | '×' | '÷' | '='
  rotulo: string
  valor: string
}

export interface ExplicacaoBloco {
  titulo: string
  /** O que o bloco mostra, em uma ou duas frases. */
  oQueE: string
  /** A conta com os números do período da tela. */
  conta: LinhaConta[]
  /** Regras e cuidados ("vale saber"). */
  notas: string[]
}

type Montador = (r: ResumoPerpetuo) => ExplicacaoBloco

const brl = formatBRLPreciso

function pct(fracao: number): string {
  return `${(fracao * 100).toLocaleString('pt-BR', { maximumFractionDigits: 2 })}%`
}

function vendas(qtd: number): string {
  return qtd === 1 ? '1 venda' : `${formatNum(qtd)} vendas`
}

/** "1,19" — ROAS sempre com vírgula e 2 casas. */
export function formatRoas(roas: number | null): string {
  if (roas === null) return '—'
  return roas.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function brlOuTraco(valor: number | null): string {
  return valor === null ? '—' : brl(valor)
}

/** "4% + R$ 1,00" */
export function rotuloTaxaHotmart(r: ResumoPerpetuo): string {
  return `${pct(r.pct_taxa_hotmart)} + ${brl(r.taxa_hotmart_por_venda)}`
}

const QUAIS_VENDAS_ENTRAM =
  'Só entram vendas com status Aprovada ou Completa na Hotmart. Reclamada (o cliente pediu reembolso), Reembolsada, Chargeback, Cancelada e Aguardando pagamento ficam fora.'

const PERIODO_RECENTE =
  'Em períodos recentes o número ainda pode cair: se um cliente pedir reembolso dentro da garantia, a venda sai do dash na hora.'

const resultado: Montador = (r) => ({
  titulo: 'Resultado',
  oQueE:
    'É o lucro do período: o que sobra do faturamento depois de pagar a Hotmart, os anúncios e os impostos.',
  conta: [
    { operador: '', rotulo: 'Faturamento Líquido', valor: brl(r.faturamento_liquido) },
    { operador: '−', rotulo: 'Custo Total', valor: brl(r.custo_total) },
    { operador: '=', rotulo: 'Resultado', valor: brl(r.resultado) },
  ],
  notas: [
    'O Custo Total é a soma de Custo de Anúncios, Taxa Meta e Taxa Empresa.',
    'A Taxa Hotmart não aparece nesta conta porque já foi descontada dentro do Faturamento Líquido.',
    'Verde é lucro, vermelho é prejuízo.',
    PERIODO_RECENTE,
  ],
})

const roas: Montador = (r) => ({
  titulo: 'ROAS',
  oQueE:
    'Retorno sobre o investimento em anúncios: quanto voltou de Faturamento Líquido para cada R$ 1 gasto na Meta, já contando o imposto da Meta.',
  conta: [
    { operador: '', rotulo: 'Faturamento Líquido', valor: brl(r.faturamento_liquido) },
    {
      operador: '÷',
      rotulo: 'Custo de Anúncios + Taxa Meta',
      valor: `${brl(r.custo_anuncios)} + ${brl(r.taxa_meta)}`,
    },
    { operador: '=', rotulo: 'ROAS', valor: formatRoas(r.roas) },
  ],
  notas: [
    'ROAS 2,00 quer dizer que cada R$ 1 investido trouxe R$ 2 de Faturamento Líquido.',
    'A Taxa Empresa não entra nesta conta. Por isso ROAS 1,00 ainda é prejuízo: o ponto de empate fica um pouco acima de 1.',
    'Sem gasto em anúncios no período, aparece "—".',
  ],
})

const cpa: Montador = (r) => ({
  titulo: 'CPA',
  oQueE:
    'Custo por aquisição: quanto custou, em anúncio, cada venda da oferta de entrada (Front).',
  conta: [
    {
      operador: '',
      rotulo: 'Custo de Anúncios + Taxa Meta',
      valor: `${brl(r.custo_anuncios)} + ${brl(r.taxa_meta)}`,
    },
    { operador: '÷', rotulo: 'Vendas Front', valor: formatNum(r.vendas_front) },
    { operador: '=', rotulo: 'CPA', valor: brlOuTraco(r.cpa) },
  ],
  notas: [
    'Só as vendas da etapa Front entram na divisão. Upsell, downsell e order bump são compras do mesmo cliente, então não contam como nova aquisição.',
    'Compare com o Ticket Médio: se o Ticket Médio é maior que o CPA, cada cliente paga o anúncio que o trouxe.',
    'Sem venda Front no período, aparece "—".',
  ],
})

const ticketMedio: Montador = (r) => ({
  titulo: 'Ticket Médio',
  oQueE:
    'Quanto cada cliente do Front gerou de Faturamento Líquido, somando tudo o que ele comprou no funil.',
  conta: [
    {
      operador: '',
      rotulo: 'Faturamento Líquido (todas as etapas)',
      valor: brl(r.faturamento_liquido),
    },
    { operador: '÷', rotulo: 'Vendas Front', valor: formatNum(r.vendas_front) },
    { operador: '=', rotulo: 'Ticket Médio', valor: brlOuTraco(r.ticket_medio) },
  ],
  notas: [
    'Não é o preço da oferta de entrada: inclui também os upsells, downsells e order bumps.',
    'Ticket Médio ÷ CPA dá o ROAS.',
  ],
})

const faturamentoLiquido: Montador = (r) => ({
  titulo: 'Faturamento Líquido',
  oQueE: 'O faturamento do período depois de tirar a taxa da Hotmart.',
  conta: [
    { operador: '', rotulo: 'Faturamento Bruto', valor: brl(r.faturamento_bruto) },
    {
      operador: '−',
      rotulo: `Taxa Hotmart (${rotuloTaxaHotmart(r)} por venda)`,
      valor: brl(r.taxas_hotmart),
    },
    { operador: '=', rotulo: 'Faturamento Líquido', valor: brl(r.faturamento_liquido) },
  ],
  notas: [
    QUAIS_VENDAS_ENTRAM,
    'Comissão de afiliado não é descontada aqui. Em períodos com venda de afiliado, este número fica um pouco acima da "Receita Líquida" que a Hotmart mostra.',
    'Vendas em dólar ou euro entram em reais.',
    'ROAS, Ticket Médio e Resultado partem deste número.',
  ],
})

const faturamentoBruto: Montador = (r) => ({
  titulo: 'Faturamento Bruto',
  oQueE:
    'A soma do valor de todas as vendas do período, antes de qualquer desconto. É a base das taxas da Hotmart e da empresa.',
  conta: [
    {
      operador: '',
      rotulo: `Soma do valor de ${vendas(r.vendas_total)}`,
      valor: brl(r.faturamento_bruto),
    },
  ],
  notas: [
    'Entra o valor cobrado pela oferta, sem os juros do parcelamento. Os juros são pagos pelo cliente à Hotmart e não chegam até a empresa.',
    'Numa venda parcelada, a Hotmart pode registrar um valor um pouco acima do preço cheio da oferta. É esse valor que conta, porque é sobre ele que ela calcula a taxa.',
    QUAIS_VENDAS_ENTRAM,
    'Só contam as ofertas cadastradas neste perpétuo. Se o mesmo e-mail compra a mesma oferta duas vezes, conta só a primeira. Em assinatura, conta só a primeira cobrança.',
  ],
})

const custoTotal: Montador = (r) => ({
  titulo: 'Custo Total',
  oQueE: 'Tudo o que sai para pagar os anúncios e os impostos do período.',
  conta: [
    { operador: '', rotulo: 'Custo de Anúncios', valor: brl(r.custo_anuncios) },
    { operador: '+', rotulo: `Taxa Meta (${pct(r.pct_taxa_meta)})`, valor: brl(r.taxa_meta) },
    {
      operador: '+',
      rotulo: `Taxa Empresa (${pct(r.pct_taxa_empresa)})`,
      valor: brl(r.taxa_empresa),
    },
    { operador: '=', rotulo: 'Custo Total', valor: brl(r.custo_total) },
  ],
  notas: [
    'A Taxa Hotmart não entra aqui: ela já foi descontada no Faturamento Líquido. Se entrasse, seria descontada duas vezes.',
    'Resultado = Faturamento Líquido − Custo Total.',
  ],
})

const custoAnuncios: Montador = (r) => ({
  titulo: 'Custo de Anúncios',
  oQueE: 'Quanto foi investido em anúncios no período.',
  conta: [
    {
      operador: '',
      rotulo: 'Gasto na Meta Ads + aportes manuais',
      valor: brl(r.custo_anuncios),
    },
  ],
  notas: [
    'O gasto vem direto da Meta Ads, das contas de anúncio configuradas neste perpétuo, e atualiza a cada 30 minutos.',
    'Valores lançados à mão em "Aportes" somam aqui.',
    'A Meta costuma ajustar em alguns reais o gasto dos últimos dias. Por isso o valor de ontem pode mudar um pouco.',
    'O filtro "Considerar" não mexe neste bloco: o investimento é sempre o total do perpétuo.',
  ],
})

const impostosTotais: Montador = (r) => ({
  titulo: 'Impostos Totais',
  oQueE: 'A soma dos dois impostos do período.',
  conta: [
    { operador: '', rotulo: `Taxa Meta (${pct(r.pct_taxa_meta)})`, valor: brl(r.taxa_meta) },
    {
      operador: '+',
      rotulo: `Taxa Empresa (${pct(r.pct_taxa_empresa)})`,
      valor: brl(r.taxa_empresa),
    },
    { operador: '=', rotulo: 'Impostos Totais', valor: brl(r.impostos_totais) },
  ],
  notas: [
    'Cada imposto tem uma base diferente: a Taxa Meta incide sobre o investimento em anúncios, e a Taxa Empresa sobre o Faturamento Bruto.',
    'Os dois entram no Custo Total.',
  ],
})

const taxaHotmart: Montador = (r) => ({
  titulo: `Taxa Hotmart (${rotuloTaxaHotmart(r)})`,
  oQueE: 'O que a Hotmart cobra para processar as vendas do período.',
  conta: [
    {
      operador: '',
      rotulo: `${pct(r.pct_taxa_hotmart)} do Faturamento Bruto`,
      valor: `${pct(r.pct_taxa_hotmart)} × ${brl(r.faturamento_bruto)}`,
    },
    {
      operador: '+',
      rotulo: `${brl(r.taxa_hotmart_por_venda)} por venda`,
      valor: `${brl(r.taxa_hotmart_por_venda)} × ${vendas(r.vendas_total)}`,
    },
    { operador: '=', rotulo: 'Taxa Hotmart', valor: brl(r.taxas_hotmart) },
  ],
  notas: [
    'É cobrada sobre cada venda: uma porcentagem do valor mais um valor fixo.',
    'Já sai dentro do Faturamento Líquido, por isso não entra no Custo Total.',
    'Comissão de afiliado não está neste bloco.',
  ],
})

const taxaMeta: Montador = (r) => ({
  titulo: `Taxa Meta (${pct(r.pct_taxa_meta)})`,
  oQueE: 'Imposto sobre o que foi gasto com anúncios na Meta.',
  conta: [
    {
      operador: '',
      rotulo: `${pct(r.pct_taxa_meta)} do Custo de Anúncios`,
      valor: `${pct(r.pct_taxa_meta)} × ${brl(r.custo_anuncios)}`,
    },
    { operador: '=', rotulo: 'Taxa Meta', valor: brl(r.taxa_meta) },
  ],
  notas: [
    'Incide só sobre o investimento em anúncios, nunca sobre as vendas.',
    'Entra no Custo Total, no ROAS e no CPA.',
  ],
})

const taxaEmpresa: Montador = (r) => ({
  titulo: `Taxa Empresa (${pct(r.pct_taxa_empresa)})`,
  oQueE: 'Imposto da empresa sobre o faturamento das vendas.',
  conta: [
    {
      operador: '',
      rotulo: `${pct(r.pct_taxa_empresa)} do Faturamento Bruto`,
      valor: `${pct(r.pct_taxa_empresa)} × ${brl(r.faturamento_bruto)}`,
    },
    { operador: '=', rotulo: 'Taxa Empresa', valor: brl(r.taxa_empresa) },
  ],
  notas: [
    'Incide sobre o Faturamento Bruto (valor das vendas sem os juros do parcelamento), não sobre o líquido.',
    'Entra no Custo Total e no Resultado, mas não no ROAS nem no CPA.',
  ],
})

const MONTADORES: Record<ChaveBloco, Montador> = {
  resultado,
  roas,
  cpa,
  ticket_medio: ticketMedio,
  faturamento_liquido: faturamentoLiquido,
  faturamento_bruto: faturamentoBruto,
  custo_total: custoTotal,
  custo_anuncios: custoAnuncios,
  impostos_totais: impostosTotais,
  taxa_hotmart: taxaHotmart,
  taxa_meta: taxaMeta,
  taxa_empresa: taxaEmpresa,
}

export function explicarBloco(chave: ChaveBloco, resumo: ResumoPerpetuo): ExplicacaoBloco {
  return MONTADORES[chave](resumo)
}

/** Explicação do bloco "Valor <etapa>" (Front, Upsell 1, Downsell 2...). */
export function explicarValorEtapa(
  etapa: ResumoEtapaPerpetuo,
  resumo: ResumoPerpetuo,
): ExplicacaoBloco {
  const nome = ROTULO_CATEGORIA_PERPETUO[etapa.categoria]
  return {
    titulo: `Valor ${nome}`,
    oQueE: `O faturamento líquido das vendas da etapa ${nome} no período.`,
    conta: [
      { operador: '', rotulo: `Vendas ${nome}`, valor: formatNum(etapa.quantidade) },
      { operador: '=', rotulo: `Valor ${nome}`, valor: brl(etapa.valor) },
    ],
    notas: [
      `É o valor cobrado nas vendas dessa etapa menos a Taxa Hotmart (${rotuloTaxaHotmart(resumo)} por venda).`,
      'Somando o valor de todas as etapas chega-se ao Faturamento Líquido. Pode sobrar 1 ou 2 centavos de arredondamento.',
      'Para ver quais ofertas fazem parte dessa etapa, clique no (?) do bloco de vendas logo acima.',
    ],
  }
}
