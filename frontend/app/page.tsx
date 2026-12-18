"use client";

import { useEffect, useState } from "react";
import { Chat } from "@/componentes/Chat";
import { ListaServicos } from "@/componentes/ListaServicos";
import { buscarServicos, type Servico } from "@/lib/api";

export default function Inicio() {
  const [servicos, definirServicos] = useState<Servico[]>([]);
  const [carregando, definirCarregando] = useState(true);
  const [falhouAoCarregar, definirFalhouAoCarregar] = useState(false);

  useEffect(() => {
    buscarServicos()
      .then(definirServicos)
      .catch(() => definirFalhouAoCarregar(true))
      .finally(() => definirCarregando(false));
  }, []);

  return (
    <main className="relative min-h-dvh parede-azulejo-branco">
      <div aria-hidden="true" className="absolute inset-x-0 top-0 h-56 parede-azulejo border-b-8 border-carvalho md:h-72" />

      <div className="relative mx-auto px-4 py-5 md:px-8 md:py-8 lg:w-[85%] lg:px-0">
        <h1 className="text-2xl font-semibold tracking-tight text-letra md:text-3xl">Barbearia</h1>

        <div className="grid items-start gap-5 mt-4 md:grid-cols-[20rem_1fr] md:gap-8 md:mt-6 lg:grid-cols-[22rem_1fr]">
          <section
            aria-labelledby="titulo-servicos"
            className="px-4 py-3.5 feltro border-[6px] border-carvalho rounded-lg shadow-[0_14px_28px_-14px_rgb(0_0_0/0.5)] md:px-5 md:py-4 lg:px-6 lg:py-5"
          >
            <h2 id="titulo-servicos" className="text-lg font-semibold text-letra lg:text-xl">
              Serviços
            </h2>
            {carregando && <p className="mt-3 text-letra/80">Carregando serviços…</p>}
            {falhouAoCarregar && (
              <p role="alert" className="mt-3 text-letra">
                Não foi possível carregar os serviços. Atualize a página para tentar de novo.
              </p>
            )}
            {!carregando && !falhouAoCarregar && servicos.length === 0 && (
              <p className="mt-3 text-letra/80">Nenhum serviço disponível no momento.</p>
            )}
            {servicos.length > 0 && <ListaServicos servicos={servicos} />}
          </section>

          <Chat />
        </div>
      </div>
    </main>
  );
}
