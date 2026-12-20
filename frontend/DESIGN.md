# Design: Quadro de letras

Guia visual da página da barbearia. A identidade vem da própria barbearia: parede de azulejo, um quadro de feltro com os preços e uma divisa de madeira. O acabamento é calmo, como o de um bom aplicativo: uma fonte só, pouca coisa na tela e nenhum elemento gritando.

## Regras principais

- **Uma ação só:** conversar com o agente, por voz ou por texto. Não há formulários; quem coleta e confirma os dados é o agente.
- **Tudo em uma tela** no computador e nos celulares comuns.
- **A identidade está nos materiais** (azulejo, feltro, madeira), não em letras grandes nem em cores fortes.

## Cores

Ficam em `app/design-tokens.css` e viram classes do Tailwind (`bg-azulejo`, `text-feltro`...). Não use cores soltas no código.

| Token | Valor | Onde usar |
|---|---|---|
| `azulejo` | #3d6b5e | Parede de cima, balões do cliente, botão Falar e contorno de foco. |
| `azulejo-escuro` | #2f5449 | Botões ao passar o mouse. |
| `azulejo-branco` | #f6f7f4 | Parede de baixo, balões do agente e fundo do campo de texto. |
| `rejunte` | #dde3df | Linhas da parede branca, divisões do chat e botão desativado. |
| `feltro` | #2a2a28 | Fundo do quadro, texto principal e botões Enviar e Desligar. |
| `letra` | #f4f4f0 | Texto sobre azulejo e feltro. |
| `carvalho` | #a7865a | Moldura do quadro e divisa entre as paredes. Só isso. |
| `grafite-suave` | #5b5f5c | Textos de apoio e texto de exemplo do campo. |
| `erro` | #b3261e | Avisos de falha no chat. |

## Fonte

**Instrument Sans** em tudo, carregada em `app/layout.tsx` e ligada em `app/globals.css`.

- Pesos 400 (texto), 500 (serviços, preços e botões) e 600 (títulos).
- Sem caixa alta e sem letras espaçadas.
- Tamanhos discretos: nome em 24px (30px no computador), títulos em 18px (20px no quadro, no computador), serviços em 16px (18px no computador), texto em 16px e apoio em 14px.
- Preços com `tabular-nums`, para os números alinharem.

## Fundos e materiais

Utilitários em `app/globals.css`:

- `parede-azulejo` e `parede-azulejo-branco`: rejunte a cada 56px.
- `feltro`: grafite com ranhuras horizontais a cada 8px.

## Estrutura da página

```
┌──────────── parede-azulejo ─────────────┐
│ Barbearia                               │
│ ┌ quadro ───────┐  ┌ chat ────────────┐ │
│ │ Corte  R$ 50  │  │ conversa         │ │
╞═│ ...           │══│                  │═╡ ← carvalho 8px
│ └───────────────┘  │ [campo] [Falar]  │ │
│  parede-azulejo-   └──────────────────┘ │
│  branco                                 │
└─────────────────────────────────────────┘
```

- No computador, quadro e chat juntos ocupam 85% da largura da tela: quadro com 352px e chat com o restante. No tablet, o quadro tem 320px.
- Os balões têm no máximo 576px, para as linhas não ficarem longas demais em telas grandes.
- No celular, o quadro fica em cima e o chat embaixo.

## Componentes

**Quadro de serviços** (`componentes/ListaServicos.tsx`): uma linha por serviço, com nome, duração apagada e preço à direita. Moldura `carvalho` de 6px, cantos `rounded-lg`.

**Chat** (`componentes/Chat.tsx`)
- Painel branco, cantos `rounded-2xl`, sombra suave. A conversa rola dentro dele.
- Cliente à direita em `azulejo`; agente à esquerda em `azulejo-branco`.
- Campo e botões com 40px a 48px de altura, totalmente arredondados.
- Botão Falar sempre visível e com texto, porque a voz é a forma principal de uso. Durante a ligação ele vira Desligar, em `feltro`, e o campo de texto fica desativado.
- Avisos de falha centralizados na conversa, em `erro`.

## Não faça

- Não traga de volta formulários ou várias seções para preencher.
- Não use `carvalho` em textos ou botões: é material de moldura e divisa.
- Não acrescente animações de entrada.
