import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { format, subDays } from 'date-fns'

interface FiltroDataProps {
  onChange: (inicio: string, fim: string) => void
  /** Período aplicado. Se mudar por fora (outro filtro da mesma tela), os
   * campos acompanham. */
  inicioInicial?: string
  fimInicial?: string
  /** Primeiro dia com dados (YYYY-MM-DD). Com ele aparece o atalho
   * "Máximo": desse dia até hoje. */
  inicioMaximo?: string
}

/** Botão de atalho / opção de filtro; `ativo` = é o que está valendo. */
export function estiloAtalhoFiltro(ativo: boolean, travado = false): CSSProperties {
  return {
    background: ativo ? '#7C6AF722' : 'var(--border)',
    border: `1px solid ${ativo ? '#7C6AF7' : 'var(--border-strong)'}`,
    borderRadius: 6,
    color: ativo ? 'var(--text-strong)' : 'var(--text-muted)',
    fontSize: 12,
    padding: '8px 12px',
    cursor: travado ? 'not-allowed' : 'pointer',
    opacity: travado ? 0.5 : 1,
  }
}

interface Atalho {
  label: string
  /** Quantos dias atrás começa. */
  dias: number
  /** Quantos dias atrás termina (0 = hoje). "Ontem" começa e termina ontem. */
  ateDias: number
}

const SETE_DIAS: Atalho = { label: '7 dias', dias: 6, ateDias: 0 }

const ATALHOS: Atalho[] = [
  { label: 'Hoje', dias: 0, ateDias: 0 },
  { label: 'Ontem', dias: 1, ateDias: 1 },
  SETE_DIAS,
  { label: '30 dias', dias: 29, ateDias: 0 },
  { label: '90 dias', dias: 89, ateDias: 0 },
]

const diasAtras = (dias: number) => format(subDays(new Date(), dias), 'yyyy-MM-dd')

/** O período do atalho "7 dias", pra quem precisa dele como padrão. */
export function periodoSeteDias(): { inicio: string; fim: string } {
  return { inicio: diasAtras(SETE_DIAS.dias), fim: diasAtras(SETE_DIAS.ateDias) }
}

// Regex de YYYY-MM-DD completo. Datas parciais do input (ex: enquanto o
// usuário digita "2026-06") devolvem string vazia e não são commitadas.
const FORMATO_DATA = /^\d{4}-\d{2}-\d{2}$/

// Enquanto o ano é digitado o input já devolve datas "completas" tipo
// 0002-10-03, 0020-10-03... Só aplica sozinho quando o ano faz sentido.
const ANO_MINIMO = 2000

// Espera o usuário parar de mexer antes de aplicar (evita 1 request por tecla).
const ATRASO_APLICAR_MS = 400

function dataCompleta(valor: string): boolean {
  return FORMATO_DATA.test(valor) && Number(valor.slice(0, 4)) >= ANO_MINIMO
}

export function FiltroData({ onChange, inicioInicial, fimInicial, inicioMaximo }: FiltroDataProps) {
  const hoje = format(new Date(), 'yyyy-MM-dd')
  const inicioPadrao = inicioInicial ?? format(subDays(new Date(), 6), 'yyyy-MM-dd')
  const fimPadrao = fimInicial ?? hoje

  // `inicio`/`fim` = o que está nos inputs; `aplicadoRef` = o que já foi
  // mandado pro pai. Ref (e não state) porque o setTimeout precisa ler o
  // valor atual, não o da renderização em que foi agendado.
  const [inicio, setInicio] = useState(inicioPadrao)
  const [fim, setFim] = useState(fimPadrao)
  const aplicadoRef = useRef({ inicio: inicioPadrao, fim: fimPadrao })

  // Aplica assim que a data fica completa — o seletor nativo de data não
  // dispara blur ao escolher o dia, então esperar o blur deixava o input
  // mostrando um período e os números mostrando outro.
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const cancelarTimer = () => {
    if (timerRef.current) clearTimeout(timerRef.current)
    timerRef.current = null
  }
  useEffect(() => cancelarTimer, [])

  // Período aplicado mudou por fora (ex.: outro filtro da mesma tela, ligado
  // ao mesmo período): os campos acompanham. Mudança que saiu daqui já está
  // em `aplicadoRef` e não faz nada.
  useEffect(() => {
    if (!inicioInicial || !fimInicial) return
    const aplicado = aplicadoRef.current
    if (inicioInicial === aplicado.inicio && fimInicial === aplicado.fim) return
    // digitação pela metade neste filtro não pode sobrescrever o que veio de fora
    cancelarTimer()
    aplicadoRef.current = { inicio: inicioInicial, fim: fimInicial }
    setInicio(inicioInicial)
    setFim(fimInicial)
  }, [inicioInicial, fimInicial])

  const commitar = (novoInicio: string, novoFim: string) => {
    cancelarTimer()
    const aplicado = aplicadoRef.current
    if (novoInicio === aplicado.inicio && novoFim === aplicado.fim) return
    aplicadoRef.current = { inicio: novoInicio, fim: novoFim }
    onChange(novoInicio, novoFim)
  }

  const aplicar = (novoInicio: string, novoFim: string) => {
    setInicio(novoInicio)
    setFim(novoFim)
    commitar(novoInicio, novoFim)
  }

  const agendarCommit = (novoInicio: string, novoFim: string) => {
    cancelarTimer()
    if (!dataCompleta(novoInicio) || !dataCompleta(novoFim)) return
    timerRef.current = setTimeout(() => commitar(novoInicio, novoFim), ATRASO_APLICAR_MS)
  }

  const alterarInicio = (valor: string) => {
    setInicio(valor)
    agendarCommit(valor, fim)
  }

  const alterarFim = (valor: string) => {
    setFim(valor)
    agendarCommit(inicio, valor)
  }

  // No blur/Enter aplica na hora; data incompleta volta pro último valor aplicado.
  const commitarInicio = () => {
    const aplicado = aplicadoRef.current
    if (!FORMATO_DATA.test(inicio)) {
      setInicio(aplicado.inicio)
      return
    }
    commitar(inicio, FORMATO_DATA.test(fim) ? fim : aplicado.fim)
  }

  const commitarFim = () => {
    const aplicado = aplicadoRef.current
    if (!FORMATO_DATA.test(fim)) {
      setFim(aplicado.fim)
      return
    }
    commitar(FORMATO_DATA.test(inicio) ? inicio : aplicado.inicio, fim)
  }

  const atalhos = ATALHOS.map((a) => ({
    label: a.label,
    inicio: diasAtras(a.dias),
    fim: diasAtras(a.ateDias),
  }))
  if (inicioMaximo && FORMATO_DATA.test(inicioMaximo)) {
    atalhos.push({ label: 'Máximo', inicio: inicioMaximo, fim: hoje })
  }

  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        gap: 12,
        alignItems: 'flex-end',
      }}
    >
      <div>
        <label style={{ display: 'block', fontSize: 11, color: 'var(--text-faint)', marginBottom: 6 }}>
          Início
        </label>
        <input
          type="date"
          value={inicio}
          onChange={(e) => alterarInicio(e.target.value)}
          onBlur={commitarInicio}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              ;(e.target as HTMLInputElement).blur()
            }
          }}
          style={{
            background: 'var(--surface-2)',
            border: '1px solid var(--border-strong)',
            borderRadius: 8,
            padding: '8px 12px',
            color: 'var(--text)',
            fontSize: 13,
            colorScheme: 'dark',
          }}
        />
      </div>
      <div>
        <label style={{ display: 'block', fontSize: 11, color: 'var(--text-faint)', marginBottom: 6 }}>
          Fim
        </label>
        <input
          type="date"
          value={fim}
          onChange={(e) => alterarFim(e.target.value)}
          onBlur={commitarFim}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              ;(e.target as HTMLInputElement).blur()
            }
          }}
          style={{
            background: 'var(--surface-2)',
            border: '1px solid var(--border-strong)',
            borderRadius: 8,
            padding: '8px 12px',
            color: 'var(--text)',
            fontSize: 13,
            colorScheme: 'dark',
          }}
        />
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
        {atalhos.map((a) => {
          const ativo = a.inicio === inicio && a.fim === fim
          return (
            <button
              key={a.label}
              aria-pressed={ativo}
              onClick={() => aplicar(a.inicio, a.fim)}
              style={estiloAtalhoFiltro(ativo)}
            >
              {a.label}
            </button>
          )
        })}
      </div>
    </div>
  )
}
