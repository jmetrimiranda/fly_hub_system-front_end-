/**
 * A sessão, do ponto de vista da interface.
 *
 * Ela é **estado de servidor** como qualquer outro, e por isso mora no cache do
 * TanStack Query e não no Zustand (ADR 001). A tentação de copiá-la para um
 * store é grande — "estou logado" parece estado de aplicação — mas quem decide
 * é o backend: o cookie pode vencer, ser apagado por outra aba ou deixar de
 * valer num reinício sem `SECRET_KEY`. Uma cópia local diria "logado" enquanto
 * toda requisição volta 401.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { authService } from "@/services/api";
import { keys } from "@/lib/queryKeys";
import type { Credentials } from "@/types/api";

export function useSession() {
  return useQuery({
    queryKey: keys.auth.session(),
    queryFn: authService.getSession,
    // A sessão vence sozinha, sem ninguém clicar em nada. Este é o único lugar
    // do projeto que revalida ao voltar o foco: quem deixou a aba aberta a noite
    // toda precisa descobrir isso ao voltar, e não no primeiro clique que falha.
    refetchOnWindowFocus: true,
    staleTime: 60_000,
    // Sem repetição: um 401 aqui é resposta, não falha de rede.
    retry: false,
  });
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (credentials: Credentials) => authService.login(credentials),
    // Tudo, e não só a sessão: o cache pode ter respostas vazias de antes de
    // entrar, e elas não podem virar a primeira tela de quem acabou de logar.
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: authService.logout,
    // `clear()` e não `invalidateQueries()`: sair tem que **apagar** o que
    // estava em memória. Invalidar deixaria os dados no cache, prontos para
    // reaparecer por um instante no login seguinte — de outra pessoa, talvez.
    onSuccess: () => queryClient.clear(),
  });
}
