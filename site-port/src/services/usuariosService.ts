import { diaRelativo, falhar, novoId, responder } from '@/mock/util'
import type { MeuPerfil, Papel, Usuario } from '@/types'

// Modo demonstração: usuários fictícios em memória.

export interface UsuarioCreatePayload {
  email: string
  senha: string
  nome?: string | null
  papel: Papel
}

export const USUARIO_DEMO: MeuPerfil = {
  user_id: 'usuario-demo',
  email: 'demo@exemplo.com',
  nome: 'Usuário Demo',
  papel: 'admin',
}

const usuarios: Usuario[] = [
  { ...USUARIO_DEMO, criado_em: `${diaRelativo(-180)}T09:00:00-03:00` },
  { user_id: 'usuario-2', email: 'gestor@exemplo.com', nome: 'Gestor de Tráfego', papel: 'admin', criado_em: `${diaRelativo(-150)}T09:00:00-03:00` },
  { user_id: 'usuario-3', email: 'comercial@exemplo.com', nome: 'Time Comercial', papel: 'viewer', criado_em: `${diaRelativo(-90)}T09:00:00-03:00` },
  { user_id: 'usuario-4', email: 'financeiro@exemplo.com', nome: 'Financeiro', papel: 'viewer', criado_em: `${diaRelativo(-40)}T09:00:00-03:00` },
]

export const usuariosService = {
  meuPerfil: () => responder(USUARIO_DEMO, 80),

  listar: () => responder(usuarios),

  criar: (dados: UsuarioCreatePayload) => {
    if (usuarios.some((u) => u.email === dados.email)) return falhar('Já existe um usuário com esse email')
    if (dados.senha.length < 6) return falhar('senha: mínimo de 6 caracteres')
    const novo: Usuario = {
      user_id: novoId('usuario'),
      email: dados.email,
      nome: dados.nome ?? null,
      papel: dados.papel,
      criado_em: new Date().toISOString(),
    }
    usuarios.push(novo)
    return responder(novo)
  },

  atualizarPapel: (userId: string, papel: Papel) => {
    const u = usuarios.find((x) => x.user_id === userId)
    if (!u) return falhar('Usuário não encontrado')
    u.papel = papel
    return responder(u)
  },

  remover: (userId: string) => {
    if (userId === USUARIO_DEMO.user_id) return falhar('Você não pode remover o próprio usuário')
    const idx = usuarios.findIndex((u) => u.user_id === userId)
    if (idx < 0) return falhar('Usuário não encontrado')
    usuarios.splice(idx, 1)
    return responder(undefined)
  },
}
