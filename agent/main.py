"""
FastAPI Server for AI Shopping Assistant Agent

This file sets up a FastAPI server that hosts the AI Shopping Assistant agent
using CopilotKit and CrewAI integration. The server provides endpoints for
the shopping agent and health checks.

Main Components:
1. FastAPI application setup
2. CopilotKit remote endpoint configuration
3. CrewAI agent integration with shopping flow
4. Health check endpoint
5. Uvicorn server configuration with development features

The server is designed to handle shopping assistant requests through the
CopilotKit framework, enabling real-time product search and recommendations.
"""

# Step 1: Import required dependencies
from fastapi import FastAPI  # FastAPI framework for building the API server
import uvicorn  # ASGI server for running FastAPI applications

# Step 2: Import CopilotKit components for agent integration
from copilotkit.integrations.fastapi import add_fastapi_endpoint  # FastAPI integration
from copilotkit import CopilotKitRemoteEndpoint  # Remote endpoint for agent hosting
from copilotkit.crewai.crewai_agent import CrewAIAgent  # CrewAI agent wrapper

# Step 3: Import system dependencies
import os  # Operating system interface for environment variables

# Step 4: Import the shopping assistant flow
from shopping_assistant import ShoppingAgentFlow  # Custom shopping agent implementation

# Step 5: Initialize FastAPI application
app = FastAPI()


# Step 6: Configure CopilotKit Remote Endpoint with Shopping Agent
# This creates a remote endpoint that hosts the shopping assistant agent
sdk = CopilotKitRemoteEndpoint(
    agents=[
        # Step 7: Create CrewAI agent wrapper for the shopping flow
        CrewAIAgent(
            name="shopping_agent_crewai",  # Unique identifier for the agent
            description="A shopping agent that can help you find the best products for your needs by searching various retailers",  # Agent description for CopilotKit
            flow=ShoppingAgentFlow()  # The actual shopping assistant workflow implementation
        )
    ]
)

# Step 8: Add CopilotKit endpoint to FastAPI application
# This mounts the CopilotKit SDK at the "/copilotkit" path
add_fastapi_endpoint(app, sdk, "/copilotkit")


# Step 9: Define health check endpoint
@app.get("/health")
def health():
    """
    Health check endpoint for monitoring server status.
    
    This endpoint is used by load balancers, monitoring systems,
    and deployment tools to verify that the server is running
    and ready to accept requests.
    
    Returns:
        dict: Status message indicating server health
    """
    return {"status": "ok"}


# Step 10: Main server configuration and startup function
def main():
    """
    Configure and run the uvicorn server with development-friendly settings.
    
    This function sets up the server with:
    - Dynamic port configuration from environment variables
    - Hot reload for development
    - Extended timeout settings for long-running operations
    - Custom reload directories for CopilotKit SDK development
    
    The server is configured to handle the shopping assistant's
    potentially long-running operations (web scraping, LLM calls)
    with appropriate timeout settings.
    """
    # Step 11: Get server port from environment variable with fallback
    port = int(os.getenv("PORT", "8000"))  # Default to port 8000 if PORT not set
    
    # Step 12: Start uvicorn server with comprehensive configuration
    uvicorn.run(
        "main:app",  # Application module and instance
        host="0.0.0.0",  # Listen on all network interfaces
        port=port,  # Use configured port
        reload=True,  # Enable hot reload for development
        timeout_keep_alive=900,  # 15 minutes = 900 seconds (for long operations)
        timeout_graceful_shutdown=900,  # 15 minutes graceful shutdown
        reload_dirs=(
            # Step 13: Configure reload directories for development
            ["."] +  # Current directory (always included)
            (["../../../sdk-python/copilotkit"]  # CopilotKit SDK directory if exists
             if os.path.exists("../../../sdk-python/copilotkit")
             else []  # Empty list if SDK directory doesn't exist
             )
        )
    )

    
# Step 14: Entry point for running the server
if __name__ == "__main__":
    # This ensures the server only starts when the script is run directly
    # (not when imported as a module)
    main()