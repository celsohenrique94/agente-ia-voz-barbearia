import { afterEach, expect, test, vi } from "vitest";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
});

async function converter(amostrasPorSegundo: number, gerar: (segundo: number) => number) {
  const pedacos: Int16Array[] = [];
  let Microfone: new () => { process: (entradas: Float32Array[][]) => boolean };
  vi.stubGlobal("sampleRate", amostrasPorSegundo);
  vi.stubGlobal(
    "AudioWorkletProcessor",
    class {
      port = { postMessage: (som: ArrayBuffer) => pedacos.push(new Int16Array(som)) };
    },
  );
  vi.stubGlobal("registerProcessor", (_nome: string, classe: typeof Microfone) => (Microfone = classe));
  // @ts-expect-error: é um arquivo do navegador, sem tipos
  await import("../public/microfone.js");

  const microfone = new Microfone!();
  // O navegador entrega o som de 128 em 128 amostras
  for (let inicio = 0; inicio < amostrasPorSegundo; inicio += 128) {
    const quantidade = Math.min(128, amostrasPorSegundo - inicio);
    microfone.process([[Float32Array.from({ length: quantidade }, (_, i) => gerar((inicio + i) / amostrasPorSegundo))]]);
  }
  return pedacos;
}

test.each([48_000, 44_100, 16_000])("um segundo a %i amostras vira um segundo no formato do Gemini, no mesmo tom", async (amostrasPorSegundo) => {
  const pedacos = await converter(amostrasPorSegundo, (segundo) => Math.sin(2 * Math.PI * 200 * segundo) / 2);

  expect(pedacos.length).toBeGreaterThanOrEqual(9);
  expect(pedacos.every((pedaco) => pedaco.length === 1600)).toBe(true);

  // Um tom de 200 Hz cruza o zero 40 vezes em cada décimo de segundo
  const cruzamentos = pedacos[4].filter((amostra, i, todas) => i > 0 && amostra < 0 !== todas[i - 1] < 0).length;
  expect(Math.abs(cruzamentos - 40)).toBeLessThanOrEqual(1);
  expect(Math.max(...pedacos[4])).toBeGreaterThan(16_000);
});

test("som alto demais é limitado em vez de virar ruído", async () => {
  const [pedaco] = await converter(16_000, () => 1.5);

  expect(new Set(pedaco)).toEqual(new Set([32767]));
});
