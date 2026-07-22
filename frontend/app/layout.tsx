import type { Metadata } from "next";
import "../styles/globals.css";

import AuthGuard from "@/components/AuthGuard";

export const metadata: Metadata = {
  title: "Identifi Document Agent Demo",
  description:
    "A live, interactive demo of a multi-agent loan-origination workflow — LangGraph, CrewAI, MCP, and A2A.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <AuthGuard>{children}</AuthGuard>
      </body>
    </html>
  );
}
