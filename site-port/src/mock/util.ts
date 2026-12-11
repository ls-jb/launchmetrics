import { addDays, format, parseISO } from 'date-fns'

/**
 * Utilitários da camada de dados fictícios (modo demonstração).
 * Nada aqui fala com rede — tudo roda em memória no navegador.
 */

// PRNG determinístico (mulberry32): a demo gera sempre os mesmos números
// para uma mesma data, então o visitante vê um dashboard estável.
export function criarRng(semente: number): () => number {
  let a = semente >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export const rng = criarRng(20260924)

export function inteiroEntre(min: number, max: number): number {
  return Math.floor(rng() * (max - min + 1)) + min
}

export function chance(p: number): boolean {
  return rng() < p
}

export function escolher<T>(itens: readonly T[]): T {
  return itens[Math.floor(rng() * itens.length)]
}

/** Aproximação de Poisson (Knuth) — boa pra volumes diários pequenos. */
export function poisson(media: number): number {
  if (media > 40) return Math.max(0, Math.round(media + (rng() - 0.5) * 2 * Math.sqrt(media) * 1.7))
  const l = Math.exp(-media)
  let k = 0
  let p = 1
  do {
    k++
    p *= rng()
  } while (p > l)
  return k - 1
}

// ------------------------------------------------------------
// Datas (sempre relativas a hoje, pra demo nunca "envelhecer")
// ------------------------------------------------------------
export const HOJE = format(new Date(), 'yyyy-MM-dd')

export function diaRelativo(offset: number): string {
  return format(addDays(parseISO(HOJE), offset), 'yyyy-MM-dd')
}

export function somarDias(dia: string, n: number): string {
  return format(addDays(parseISO(dia), n), 'yyyy-MM-dd')
}

/** Lista de dias [inicio, fim] inclusive, no formato YYYY-MM-DD. */
export function diasEntre(inicio: string, fim: string): string[] {
  const dias: string[] = []
  for (let d = inicio; d <= fim; d = somarDias(d, 1)) dias.push(d)
  return dias
}

export function menorDia(a: string, b: string): string {
  return a < b ? a : b
}

export function diaDaVenda(dataVenda: string): string {
  return dataVenda.slice(0, 10)
}

export function horarioAleatorio(dia: string): string {
  const h = String(inteiroEntre(7, 23)).padStart(2, '0')
  const m = String(inteiroEntre(0, 59)).padStart(2, '0')
  const s = String(inteiroEntre(0, 59)).padStart(2, '0')
  return `${dia}T${h}:${m}:${s}-03:00`
}

// ------------------------------------------------------------
// Ids, latência simulada e erros no formato do FastAPI
// ------------------------------------------------------------
let contadorId = 0
export function novoId(prefixo: string): string {
  contadorId++
  return `${prefixo}-${contadorId.toString(36)}-${Math.floor(rng() * 1e6).toString(36)}`
}

export function arredondar(valor: number): number {
  return Math.round(valor * 100) / 100
}

/** Simula a latência de uma API real e devolve um clone (evita mutação). */
export function responder<T>(dados: T, ms = 220): Promise<T> {
  const copia = structuredClone(dados)
  return new Promise((resolve) => setTimeout(() => resolve(copia), ms))
}

/** Rejeita com um erro no mesmo formato do Axios+FastAPI, pra `extrairErro`. */
export function falhar(detail: string, ms = 220): Promise<never> {
  const erro = Object.assign(new Error(detail), { response: { data: { detail } } })
  return new Promise((_, reject) => setTimeout(() => reject(erro), ms))
}
