import type { Servico } from "@/lib/api";
import { formatarPreco, nomeDoServico } from "@/lib/formatacao";

export function ListaServicos({ servicos }: { servicos: Servico[] }) {
  return (
    <ul aria-labelledby="titulo-servicos" className="flex flex-col gap-2.5 mt-3 lg:gap-3.5 lg:mt-4 lg:text-lg">
      {servicos.map((servico) => (
        <li key={servico.id} className="flex items-baseline gap-2.5 text-letra">
          <span className="font-medium">{nomeDoServico(servico.tipo_servico)}</span>
          <span className="text-sm text-letra/70">{servico.duracao_minutos} min</span>
          <span className="ml-auto font-medium tabular-nums">{formatarPreco(servico.preco_centavos)}</span>
        </li>
      ))}
    </ul>
  );
}
