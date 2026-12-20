"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { enviarMensagem } from "@/lib/api";
import { ligar, type TextoDaLigacao } from "@/lib/ligacao";

type Fala = { autor: "cliente" | "agente"; texto: string; completa?: boolean };

const classeBalao = {
  cliente: "self-end text-letra bg-azulejo",
  agente: "self-start bg-azulejo-branco",
};

// Na ligação, o texto chega em pedaços: os do mesmo autor continuam no mesmo balão
function juntarTexto(falas: Fala[], { tipo, texto }: TextoDaLigacao): Fala[] {
  // A confirmação com o código vem inteira e fica em um balão só dela
  if (tipo === "acao") return [...falas, { autor: "agente", texto, completa: true }];

  const ultima = falas.at(-1);
  if (ultima?.autor === tipo && !ultima.completa) {
    return [...falas.slice(0, -1), { ...ultima, texto: ultima.texto + texto }];
  }
  return [...falas, { autor: tipo, texto: texto.trimStart() }];
}

export function Chat() {
  const [falas, definirFalas] = useState<Fala[]>([]);
  const [texto, definirTexto] = useState("");
  const [conversaId, definirConversaId] = useState<string | null>(null);
  const [aguardando, definirAguardando] = useState(false);
  const [aviso, definirAviso] = useState<string | null>(null);
  const [ligacao, definirLigacao] = useState<"desligada" | "ligando" | "aberta">("desligada");
  const desligar = useRef<(() => void) | null>(null);
  const historico = useRef<HTMLDivElement>(null);
  const emLigacao = ligacao !== "desligada";

  useEffect(() => {
    if (historico.current) historico.current.scrollTop = historico.current.scrollHeight;
  }, [falas, aguardando, aviso, ligacao]);

  // Sair da página com a ligação aberta deixaria o microfone ligado
  useEffect(() => () => desligar.current?.(), []);

  function falar() {
    definirAviso(null);
    definirLigacao("ligando");
    // O que já está no chat não continua na fala da ligação
    definirFalas((anteriores) => anteriores.map((fala) => ({ ...fala, completa: true })));
    desligar.current = ligar({
      aoAbrir: () => definirLigacao("aberta"),
      aoReceberTexto: (recebido) => definirFalas((anteriores) => juntarTexto(anteriores, recebido)),
      aoEncerrar: (avisoDaLigacao) => {
        definirLigacao("desligada");
        definirAviso(avisoDaLigacao);
      },
    });
  }

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const mensagem = texto.trim();
    if (!mensagem || aguardando || emLigacao) return;

    definirFalas((anteriores) => [...anteriores, { autor: "cliente", texto: mensagem }]);
    definirTexto("");
    definirAviso(null);
    definirAguardando(true);

    const retorno = await enviarMensagem(mensagem, conversaId);
    definirAguardando(false);

    if (retorno.falhou) {
      definirAviso(retorno.aviso);
      return;
    }
    definirConversaId(retorno.conversa_id);
    definirFalas((anteriores) => [...anteriores, { autor: "agente", texto: retorno.resposta }]);
  }

  return (
    <section
      aria-labelledby="titulo-chat"
      className="flex flex-col min-w-0 h-[28rem] bg-white border border-rejunte rounded-2xl shadow-[0_16px_40px_-20px_rgb(0_0_0/0.35)] md:h-[min(36rem,calc(100dvh-10rem))] md:min-h-96"
    >
      <header className="px-5 py-4 border-b border-rejunte">
        <h2 id="titulo-chat" className="text-lg font-semibold">
          Agende seu horário
        </h2>
        <p className="text-sm text-grafite-suave">Fale ou escreva o serviço, o dia e a hora.</p>
      </header>

      <div
        ref={historico}
        role="log"
        aria-label="Conversa"
        tabIndex={0}
        className="flex flex-1 flex-col gap-2 px-5 py-4 overflow-y-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-azulejo"
      >
        {falas.map((fala, posicao) => (
          <p
            key={posicao}
            className={`max-w-[min(85%,36rem)] px-4 py-2.5 whitespace-pre-wrap wrap-anywhere rounded-2xl ${classeBalao[fala.autor]}`}
          >
            {fala.texto}
          </p>
        ))}
        {aguardando && <p className="text-sm text-grafite-suave motion-safe:animate-pulse">Digitando…</p>}
        {emLigacao && (
          <p className="text-sm text-grafite-suave">{ligacao === "ligando" ? "Ligando…" : "Pode falar, estou ouvindo."}</p>
        )}
        {aviso && (
          <p role="alert" className="py-1 text-sm text-center text-erro">
            {aviso}
          </p>
        )}
      </div>

      <form onSubmit={enviar} className="flex items-center gap-2 p-3 border-t border-rejunte">
        <div className="flex flex-1 items-center min-w-0 h-12 pl-4 pr-1 bg-azulejo-branco border border-grafite-suave/60 rounded-full focus-within:outline-2 focus-within:outline-azulejo">
          <input
            aria-label="Mensagem"
            value={texto}
            onChange={(evento) => definirTexto(evento.target.value)}
            placeholder="Corte amanhã, 15h"
            autoComplete="off"
            disabled={emLigacao}
            className="flex-1 min-w-0 h-full text-ellipsis placeholder:text-grafite-suave focus:outline-none disabled:cursor-not-allowed"
          />
          <button
            type="submit"
            aria-label="Enviar"
            disabled={!texto.trim() || aguardando || emLigacao}
            className="grid place-items-center size-10 text-letra bg-feltro rounded-full cursor-pointer transition-colors hover:bg-azulejo-escuro focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-azulejo disabled:text-grafite-suave disabled:bg-rejunte disabled:cursor-not-allowed"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="size-5">
              <path d="M12 19V5M6 11l6-6 6 6" />
            </svg>
          </button>
        </div>
        {emLigacao ? (
          <button
            type="button"
            onClick={() => desligar.current?.()}
            className="flex items-center gap-2 h-12 px-4 font-medium text-letra bg-feltro rounded-full cursor-pointer transition-colors hover:bg-azulejo-escuro focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-azulejo"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="currentColor" className="size-5">
              <rect x="6" y="6" width="12" height="12" rx="2" />
            </svg>
            Desligar
          </button>
        ) : (
          <button
            type="button"
            onClick={falar}
            disabled={aguardando}
            className="flex items-center gap-2 h-12 px-4 font-medium text-letra bg-azulejo rounded-full cursor-pointer transition-colors hover:bg-azulejo-escuro focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-azulejo disabled:text-grafite-suave disabled:bg-rejunte disabled:cursor-not-allowed"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="size-5">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
            </svg>
            Falar
          </button>
        )}
      </form>
    </section>
  );
}
