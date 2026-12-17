/**
 * Ou a aplicação, ou o login. Nunca os dois.
 *
 * A aplicação inteira fica atrás desta porta, e a porta **substitui** a árvore
 * em vez de cobri-la. É a diferença entre uma tela que parece protegida e uma
 * que está: sobreposto, o conteúdo continuaria montado atrás — legível por
 * inspetor, capturável em print, e ainda gerando requisição atrás de requisição
 * com uma sessão que já não vale.
 *
 * O que se perde com isso é o estado local das páginas — o texto de um campo
 * pela metade, um modal aberto. O que **não** se perde é o endereço: ele fica na
 * barra do navegador, e o router é remontado a partir dele. Voltar a entrar
 * devolve a mesma tela, no mesmo dataset. Era isso que importava preservar; o
 * resto vem do servidor e é buscado de novo.
 *
 * Falha de rede também cai no login. Não é sinal de sessão inválida, mas a
 * porta fecha para o lado seguro: com o backend fora do ar não há nada que a
 * aplicação possa mostrar de qualquer forma, e a tentativa de entrar mostra o
 * erro de conexão em palavras.
 */
import type { ReactNode } from "react";
import { Flex, Spinner } from "@chakra-ui/react";
import { useSession } from "@/hooks/useAuth";
import { LoginPage } from "@/pages/login/LoginPage";

export function AuthGate({ children }: { children: ReactNode }) {
  const session = useSession();

  // Enquanto o servidor não respondeu não se sabe nada. Mostrar o login neste
  // intervalo faria a tela piscar a cada recarga de quem já está autenticado.
  if (session.isPending) {
    return (
      <Flex minH="100dvh" align="center" justify="center" bg="bg.canvas">
        <Spinner size="lg" color="accent.solid" />
      </Flex>
    );
  }

  if (!session.data?.authenticated) return <LoginPage />;

  return <>{children}</>;
}
