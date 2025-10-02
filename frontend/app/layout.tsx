/**
 * Root Layout Component for the AI Shopping Agent
 *
 * This is the main layout component for the Next.js application.
 * It sets up the CopilotKit provider and global styles for the entire app.
 */

import type { Metadata } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import "./globals.css";
import "@copilotkit/react-ui/styles.css";
import { CopilotKit } from "@copilotkit/react-core";

// Metadata configuration for the application
export const metadata: Metadata = {
  title: "Shopping Assistant",
  description: "Powered by LangGraph and CopilotKit",
  generator: "v0.app",
};

/**
 * Root Layout Component
 *
 * This component wraps the entire application and provides:
 * - CopilotKit context for AI-powered features
 * - Global font configuration
 * - Base HTML structure
 */
export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <head>
        {/* Custom font configuration using Geist fonts */}
        <style>{`
html {
  font-family: ${GeistSans.style.fontFamily};
  --font-sans: ${GeistSans.variable};
  --font-mono: ${GeistMono.variable};
}
        `}</style>
      </head>
      <body>
        {/* CopilotKit Provider - enables AI chat and agent functionality */}
        <CopilotKit
          runtimeUrl="/api/copilotkit" // Points to our CopilotKit API route
          showDevConsole={false} // Hide development console in production
          agent="shopping_agent_crewai" // Specify which backend agent to use
        >
          {children}
        </CopilotKit>
      </body>
    </html>
  );
}
