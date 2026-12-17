import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ChakraProvider } from "@chakra-ui/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { system } from "@/theme";
import { BRAND } from "@/lib/brand";
import type { AuthSession } from "@/types/api";
import { AuthGate } from "./AuthGate";

// O teste troca a camada de serviço, que é a fronteira onde a rede entra. O que
// roda é o portão de verdade, com o TanStack Query no meio.
const getSession = vi.fn();
const login = vi.fn();

vi.mock("@/services/api", async () => {
  const actual = await vi.importActual<typeof import("@/services/api")>("@/services/api");
  return {
    ...actual,
    authService: {
      getSession: () => getSession(),
      login: (credentials: unknown) => login(credentials),
      logout: vi.fn(),
    },
  };
});

const session = (overrides: Partial<AuthSession> = {}): AuthSession => ({
  authenticated: true,
  username: "porto",
  expires_at: "2026-09-02T07:00:00Z",
  ...overrides,
});

function renderGate() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ChakraProvider value={system}>
        <AuthGate>
          <div>painel secreto do voo</div>
        </AuthGate>
      </ChakraProvider>
    </QueryClientProvider>,
  );
}

describe("AuthGate", () => {
  beforeEach(() => vi.clearAllMocks());

  it("sem sessão, mostra o login e NADA da aplicação", async () => {
    getSession.mockResolvedValue(session({ authenticated: false, username: null }));
    renderGate();

    expect(await screen.findByRole("button", { name: "Entrar" })).toBeInTheDocument();
    // O ponto inteiro do portão: o conteúdo não fica montado atrás.
    expect(screen.queryByText("painel secreto do voo")).not.toBeInTheDocument();
  });

  it("com sessão, a aplicação aparece e o login some", async () => {
    getSession.mockResolvedValue(session());
    renderGate();

    expect(await screen.findByText("painel secreto do voo")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Entrar" })).not.toBeInTheDocument();
  });

  it("enquanto o servidor não respondeu, não mostra nem um nem outro", () => {
    // Uma promessa que nunca resolve: mostrar o login neste intervalo faria a
    // tela piscar a cada recarga de quem já está autenticado.
    getSession.mockReturnValue(new Promise(() => {}));
    renderGate();

    expect(screen.queryByRole("button", { name: "Entrar" })).not.toBeInTheDocument();
    expect(screen.queryByText("painel secreto do voo")).not.toBeInTheDocument();
  });

  it("com o backend fora do ar, fecha para o lado seguro", async () => {
    getSession.mockRejectedValue(new Error("sem rede"));
    renderGate();

    expect(await screen.findByRole("button", { name: "Entrar" })).toBeInTheDocument();
    expect(screen.queryByText("painel secreto do voo")).not.toBeInTheDocument();
  });

  it("entrar com as credenciais certas abre a aplicação", async () => {
    getSession.mockResolvedValue(session({ authenticated: false, username: null }));
    login.mockImplementation(async () => {
      getSession.mockResolvedValue(session());
      return session();
    });
    renderGate();

    fireEvent.change(await screen.findByLabelText("Usuário"), { target: { value: "porto" } });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "31415926" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByText("painel secreto do voo")).toBeInTheDocument();
    expect(login).toHaveBeenCalledWith({ username: "porto", password: "31415926" });
  });
});

describe("LoginPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getSession.mockResolvedValue(session({ authenticated: false, username: null }));
  });

  it("mostra o erro do servidor sem inventar detalhe técnico", async () => {
    const { ApiError } = await import("@/services/api");
    login.mockRejectedValue(
      new ApiError({ code: "INVALID_CREDENTIALS", message: "Usuário ou senha inválidos." }, 401),
    );
    renderGate();

    fireEvent.change(await screen.findByLabelText("Usuário"), { target: { value: "x" } });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "y" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Usuário ou senha inválidos.");
  });

  it("bloqueado por tentativas, a mensagem diz quanto falta", async () => {
    const { ApiError } = await import("@/services/api");
    login.mockRejectedValue(
      new ApiError(
        {
          code: "TOO_MANY_ATTEMPTS",
          message: "Tentativas demais deste endereço. Tente de novo em 15 min.",
        },
        429,
      ),
    );
    renderGate();

    fireEvent.change(await screen.findByLabelText("Usuário"), { target: { value: "x" } });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "y" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("15 min");
  });

  it("o botão só habilita com os dois campos preenchidos", async () => {
    renderGate();

    const entrar = await screen.findByRole("button", { name: "Entrar" });
    expect(entrar).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Usuário"), { target: { value: "porto" } });
    expect(entrar).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "31415926" } });
    await waitFor(() => expect(entrar).toBeEnabled());
  });

  it("a senha nunca aparece em texto na tela", async () => {
    renderGate();

    const senha = await screen.findByLabelText("Senha");
    expect(senha).toHaveAttribute("type", "password");
  });
});

describe("LoginPage — marca e fundo", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getSession.mockResolvedValue(session({ authenticated: false, username: null }));
  });

  afterEach(() => {
    // jsdom não tem matchMedia; o teste de movimento reduzido instala um.
    delete (window as { matchMedia?: unknown }).matchMedia;
  });

  it("mostra a marca e o vídeo de fundo, escondido de leitor de tela", async () => {
    const { container } = renderGate();

    expect(await screen.findByRole("heading", { name: BRAND.name })).toBeInTheDocument();
    expect(screen.getByText(BRAND.tagline)).toBeInTheDocument();

    const video = container.querySelector("video");
    expect(video).not.toBeNull();
    expect(video).toHaveAttribute("aria-hidden", "true");
    expect(video).toHaveAttribute("autoplay");
    expect(video).toHaveAttribute("loop");
    expect(video).toHaveAttribute("poster", "/media/login-bg-poster.jpg");
    expect(video?.muted).toBe(true);
    // WebM antes do MP4: o navegador fica com o primeiro que souber tocar.
    const sources = Array.from(video?.querySelectorAll("source") ?? []).map((s) =>
      s.getAttribute("type"),
    );
    expect(sources).toEqual(["video/webm", "video/mp4"]);
  });

  it("com movimento reduzido, fica só o poster — nenhum vídeo é montado", async () => {
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      writable: true,
      value: (query: string) => ({
        matches: query === "(prefers-reduced-motion: reduce)",
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }),
    });
    const { container } = renderGate();

    expect(await screen.findByRole("button", { name: "Entrar" })).toBeInTheDocument();
    expect(container.querySelector("video")).toBeNull();
    expect(screen.queryByRole("button", { name: /vídeo de fundo/ })).not.toBeInTheDocument();
  });
});
