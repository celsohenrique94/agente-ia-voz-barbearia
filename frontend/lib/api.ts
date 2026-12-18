export type Servico = {
  id: number;
  tipo_servico: string;
  preco_centavos: number;
  duracao_minutos: number;
};

export type RespostaDoAgente =
  | { falhou: false; conversa_id: string; resposta: string }
  | { falhou: true; aviso: string };

export const ATENDIMENTO_INDISPONIVEL = "O atendimento ainda não está disponível.";

export async function buscarServicos(): Promise<Servico[]> {
  const resposta = await fetch("/api/tarefas/servicos");
  if (!resposta.ok) throw new Error(`Falha ao buscar serviços: ${resposta.status}`);
  const dados: { Servicos: Servico[] } = await resposta.json();
  return dados.Servicos;
}

// conversaId é null na primeira mensagem: quem cria o código da conversa é o backend
export async function enviarMensagem(mensagem: string, conversaId: string | null): Promise<RespostaDoAgente> {
  try {
    const resposta = await fetch("/api/agente/mensagem", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conversa_id: conversaId, mensagem }),
    });

    // Enquanto a rota do agente não existir no FastAPI, ele responde 404
    if (resposta.status === 404) return { falhou: true, aviso: ATENDIMENTO_INDISPONIVEL };
    if (!resposta.ok) throw new Error(`Falha no agente: ${resposta.status}`);

    const dados: { conversa_id: string; resposta: string } = await resposta.json();
    return { falhou: false, ...dados };
  } catch {
    return { falhou: true, aviso: "Não foi possível falar com a barbearia. Tente de novo em instantes." };
  }
}
