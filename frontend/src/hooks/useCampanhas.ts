import { useCallback, useEffect, useRef, useState } from 'react'

import { extrairErro } from '@/lib/erro'
import { perpetuosService } from '@/services/perpetuosService'
import type { FiltroStatusCampanha, PainelCampanhas } from '@/types'

/** Filhos de uma linha aberta (conjuntos de uma campanha ou anúncios de um
 * conjunto). */
export interface FilhosCampanha {
  carregando: boolean
  erro: string
  painel: PainelCampanhas | null
}

const SEPARADOR = '\u001f'

/** Caminho até a linha: [campanha] ou [campanha, conjunto] (as `chave`s). */
export const chaveDoCaminho = (caminho: string[]) => caminho.join(SEPARADOR)

export const FILTROS_STATUS_CAMPANHA: FiltroStatusCampanha[] = ['todas', 'ativas', 'desativadas']

const CHAVE_FILTRO_STATUS = 'launchmetrics:perpetuo:campanhas-status'

/** Filtro "todas / ativas / desativadas" da aba Campanhas. Fica salvo no
 * navegador e vale pra todos os perpétuos. */
export function useFiltroStatusCampanhas() {
  const [status, setStatus] = useState<FiltroStatusCampanha>(() => {
    try {
      const salvo = localStorage.getItem(CHAVE_FILTRO_STATUS)
      return FILTROS_STATUS_CAMPANHA.find((f) => f === salvo) ?? 'todas'
    } catch {
      return 'todas' // sem localStorage (aba anônima etc.)
    }
  })

  const mudarStatus = (novo: FiltroStatusCampanha) => {
    setStatus(novo)
    try {
      localStorage.setItem(CHAVE_FILTRO_STATUS, novo)
    } catch {
      // a escolha só não fica salva
    }
  }

  return { status, mudarStatus }
}

/** Dados da aba Campanhas: o painel do período e os filhos das linhas que
 * o usuário abriu (buscados só quando abre). Trocar o período, o filtro de
 * status ou atualizar recarrega o painel e fecha as linhas abertas. O filtro
 * vale pra lista de campanhas: dentro de uma campanha aberta aparecem todos
 * os conjuntos e anúncios, cada um com o seu status. */
export function useCampanhas(
  perpetuoId: string,
  inicio?: string,
  fim?: string,
  status: FiltroStatusCampanha = 'todas',
) {
  const [painel, setPainel] = useState<PainelCampanhas | null>(null)
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState('')
  const [filhos, setFilhos] = useState<Record<string, FilhosCampanha>>({})
  // Trocando o período rápido, uma resposta antiga pode chegar depois da
  // nova — só a carga mais recente (e os filhos dela) pode gravar no state.
  const cargaRef = useRef(0)

  const carregar = useCallback(async () => {
    const carga = ++cargaRef.current
    setCarregando(true)
    setErro('')
    setFilhos({})
    try {
      const p = await perpetuosService.campanhas(perpetuoId, inicio, fim, {}, status)
      if (carga === cargaRef.current) setPainel(p)
    } catch (e) {
      if (carga === cargaRef.current) setErro(extrairErro(e))
    } finally {
      if (carga === cargaRef.current) setCarregando(false)
    }
  }, [perpetuoId, inicio, fim, status])

  useEffect(() => {
    carregar()
  }, [carregar])

  const abrir = async (caminho: string[]) => {
    const chave = chaveDoCaminho(caminho)
    const carga = cargaRef.current
    // Só grava se a carga ainda é a mesma e a linha continua aberta
    const gravar = (estado: FilhosCampanha) =>
      setFilhos((atual) =>
        carga === cargaRef.current && chave in atual ? { ...atual, [chave]: estado } : atual,
      )
    setFilhos((atual) => ({ ...atual, [chave]: { carregando: true, erro: '', painel: null } }))
    try {
      const p = await perpetuosService.campanhas(perpetuoId, inicio, fim, {
        campanha: caminho[0],
        conjunto: caminho[1],
      })
      gravar({ carregando: false, erro: '', painel: p })
    } catch (e) {
      gravar({ carregando: false, erro: extrairErro(e), painel: null })
    }
  }

  const fechar = (caminho: string[]) => {
    const chave = chaveDoCaminho(caminho)
    setFilhos((atual) =>
      Object.fromEntries(
        Object.entries(atual).filter(([c]) => c !== chave && !c.startsWith(chave + SEPARADOR)),
      ),
    )
  }

  /** Abre a linha (buscando os filhos) ou fecha se já estava aberta. */
  const alternar = (caminho: string[]) => {
    if (chaveDoCaminho(caminho) in filhos) fechar(caminho)
    else void abrir(caminho)
  }

  return { painel, carregando, erro, filhos, carregar, alternar, tentarDeNovo: abrir }
}
