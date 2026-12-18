const NOMES_DOS_SERVICOS: Record<string, string> = {
  corte: "Corte",
  barba: "Barba",
  penteado: "Penteado",
  coloracao: "Coloração",
};

export function nomeDoServico(tipo: string): string {
  return NOMES_DOS_SERVICOS[tipo] ?? tipo.charAt(0).toUpperCase() + tipo.slice(1);
}

export function formatarPreco(centavos: number): string {
  return (centavos / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}
