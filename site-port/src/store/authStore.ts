import { create } from 'zustand'

import { USUARIO_DEMO, usuariosService } from '@/services/usuariosService'
import type { Papel } from '@/types'

// Modo demonstração: sem Supabase. O visitante entra direto como o
// usuário demo (admin) e o login aceita qualquer email/senha.

export interface UsuarioSessao {
  id: string
  email: string | null
}

interface AuthState {
  user: UsuarioSessao | null
  papel: Papel | null
  carregando: boolean
  inicializar: () => Promise<void>
  login: (email: string, senha: string) => Promise<void>
  logout: () => Promise<void>
  carregarPapel: () => Promise<void>
}

const SESSAO_DEMO: UsuarioSessao = { id: USUARIO_DEMO.user_id, email: USUARIO_DEMO.email }

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  papel: null,
  carregando: true,

  inicializar: async () => {
    set({ user: SESSAO_DEMO, carregando: false })
    await get().carregarPapel()
  },

  carregarPapel: async () => {
    const perfil = await usuariosService.meuPerfil()
    set({ papel: perfil.papel })
  },

  login: async (email) => {
    set({ user: { id: SESSAO_DEMO.id, email: email || SESSAO_DEMO.email } })
    await get().carregarPapel()
  },

  logout: async () => {
    set({ user: null, papel: null })
  },
}))
