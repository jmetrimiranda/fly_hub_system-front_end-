import { api } from "./client";
import type { AuthSession, Credentials } from "@/types/api";

/**
 * A porta de entrada.
 *
 * Nenhum destes métodos devolve o token, e não é omissão: o cookie de sessão é
 * `httpOnly` e o navegador o guarda sozinho. Ter o token em JavaScript seria
 * exatamente o que o `httpOnly` existe para negar — e o primeiro XSS levaria a
 * sessão junto. Daí não haver nada em `localStorage` neste projeto.
 */
export const authService = {
  /**
   * Responde **200 mesmo sem sessão**, com `authenticated: false`. É a pergunta
   * que a interface faz na montagem para decidir entre a aplicação e o login —
   * um 401 aqui dispararia o tratamento global de sessão perdida que ela está
   * justamente tentando evitar.
   */
  getSession: () => api.get<AuthSession>("/auth/me").then((r) => r.data),

  login: (credentials: Credentials) =>
    api.post<AuthSession>("/auth/login", credentials).then((r) => r.data),

  logout: () => api.post<AuthSession>("/auth/logout").then((r) => r.data),
};
