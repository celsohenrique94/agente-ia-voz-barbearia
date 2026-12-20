import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi, type Mock } from "vitest";
import { Chat } from "@/componentes/Chat";

let pedirMicrofone: Mock;
let pararMicrofone: Mock;
let fontes: { inicio?: number; parada: boolean; onended?: () => void }[];
let conexoes: WebSocketFalso[];
let capturas: { port: { onmessage?: (evento: { data: ArrayBuffer }) => void } }[];
let sonsFechados: number;

class WebSocketFalso {
  onopen?: () => void;
  onclose?: () => void;
  onmessage?: (evento: { data: string | ArrayBuffer }) => void;
  enviados: ArrayBuffer[] = [];
  fechada = false;

  constructor(public endereco: string) {
    conexoes.push(this);
  }
  send(som: ArrayBuffer) {
    this.enviados.push(som);
  }
  close() {
    this.fechada = true;
  }
}

class AudioContextFalso {
  currentTime = 10;
  destination = {};
  audioWorklet = { addModule: vi.fn().mockResolvedValue(undefined) };
  createMediaStreamSource = () => ({ connect: vi.fn() });
  createBuffer = (_canais: number, quantidade: number, porSegundo: number) => ({
    duration: quantidade / porSegundo,
    getChannelData: () => new Float32Array(quantidade),
  });
  createBufferSource() {
    const fonte = {
      parada: false,
      inicio: undefined as number | undefined,
      connect: vi.fn(),
      start: (inicio: number) => void (fonte.inicio = inicio),
      stop: () => void (fonte.parada = true),
    };
    fontes.push(fonte);
    return fonte;
  }
  close() {
    sonsFechados += 1;
    return Promise.resolve();
  }
}

class CapturaFalsa {
  port = {};
  connect = vi.fn();
  constructor() {
    capturas.push(this);
  }
}

beforeEach(() => {
  fontes = [];
  conexoes = [];
  capturas = [];
  sonsFechados = 0;
  pararMicrofone = vi.fn();
  pedirMicrofone = vi.fn().mockResolvedValue({ getTracks: () => [{ stop: pararMicrofone }] });
  vi.stubGlobal("WebSocket", WebSocketFalso);
  vi.stubGlobal("AudioContext", AudioContextFalso);
  vi.stubGlobal("AudioWorkletNode", CapturaFalsa);
  vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia: pedirMicrofone } });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

async function abrirLigacao() {
  const tela = render(<Chat />);
  await userEvent.click(screen.getByRole("button", { name: "Falar" }));
  expect(screen.getByText("Ligando…")).toBeDefined();
  await waitFor(() => expect(conexoes).toHaveLength(1));
  act(() => conexoes[0].onopen?.());
  return { ...tela, conexao: conexoes[0] };
}

function receber(conexao: WebSocketFalso, ...dados: (object | ArrayBuffer)[]) {
  act(() => {
    for (const dado of dados) conexao.onmessage?.({ data: dado instanceof ArrayBuffer ? dado : JSON.stringify(dado) });
  });
}

function baloes() {
  const conversa = screen.getByRole("log", { name: "Conversa" });
  return [...conversa.querySelectorAll("p")].map((balao) => balao.textContent);
}

function esperarLigacaoEncerrada(conexao: WebSocketFalso) {
  expect(conexao.fechada).toBe(true);
  expect(pararMicrofone).toHaveBeenCalledTimes(1);
  expect(sonsFechados).toBe(1);
}

test("durante a ligação manda o som do microfone e bloqueia a escrita", async () => {
  const { conexao } = await abrirLigacao();

  expect(conexao.endereco).toBe(`ws://${location.host}/api/agente/voz`);
  expect(screen.getByText("Pode falar, estou ouvindo.")).toBeDefined();
  expect(screen.getByLabelText("Mensagem")).toHaveProperty("disabled", true);
  expect(screen.queryByRole("button", { name: "Falar" })).toBeNull();

  const som = new ArrayBuffer(4);
  capturas[0].port.onmessage?.({ data: som });
  expect(conexao.enviados).toEqual([som]);
});

test("junta os pedaços de fala em um balão por vez e separa o código", async () => {
  const { conexao } = await abrirLigacao();

  receber(
    conexao,
    { tipo: "cliente", texto: " Quero" },
    { tipo: "cliente", texto: " um corte" },
    { tipo: "agente", texto: "Certo" },
    { tipo: "agente", texto: ", um momento." },
    { tipo: "acao", texto: "Agendado. Seu código de cancelamento é 459239." },
    { tipo: "agente", texto: "Pronto!" },
  );

  expect(baloes()).toEqual([
    "Quero um corte",
    "Certo, um momento.",
    "Agendado. Seu código de cancelamento é 459239.",
    "Pronto!",
    "Pode falar, estou ouvindo.",
  ]);
});

test("toca um pedaço depois do outro e cala na hora da interrupção", async () => {
  const { conexao } = await abrirLigacao();
  const meioSegundo = new Int16Array(12_000).buffer;

  receber(conexao, meioSegundo, meioSegundo);
  expect(fontes.map((fonte) => fonte.inicio)).toEqual([10, 10.5]);

  receber(conexao, { tipo: "interrompido" }, meioSegundo);
  expect(fontes.map((fonte) => fonte.parada)).toEqual([true, true, false]);
  expect(fontes[2].inicio).toBe(10);
});

test("Desligar encerra tudo e libera a escrita sem mostrar erro", async () => {
  const { conexao } = await abrirLigacao();

  await userEvent.click(screen.getByRole("button", { name: "Desligar" }));
  act(() => conexao.onclose?.());

  esperarLigacaoEncerrada(conexao);
  expect(screen.getByRole("button", { name: "Falar" })).toBeDefined();
  expect(screen.getByLabelText("Mensagem")).toHaveProperty("disabled", false);
  expect(screen.queryByRole("alert")).toBeNull();
});

test.each([
  ["o agente avisa que caiu", (conexao: WebSocketFalso) => conexao.onmessage?.({ data: '{"tipo":"erro","texto":"Indisponível."}' }), "Indisponível."],
  ["a conexão cai sem aviso", (conexao: WebSocketFalso) => conexao.onclose?.(), "Não foi possível falar com a barbearia"],
])("quando %s, mostra o motivo e encerra", async (_caso, cair, aviso) => {
  const { conexao } = await abrirLigacao();

  act(() => cair(conexao));

  esperarLigacaoEncerrada(conexao);
  expect(screen.getByRole("alert").textContent).toContain(aviso);
  expect(screen.getByRole("button", { name: "Falar" })).toBeDefined();
});

test("microfone bloqueado orienta o cliente e não abre a ligação", async () => {
  pedirMicrofone.mockRejectedValue(new DOMException("negado", "NotAllowedError"));
  render(<Chat />);

  await userEvent.click(screen.getByRole("button", { name: "Falar" }));

  expect((await screen.findByRole("alert")).textContent).toBe("Libere o microfone no navegador para falar, ou escreva sua mensagem.");
  expect(conexoes).toHaveLength(0);
});

test("desligar antes de liberar o microfone não o deixa ligado", async () => {
  let liberar: (microfone: object) => void = () => {};
  pedirMicrofone.mockReturnValue(new Promise((resolver) => (liberar = resolver)));
  render(<Chat />);

  await userEvent.click(screen.getByRole("button", { name: "Falar" }));
  await userEvent.click(screen.getByRole("button", { name: "Desligar" }));
  liberar({ getTracks: () => [{ stop: pararMicrofone }] });

  await waitFor(() => expect(pararMicrofone).toHaveBeenCalledTimes(1));
  expect(conexoes).toHaveLength(0);
});

test("sair da página desliga a ligação", async () => {
  const { conexao, unmount } = await abrirLigacao();

  unmount();

  esperarLigacaoEncerrada(conexao);
});

test("o que foi escrito antes não se mistura com a ligação", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ conversa_id: "a1", resposta: "Para qual dia?" })));
  render(<Chat />);
  await userEvent.type(screen.getByLabelText("Mensagem"), "Oi{Enter}");
  await within(screen.getByRole("log")).findByText("Para qual dia?");

  await userEvent.click(screen.getByRole("button", { name: "Falar" }));
  await waitFor(() => expect(conexoes).toHaveLength(1));
  receber(conexoes[0], { tipo: "agente", texto: "Olá!" });

  expect(baloes().slice(0, 3)).toEqual(["Oi", "Para qual dia?", "Olá!"]);
});
