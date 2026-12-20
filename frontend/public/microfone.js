// Roda na parte de som do navegador, fora da página: converte o microfone para o formato que o Gemini recebe,
// PCM de 16 bits com 16.000 amostras por segundo, em pedaços de 100 milésimos de segundo
const AMOSTRAS_POR_SEGUNDO = 16000;
const AMOSTRAS_POR_PEDACO = 1600;

class Microfone extends AudioWorkletProcessor {
  // sampleRate é do navegador: quantas amostras por segundo o computador usa, em geral 44.100 ou 48.000
  entradasPorAmostra = sampleRate / AMOSTRAS_POR_SEGUNDO;
  entradasRecebidas = 0;
  soma = 0;
  quantidade = 0;
  pedaco = new Int16Array(AMOSTRAS_POR_PEDACO);
  preenchidas = 0;

  process([entrada]) {
    for (const valor of entrada[0] ?? []) {
      this.soma += valor;
      this.quantidade += 1;
      this.entradasRecebidas += 1;
      if (this.entradasRecebidas < this.entradasPorAmostra) continue;

      // Guarda a sobra: 44.100 não é múltiplo de 16.000, e sem isso a voz sairia em outra velocidade
      this.entradasRecebidas -= this.entradasPorAmostra;
      this.guardar(this.soma / this.quantidade);
      this.soma = 0;
      this.quantidade = 0;
    }
    return true;
  }

  guardar(amostra) {
    this.pedaco[this.preenchidas] = Math.max(-1, Math.min(1, amostra)) * 32767;
    this.preenchidas += 1;
    if (this.preenchidas < AMOSTRAS_POR_PEDACO) return;

    this.port.postMessage(this.pedaco.buffer, [this.pedaco.buffer]);
    this.pedaco = new Int16Array(AMOSTRAS_POR_PEDACO);
    this.preenchidas = 0;
  }
}

registerProcessor("microfone", Microfone);
