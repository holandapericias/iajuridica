import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "iajuridica",
  description: "Plataforma de memória profissional com IA para advogados",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="pt-BR">
      <body className="min-h-screen bg-white text-neutral-900 antialiased dark:bg-neutral-950 dark:text-neutral-50">
        {children}
      </body>
    </html>
  );
}
