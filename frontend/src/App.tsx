import { useEffect } from "react";
import { ChakraProvider } from "@chakra-ui/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "react-router-dom";
import { system } from "@/theme";
import { ColorModeProvider } from "@/theme/color-mode";
import { queryClient } from "@/lib/queryClient";
import { keys } from "@/lib/queryKeys";
import { setUnauthorizedHandler } from "@/services/api";
import { AuthGate } from "@/components/auth/AuthGate";
import { router } from "@/routes";

export function App() {
  // Sessão vencida no meio do uso: qualquer 401, de qualquer requisição, faz a
  // chave da sessão ser revalidada — e o `AuthGate` troca a aplicação pelo
  // login sozinho. O registro fica aqui, e não no cliente HTTP, porque é o que
  // mantém `services/api/client.ts` sem saber que TanStack Query existe.
  useEffect(() => {
    setUnauthorizedHandler(() =>
      queryClient.invalidateQueries({ queryKey: keys.auth.session() }),
    );
    return () => setUnauthorizedHandler(null);
  }, []);

  return (
    <ChakraProvider value={system}>
      <ColorModeProvider>
        <QueryClientProvider client={queryClient}>
          <AuthGate>
            <RouterProvider router={router} />
          </AuthGate>
        </QueryClientProvider>
      </ColorModeProvider>
    </ChakraProvider>
  );
}
