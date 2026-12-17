/**
 * A porta de entrada. Dois campos, um botão, a marca.
 *
 * Nada mais aparece aqui de propósito: nome de versão, estado do stream ou
 * contagem de datasets seriam informação sobre a instalação entregue a quem
 * ainda não entrou. A tela diz o que é e pede as credenciais.
 *
 * O erro é o que o servidor mandou, sem tradução nem detalhe técnico — e ele
 * nunca distingue usuário inexistente de senha errada. Quando o endereço está
 * bloqueado por tentativas, a própria mensagem traz quanto falta.
 *
 * Atrás do card passa um voo real de inspeção (`LoginBackdrop`). É fundo, não
 * conteúdo: o card tem vidro opaco o bastante para ser lido sobre qualquer
 * quadro, e sem o vídeo a tela continua inteira.
 */
import { useState } from "react";
import { Box, Button, Flex, Input, Text } from "@chakra-ui/react";
import { TriangleAlert } from "lucide-react";
import { useLogin } from "@/hooks/useAuth";
import { ApiError } from "@/services/api";
import { BRAND } from "@/lib/brand";
import { BrandMark } from "@/components/ui/BrandMark";
import { LoginBackdrop } from "./LoginBackdrop";

export function LoginPage() {
  const login = useLogin();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!username || !password || login.isPending) return;
    login.mutate({ username, password });
  };

  return (
    <Box position="relative" minH="100dvh" bg="ink.950">
      <LoginBackdrop />

      <Flex
        position="relative"
        zIndex={1}
        minH="100dvh"
        direction="column"
        align="center"
        justify="center"
        gap={5}
        px={4}
        // Embaixo sobra lugar para o botão de pausar o vídeo, fixo no canto.
        pt={10}
        pb={16}
      >
        <Box
          as="form"
          onSubmit={submit}
          w="100%"
          maxW="400px"
          bg="bg.glass"
          backdropFilter="blur(16px) saturate(140%)"
          rounded="card"
          shadow="glass"
          borderWidth="1px"
          borderColor="border.glass"
          px={{ base: 6, sm: 8 }}
          py={8}
        >
          <BrandMark size="md" asHeading mb={7} />

          <Text textStyle="label" mb={1.5}>
            Usuário
          </Text>
          <Input
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
            autoFocus
            mb={4}
            bg="bg.surface"
            aria-label="Usuário"
          />

          <Text textStyle="label" mb={1.5}>
            Senha
          </Text>
          <Input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            mb={5}
            bg="bg.surface"
            aria-label="Senha"
          />

          {login.isError && <LoginError error={login.error} />}

          <Button
            type="submit"
            width="100%"
            colorPalette="teal"
            loading={login.isPending}
            disabled={!username || !password}
          >
            Entrar
          </Button>
        </Box>

        {/* Texto direto sobre o vídeo: branco pleno sobre a película de 60%
            ou mais — com transparência, um quadro claro o derrubaria abaixo
            de 4,5:1. */}
        <Text
          color="white"
          fontSize="xs"
          fontWeight="500"
          textAlign="center"
          maxW="400px"
          textShadow="onMedia"
        >
          {BRAND.description}
        </Text>
      </Flex>
    </Box>
  );
}

function LoginError({ error }: { error: unknown }) {
  const message =
    error instanceof ApiError ? error.message : "Não foi possível falar com o servidor.";

  return (
    <Flex
      align="flex-start"
      gap={2}
      mb={5}
      px={3}
      py={2.5}
      rounded="card"
      borderWidth="1px"
      borderColor="signal.down"
      bg="bg.subtle"
      role="alert"
    >
      <Box color="signal.down" mt="2px" flexShrink={0}>
        <TriangleAlert size={14} />
      </Box>
      <Text fontSize="xs">{message}</Text>
    </Flex>
  );
}
