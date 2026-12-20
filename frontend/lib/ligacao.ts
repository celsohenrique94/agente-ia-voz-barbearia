import { FALHA_DE_CONEXAO } from "@/lib/api";

export type TextoDaLigacao = { tipo: "cliente" | "agente" | "acao"; texto: string };
type AvisoDaLigacao = TextoDaLigacao | { tipo: "interrompido" } | { tipo: "erro"; texto: string };

type Acontecimentos = {
  aoAbrir: () => void;
  aoReceberTexto: (texto: TextoDaLigacao) => void;
  aoEncerrar: (aviso: string | null) => void;
};

const AMOSTRAS_DO_AGENTE = 24_000;
const MICROFONE_BLOQUEADO = "Libere o microfone no navegador para falar, ou escreva sua mensagem.";

// Começa a ligação e devolve a função que desliga
export function ligar({ aoAbrir, aoReceberTexto, aoEncerrar }: Acontecimentos): () => void {
  const som = new AudioContext();
  const tocando = new Set<AudioBufferSourceNode>();
  let fimDaFila = 0;
  let microfone: MediaStream | null = null;
  let conexao: WebSocket | null = null;
  let encerrada = false;

  function encerrar(aviso: string | null) {
    if (encerrada) return;
    encerrada = true;
    conexao?.close();
    microfone?.getTracks().forEach((faixa) => faixa.stop());
    void som.close();
    aoEncerrar(aviso);
  }

  // Os pedaços chegam mais rápido do que tocam: cada um começa quando o anterior termina
  function tocar(dados: ArrayBuffer) {
    const amostras = new Int16Array(dados);
    const trecho = som.createBuffer(1, amostras.length, AMOSTRAS_DO_AGENTE);
    trecho.getChannelData(0).set(Float32Array.from(amostras, (amostra) => amostra / 32768));

    const fonte = som.createBufferSource();
    fonte.buffer = trecho;
    fonte.connect(som.destination);
    fonte.onended = () => tocando.delete(fonte);
    tocando.add(fonte);

    const inicio = Math.max(som.currentTime, fimDaFila);
    fonte.start(inicio);
    fimDaFila = inicio + trecho.duration;
  }

  function calar() {
    tocando.forEach((fonte) => fonte.stop());
    tocando.clear();
    fimDaFila = 0;
  }

  function receber(dados: string | ArrayBuffer) {
    if (dados instanceof ArrayBuffer) return tocar(dados);

    const aviso: AvisoDaLigacao = JSON.parse(dados);
    if (aviso.tipo === "interrompido") calar();
    else if (aviso.tipo === "erro") encerrar(aviso.texto);
    else aoReceberTexto(aviso);
  }

  async function conectar() {
    let faixasDoMicrofone: MediaStream;
    try {
      // Sem o cancelamento de eco, o agente ouviria a própria voz pela caixa de som e se interromperia
      faixasDoMicrofone = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch {
      return encerrar(MICROFONE_BLOQUEADO);
    }

    // O cliente pode ter desligado enquanto o navegador pedia a permissão
    if (encerrada) return faixasDoMicrofone.getTracks().forEach((faixa) => faixa.stop());
    microfone = faixasDoMicrofone;

    await som.audioWorklet.addModule("/microfone.js");
    if (encerrada) return;

    const protocolo = location.protocol === "https:" ? "wss:" : "ws:";
    const ligacao = new WebSocket(`${protocolo}//${location.host}/api/agente/voz`);
    conexao = ligacao;
    ligacao.binaryType = "arraybuffer";
    ligacao.onmessage = ({ data }) => {
      if (!encerrada) receber(data);
    };
    ligacao.onclose = () => encerrar(FALHA_DE_CONEXAO);
    ligacao.onopen = () => {
      if (encerrada) return;
      const captura = new AudioWorkletNode(som, "microfone");
      captura.port.onmessage = ({ data }) => ligacao.send(data);
      som.createMediaStreamSource(faixasDoMicrofone).connect(captura);
      // A captura não produz som, mas alguns navegadores só processam o que está ligado à saída
      captura.connect(som.destination);
      aoAbrir();
    };
  }

  conectar().catch(() => encerrar(FALHA_DE_CONEXAO));
  return () => encerrar(null);
}
