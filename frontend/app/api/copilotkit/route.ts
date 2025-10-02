/**
 * CopilotKit API Route for Next.js App Router
 *
 * This file sets up the CopilotKit runtime endpoint for the AI Shopping Agent frontend.
 * It handles POST requests to integrate with the CopilotKit service.
 */

import {
  CopilotRuntime,
  copilotRuntimeNextJSAppRouterEndpoint,
  OpenAIAdapter,
} from "@copilotkit/runtime";
import { NextRequest } from "next/server";

// Create an OpenAI adapter for the CopilotKit service
const serviceAdapter = new OpenAIAdapter();

// Initialize the CopilotRuntime with remote endpoints
// This connects to the shopping assistant backend
const runtime = new CopilotRuntime({
  remoteEndpoints: [
    {
      url:
        process.env.NEXT_PUBLIC_SHOPPING_AGENT_URL ||
        "http://localhost:8000/copilotkit",
    },
  ],
});

// POST handler for the CopilotKit API endpoint
// This function processes incoming requests and delegates to the CopilotKit runtime
export const POST = async (req: NextRequest) => {
  const { handleRequest } = copilotRuntimeNextJSAppRouterEndpoint({
    runtime,
    serviceAdapter,
    endpoint: "/api/copilotkit",
  });

  return handleRequest(req);
};
