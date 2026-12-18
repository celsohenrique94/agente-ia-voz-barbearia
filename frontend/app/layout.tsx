import type { Metadata } from "next";
import { Instrument_Sans } from "next/font/google";
import "./globals.css";

const fonteTexto = Instrument_Sans({ subsets: ["latin"], variable: "--fonte-texto" });

export const metadata: Metadata = {
  title: "Barbearia | Agendamento",
  description: "Veja os serviços e agende seu horário por voz ou por texto.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="pt-BR" className={fonteTexto.variable}>
      <body className="min-h-screen font-sans text-base text-feltro antialiased bg-azulejo-branco">{children}</body>
    </html>
  );
}
