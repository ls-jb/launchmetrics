import { useState } from 'react'

export type AbaPerpetuo = 'ofertas' | 'vsls' | 'campanhas'

export const ABAS_PERPETUO: AbaPerpetuo[] = ['ofertas', 'vsls', 'campanhas']

const CHAVE_ABA = 'launchmetrics:perpetuo:aba'
const CHAVE_VSL_OCULTA = 'launchmetrics:perpetuo:aba-vsls-oculta'

function ler(chave: string): string | null {
  try {
    return localStorage.getItem(chave)
  } catch {
    return null // sem localStorage (aba anônima etc.)
  }
}

function gravar(chave: string, valor: string) {
  try {
    localStorage.setItem(chave, valor)
  } catch {
    // a escolha só não fica salva
  }
}

function abaSalva(vslOculta: boolean): AbaPerpetuo {
  const salva = ler(CHAVE_ABA)
  const aba = ABAS_PERPETUO.find((a) => a === salva) ?? 'ofertas'
  return aba === 'vsls' && vslOculta ? 'ofertas' : aba
}

/** Aba aberta no detalhe do perpétuo e a preferência de ocultar a aba de
 * VSLs. As duas ficam salvas no navegador e valem pra todos os perpétuos. */
export function useAbasPerpetuo() {
  const [vslOculta, setVslOculta] = useState(() => ler(CHAVE_VSL_OCULTA) === '1')
  const [aba, setAba] = useState<AbaPerpetuo>(() => abaSalva(ler(CHAVE_VSL_OCULTA) === '1'))

  const mudarAba = (nova: AbaPerpetuo) => {
    setAba(nova)
    gravar(CHAVE_ABA, nova)
  }

  const ocultarVsl = () => {
    setVslOculta(true)
    gravar(CHAVE_VSL_OCULTA, '1')
    if (aba === 'vsls') mudarAba('ofertas')
  }

  const mostrarVsl = () => {
    setVslOculta(false)
    gravar(CHAVE_VSL_OCULTA, '0')
    mudarAba('vsls')
  }

  return { aba, mudarAba, vslOculta, ocultarVsl, mostrarVsl }
}
