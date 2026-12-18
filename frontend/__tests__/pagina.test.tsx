import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi, type Mock } from "vitest";
import Inicio from "../app/page";

const SERVICOS = [
  { id: 7, tipo_servico: "corte", preco_centavos: 5000, duracao_minutos: 30 },
  { id: 9, tipo_servico: "coloracao", preco_centavos: 12050, duracao_minutos: 90 },
];

let fetchFalso: Mock;

beforeEach(() => {
  fetchFalso = vi.fn();
  vi.stubGlobal("fetch", fetchFalso);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function respostaJson(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });
}

async function abrirPaginaComServicos() {
  fetchFalso.mockResolvedValueOnce(respostaJson({ Servicos: SERVICOS }));
  render(<Inicio />);
  await screen.findByRole("list", { name: "Serviços" });
}

function corpoEnviado(chamada: number) {
  const [caminho, opcoes] = fetchFalso.mock.calls[chamada];
  return { caminho, metodo: opcoes.method, corpo: JSON.parse(opcoes.body) };
}

async function escrever(mensagem: string) {
  await userEvent.type(screen.getByLabelText("Mensagem"), `${mensagem}{Enter}`);
}

function conversa() {
  return within(screen.getByRole("log", { name: "Conversa" }));
}

test("mostra cada serviço com nome, duração e preço em reais", async () => {
  await abrirPaginaComServicos();
  const lista = screen.getByRole("list", { name: "Serviços" });

  expect(within(lista).getByText("Corte")).toBeDefined();
  expect(within(lista).getByText("30 min")).toBeDefined();
  expect(within(lista).getByText(/R\$\s50,00/)).toBeDefined();
  expect(within(lista).getByText("Coloração")).toBeDefined();
  expect(within(lista).getByText("90 min")).toBeDefined();
  expect(within(lista).getByText(/R\$\s120,50/)).toBeDefined();
  expect(fetchFalso).toHaveBeenCalledWith("/api/tarefas/servicos");
});

test("avisa quando não consegue carregar os serviços", async () => {
  fetchFalso.mockRejectedValueOnce(new TypeError("Failed to fetch"));
  render(<Inicio />);

  expect((await screen.findByRole("alert")).textContent).toContain("Não foi possível carregar os serviços");
});

test("mostra a resposta do agente e mantém o código da conversa na mensagem seguinte", async () => {
  await abrirPaginaComServicos();
  fetchFalso.mockResolvedValueOnce(respostaJson({ conversa_id: "a1b2", resposta: "Para qual dia?" }));
  fetchFalso.mockResolvedValueOnce(respostaJson({ conversa_id: "a1b2", resposta: "Posso confirmar?" }));

  await escrever("Quero um corte");
  await conversa().findByText("Para qual dia?");
  await escrever("Amanhã às 15h");
  await conversa().findByText("Posso confirmar?");

  expect(corpoEnviado(1)).toEqual({
    caminho: "/api/agente/mensagem",
    metodo: "POST",
    corpo: { conversa_id: null, mensagem: "Quero um corte" },
  });
  expect(corpoEnviado(2).corpo).toEqual({ conversa_id: "a1b2", mensagem: "Amanhã às 15h" });
  expect(conversa().getByText("Quero um corte")).toBeDefined();
  expect(screen.getByLabelText("Mensagem")).toHaveProperty("value", "");
});

test("enquanto espera a resposta, indica que o agente digita e não envia outra mensagem", async () => {
  await abrirPaginaComServicos();
  let responder: (resposta: Response) => void = () => {};
  fetchFalso.mockReturnValueOnce(new Promise<Response>((resolver) => (responder = resolver)));

  await escrever("Quero um corte");
  expect(conversa().getByText("Digitando…")).toBeDefined();
  await escrever("Alô?");
  expect(fetchFalso).toHaveBeenCalledTimes(2);

  responder(respostaJson({ conversa_id: "a1b2", resposta: "Para qual dia?" }));
  await conversa().findByText("Para qual dia?");
  expect(conversa().queryByText("Digitando…")).toBeNull();
  expect(screen.getByLabelText("Mensagem")).toHaveProperty("value", "Alô?");
});

test("não envia mensagem só com espaços", async () => {
  await abrirPaginaComServicos();

  await escrever("   ");

  expect(fetchFalso).toHaveBeenCalledTimes(1);
});

test("avisa que o atendimento não está disponível enquanto a rota do agente não existe", async () => {
  await abrirPaginaComServicos();
  fetchFalso.mockResolvedValueOnce(respostaJson({ detail: "Not Found" }, 404));

  await escrever("Quero um corte");

  expect((await screen.findByRole("alert")).textContent).toBe("O atendimento ainda não está disponível.");
});

test.each([
  ["a API não responde", () => Promise.reject(new TypeError("Failed to fetch"))],
  ["a API quebra", () => Promise.resolve(new Response("Internal Server Error", { status: 500 }))],
])("avisa a falha de conexão quando %s", async (_caso, resposta) => {
  await abrirPaginaComServicos();
  fetchFalso.mockImplementationOnce(resposta);

  await escrever("Quero um corte");

  expect((await screen.findByRole("alert")).textContent).toContain("Não foi possível falar com a barbearia");
});

test("o botão Falar avisa que o atendimento ainda não está disponível", async () => {
  await abrirPaginaComServicos();

  await userEvent.click(screen.getByRole("button", { name: "Falar" }));

  expect(screen.getByRole("alert").textContent).toBe("O atendimento ainda não está disponível.");
  expect(fetchFalso).toHaveBeenCalledTimes(1);
});
