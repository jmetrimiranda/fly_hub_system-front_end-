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
 */
import { useState } from "react";
import { Box, Button, Flex, Input, Text } from "@chakra-ui/react";
import { Plane, TriangleAlert } from "lucide-react";
import { useLogin } from "@/hooks/useAuth";
import { ApiError } from "@/services/api";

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
    <Flex minH="100dvh" align="center" justify="center" bg="bg.canvas" px={6}>
      <Box
        as="form"
        onSubmit={submit}
        w="100%"
        maxW="380px"
        bg="bg.surface"
        rounded="card"
        shadow="card"
        borderWidth="1px"
        borderColor="border.subtle"
        px={7}
        py={8}
      >
        <Flex align="center" gap={3} mb={7}>
          <Flex
            align="center"
            justify="center"
            w="40px"
            h="40px"
            rounded="control"
            bg="accent.solid"
            color="white"
            flexShrink={0}
          >
            <Plane size={20} />
          </Flex>
          <Box>
            <Text fontWeight="800" letterSpacing="-0.02em" lineHeight="1.1" fontSize="lg">
              FlyHub
            </Text>
            <Text textStyle="label" fontSize="10px">
              Inspeções
            </Text>
          </Box>
        </Flex>

        <Text textStyle="label" mb={1.5}>
          Usuário
        </Text>
        <Input
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          autoComplete="username"
          autoFocus
          mb={4}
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
    </Flex>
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
