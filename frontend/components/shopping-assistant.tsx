"use client";

/**
 * AI Shopping Assistant powered by CopilotKit
 *
 * This component demonstrates a comprehensive implementation of CopilotKit's features
 * for building AI-powered applications with agent integration:
 *
 * 🤖 AGENT INTEGRATION (useCoAgent):
 * - Connects to a CrewAI agent for product search and analysis
 * - Maintains bidirectional state synchronization between UI and agent
 * - Enables real-time agent execution with state updates
 *
 * 💬 CHAT FUNCTIONALITY (useCopilotChat):
 * - Manages conversation history and message threading
 * - Provides loading states and message management
 * - Supports multiple conversation sessions
 *
 * 🎨 GENERATIVE UI (useCoAgentStateRender):
 * - Renders dynamic UI components based on agent state
 * - Shows real-time progress and tool execution logs
 * - Creates responsive visual feedback during agent operations
 *
 * 🛠️ FRONTEND ACTIONS (useCopilotAction):
 * - Defines tools that the AI can call to interact with the frontend
 * - Implements Human-in-the-Loop (HITL) workflows
 * - Enables AI to manipulate UI state (wishlist, product management)
 *
 * 💡 SMART SUGGESTIONS (useCopilotChatSuggestions):
 * - Generates contextual chat suggestions for users
 * - Helps users discover capabilities and features
 * - Provides intelligent conversation starters
 *
 * 🔄 REAL-TIME STATE MANAGEMENT:
 * - Synchronizes agent state with UI components
 * - Maintains conversation persistence across sessions
 * - Handles complex state updates and user interactions
 */

import { useEffect, useState } from "react";
import { Sidebar } from "@/components/sidebar";
import { Canvas } from "@/components/canvas";
import { WishlistView } from "@/components/wishlist-view";
import { ReportView } from "@/components/report-view";
// CopilotKit imports for AI-powered functionality
import {
  useCoAgent, // Hook for managing agent state and execution
  useCoAgentStateRender, // Hook for rendering agent state in chat UI
  useCopilotAction, // Hook for defining actions that the AI can call
  useCopilotChat, // Hook for managing chat messages and state
  useCopilotContext, // Hook for accessing global CopilotKit context
  useCopilotMessagesContext, // Hook for managing chat messages at a lower level
} from "@copilotkit/react-core";
import DialogBox from "./tool-response";
import { useCopilotChatSuggestions } from "@copilotkit/react-ui"; // Hook for generating chat suggestions
import { ToolLog, ToolLogs } from "./tool-logs";
import {
  TextMessage,
  ActionExecutionMessage,
  ResultMessage,
  AgentStateMessage,
  Role,
  Message,
} from "@copilotkit/runtime-client-gql";

const mockProducts = [
  {
    id: "1",
    name: 'Apple MacBook Pro 14"',
    price: "$1,999",
    image: "/placeholder.svg?height=200&width=200&text=MacBook+Pro",
    pros: [
      "M3 Pro chip performance",
      "Excellent Liquid Retina display",
      "18-hour battery life",
      "Premium build quality",
    ],
    cons: ["Expensive price point", "Limited port selection", "No touchscreen"],
    source: "Apple Store",
    rating: 4.8,
    reviews: 1247,
    specs: {
      processor: "Apple M3 Pro",
      ram: "18GB Unified Memory",
      storage: "512GB SSD",
      display: '14.2" Liquid Retina XDR',
      battery: "Up to 18 hours",
      weight: "3.5 lbs",
      ports: "3x Thunderbolt 4, HDMI, SD card",
      os: "macOS Sonoma",
    },
  },
  {
    id: "2",
    name: "Dell XPS 13 Plus",
    price: "$1,299",
    image: "/placeholder.svg?height=200&width=200&text=Dell+XPS+13",
    pros: [
      "Sleek modern design",
      "Good performance for price",
      "4K display option",
      "Compact form factor",
    ],
    cons: [
      "Average 10-hour battery",
      "Unique keyboard layout",
      "Limited upgradeability",
    ],
    source: "Dell.com",
    rating: 4.5,
    reviews: 892,
    specs: {
      processor: "Intel Core i7-1360P",
      ram: "16GB LPDDR5",
      storage: "512GB SSD",
      display: '13.4" 4K+ Touch',
      battery: "Up to 10 hours",
      weight: "2.73 lbs",
      ports: "2x Thunderbolt 4",
      os: "Windows 11",
    },
  },
  {
    id: "3",
    name: "Lenovo ThinkPad X1 Carbon",
    price: "$1,599",
    image: "/placeholder.svg?height=200&width=200&text=ThinkPad+X1",
    pros: [
      "Military-grade durability",
      "Excellent keyboard",
      "Business security features",
      "15-hour battery life",
    ],
    cons: [
      "Higher price than competitors",
      "Average display quality",
      "Conservative design",
    ],
    source: "Lenovo.com",
    rating: 4.6,
    reviews: 634,
    specs: {
      processor: "Intel Core i7-1365U",
      ram: "16GB LPDDR5",
      storage: "1TB SSD",
      display: '14" WUXGA IPS',
      battery: "Up to 15 hours",
      weight: "2.48 lbs",
      ports: "2x Thunderbolt 4, 2x USB-A, HDMI",
      os: "Windows 11 Pro",
    },
  },
];

const mockSuggestions = [
  "Find laptops under $1500",
  "Compare gaming headphones",
  "Show wireless earbuds with ANC",
  "Best smartphones for photography",
  "Budget 4K monitors under $400",
];

interface ChatSession {
  id: number;
  name: string;
  timestamp: Date;
  messageCount: number;
  lastActivity: Date;
}

const initialConvo = [
  {
    conversationId: 1,
    messages: [],
    chatName: "Conversation 1",
    state: {
      products: [],
      favorites:
        typeof window !== "undefined" && window.localStorage.getItem("wishlist")
          ? JSON.parse(window.localStorage.getItem("wishlist") || "[]")
          : [],
      wishlist:
        typeof window !== "undefined" && window.localStorage.getItem("wishlist")
          ? JSON.parse(window.localStorage.getItem("wishlist") || "[]")
          : [],
      buffer_products: [],
      logs: [] as ToolLog[],
      report: null,
      show_results: false,
      canvas_logs: {
        title: "",
        subtitle: "",
      },
    },
  },
];

export function ShoppingAssistant() {
  const [query, setQuery] = useState("");
  const [isSearching, setIsSearching] = useState(false);

  // useCopilotContext: Provides access to global CopilotKit context and configuration
  // setThreadId allows setting a unique identifier for the conversation thread
  const { setThreadId } = useCopilotContext();

  const [isChatCreated, setIsChatCreated] = useState(false);
  const [conversationHistory, setConversationHistory] = useState<any>(
    typeof window !== "undefined" &&
      window.localStorage.getItem("conversationHistory")
      ? (() => {
          let stored = JSON.parse(
            window.localStorage.getItem("conversationHistory") || "[]"
          );
          console.log(stored, "storedstoredstored");

          let fullMessages: any[] = [];
          for (const conversation of stored) {
            let finalMessages = [];
            for (const message of conversation?.messages) {
              if (message?.type === "TextMessage") {
                finalMessages.push(
                  new TextMessage({
                    role: message?.role === "user" ? Role.User : Role.Assistant,
                    content: message?.content,
                  })
                );
              } else if (message?.type === "ActionExecutionMessage") {
                finalMessages.push(
                  new ActionExecutionMessage({
                    name: message?.name,
                    arguments: message?.arguments,
                  })
                );
              } else if (message?.type === "ResultMessage") {
                finalMessages.push(
                  new ResultMessage({
                    actionExecutionId: message?.actionExecutionId,
                    actionName: message?.actionName,
                    result: message?.result,
                  })
                );
              } else if (message?.type === "AgentStateMessage") {
                finalMessages.push(
                  new AgentStateMessage({
                    agentName: message?.agentName,
                    state: message?.state,
                  })
                );
              }
            }
            fullMessages.push(finalMessages);
          }
          stored.forEach((conversation: any, index: number) => {
            conversation.messages = fullMessages[index];
          });
          console.log("storedprocessed", stored);

          return stored;
        })()
      : initialConvo
  );

  // useCopilotChat: Manages chat messages, loading states, and chat operations
  // - visibleMessages: Array of messages visible to the user
  // - isLoading: Boolean indicating if the AI is currently processing
  // - reset: Function to clear all messages and reset chat state
  const { visibleMessages, isLoading, reset } = useCopilotChat();

  const [currentChatId, setCurrentChatId] = useState<number>(
    conversationHistory.length > 0 ? conversationHistory[0]?.conversationId : 1
  );
  const [chatSessions, setChatSessions] = useState<ChatSession[]>([
    {
      id: 1,
      name: "New Chat",
      timestamp: new Date(),
      messageCount: 0,
      lastActivity: new Date(),
    },
  ]);
  // const [products, setProducts] = useState<any>(mockProducts)

  /*
   * 🌊 STREAMING AGENT STATE MANAGEMENT
   *
   * useCoAgent: Core hook for bidirectional agent communication and real-time state streaming
   *
   * 🔄 STREAMING MECHANISM:
   * The agent (shopping_agent_crewai) runs in the backend and can emit intermediate state
   * updates using copilotkit_emit_state(). These updates are automatically streamed to
   * the frontend through WebSocket connections and reflected in the state object below.
   *
   * 📡 HOW STREAMING WORKS:
   * 1. Agent starts execution when run() is called
   * 2. During execution, agent calls copilotkit_emit_state() with partial results
   * 3. Frontend receives these updates via WebSocket in real-time
   * 4. useCoAgent automatically updates the state object, triggering re-renders
   * 5. Canvas component receives new state and updates UI immediately
   *
   * 🎯 STREAMED STATE PROPERTIES:
   * - products: Product search results that populate as agent finds them
   * - canvas_logs: Real-time progress messages from agent execution steps
   * - logs: Tool execution logs showing what the agent is currently doing
   * - show_results: Flag that updates when agent has presentable results
   * - buffer_products: Additional products queued for display
   *
   * 💡 PREDICTIVE STATE BENEFITS:
   * - Users see immediate feedback during long-running operations
   * - No need to wait for full completion before showing progress
   * - Enhanced UX with real-time visual indicators
   * - Ability to stream partial results as they become available
   *
   * 📋 CONFIGURATION OPTIONS:
   * - name: Unique identifier for the agent (must match backend agent name)
   * - initialState: Starting state object that defines the structure
   * - state: Reactive state object that updates automatically
   * - setState: Function to update state from frontend
   * - run: Function to trigger agent execution with current state
   * - start: Alternative function to begin agent operations
   *
   * 🔗 BIDIRECTIONAL COMMUNICATION:
   * - Frontend → Agent: setState() pushes updates to agent state
   * - Agent → Frontend: copilotkit_emit_state() streams updates to UI
   * - Real-time sync: State changes are immediately reflected in both directions
   * - Persistent state: Agent state persists across LangGraph node transitions
   */
  const { state, setState, start, run } = useCoAgent({
    name: "shopping_agent_crewai",
    initialState:
      conversationHistory.length > 0
        ? {
            ...conversationHistory[0]?.state,
            show_results:
              conversationHistory[0]?.state?.products?.length > 0
                ? true
                : false,
          }
        : {
            products: [], // Streams in as agent finds products
            favorites:
              typeof window !== "undefined" &&
              window.localStorage.getItem("wishlist")
                ? JSON.parse(window.localStorage.getItem("wishlist") || "[]")
                : [],
            wishlist:
              typeof window !== "undefined" &&
              window.localStorage.getItem("wishlist")
                ? JSON.parse(window.localStorage.getItem("wishlist") || "[]")
                : [],
            buffer_products: [], // Additional products for pagination
            logs: [] as ToolLog[], // Real-time tool execution logs
            report: null, // Analysis report that streams in
            show_results: false, // Updates when results are ready
            canvas_logs: {
              // Real-time progress messages for Canvas
              title: "",
              subtitle: "",
            },
          },
  });

  // useCopilotMessagesContext: Low-level access to chat messages
  // Provides direct control over the messages array for custom message handling
  const { messages, setMessages } = useCopilotMessagesContext();
  // useEffect(() => {
  //   // debugger
  //   console.log(conversationHistory[0], "conversationHistory");
  //   // console.log(JSON.parse(window.localStorage.getItem("conversationHistory") || "[]")[0]?.messages, "conversationHistory");
  //   // setState(conversationHistory[0]?.state)
  //   // setCurrentChatId(conversationHistory[0]?.conversationId)
  //   // setMessages([new TextMessage({
  //   //   role: Role.User,
  //   //   content: "Hello, how are you?",
  //   // })])
  //   if ((conversationHistory[0]?.messages?.length > 0 && conversationHistory[conversationHistory.length - 1]?.messages?.length > 0)) {
  //     console.log("Setting message here");

  //     setMessages(conversationHistory[0]?.messages)
  //   }

  //   // setMessages(JSON.parse(window.localStorage.getItem("conversationHistory") || "[]")[0]?.messages)
  // }, [conversationHistory])

  useEffect(() => {
    debugger;
    let index = conversationHistory.findIndex(
      (conversation: any) => conversation.conversationId === currentChatId
    );
    if (index != -1) {
      let modifiedConversation = conversationHistory;
      modifiedConversation[index].messages = messages;
      modifiedConversation[index].state = state;
      setConversationHistory(modifiedConversation);
    }
  }, [messages, currentChatId]);

  useEffect(() => {
    console.log(conversationHistory, "conversationHistory");
    if (
      conversationHistory[0]?.messages?.length > 0 &&
      conversationHistory[conversationHistory.length - 1]?.messages?.length > 0
    ) {
      console.log("Setting message here");

      setMessages(conversationHistory[0]?.messages);
    }
    if (typeof window === "undefined") return;

    const handleBeforeUnload = () => {
      if (window.localStorage.getItem("conversationHistory") == "[]") {
        window.localStorage.setItem(
          "conversationHistory",
          JSON.stringify(initialConvo)
        );
        return;
      }
      window.localStorage.setItem(
        "conversationHistory",
        JSON.stringify(conversationHistory)
      );
      // window.localStorage.setItem("wishlist", JSON.stringify(state?.favorites));
    };

    // Runs when user closes tab or refreshes
    window.addEventListener("beforeunload", handleBeforeUnload);
    if (isChatCreated) {
      window.location.reload();
    }
    // Cleanup
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [conversationHistory]);

  // const [wishlist, setWishlist] = useState(window.localStorage.getItem("wishlist") ? JSON.parse(window.localStorage.getItem("wishlist") || "[]") : [])

  const [currentView, setCurrentView] = useState<
    "products" | "wishlist" | "report"
  >("products");

  // Chat management functions
  const generateChatName = (firstMessage: string) => {
    const words = firstMessage.split(" ").slice(0, 4).join(" ");
    return words.length > 30 ? words.substring(0, 30) + "..." : words;
  };

  const handleCreateNewChat = (from = "not-del") => {
    debugger;
    const newChatId =
      from != "del"
        ? Math.max(...conversationHistory.map((c: any) => c.conversationId)) + 1
        : 1;
    const newChat = {
      conversationId: newChatId,
      chatName: "Conversation " + newChatId,
      messages: [],
      state: {
        products: [],
        favorites: [] as string[],
        wishlist:
          typeof window !== "undefined" &&
          window.localStorage.getItem("wishlist")
            ? JSON.parse(window.localStorage.getItem("wishlist") || "[]")
            : [],
        buffer_products: [],
        logs: [] as ToolLog[],
        report: null,
        show_results: false,
        canvas_logs: {
          title: "",
          subtitle: "",
        },
      },
    };
    setIsChatCreated(true);
    setConversationHistory([newChat, ...conversationHistory]);
    setCurrentChatId(newChatId);

    // Reset current state
    setState({
      products: [],
      favorites:
        typeof window !== "undefined" && window.localStorage.getItem("wishlist")
          ? JSON.parse(window.localStorage.getItem("wishlist") || "[]")
          : [],
      wishlist:
        typeof window !== "undefined" && window.localStorage.getItem("wishlist")
          ? JSON.parse(window.localStorage.getItem("wishlist") || "[]")
          : [],
      buffer_products: [],
      logs: [] as ToolLog[],
      report: null,
      show_results: false,
      buffer_messages: [],
      canvas_logs: {
        title: "",
        subtitle: "",
      },
    });

    // Clear messages and query
    setMessages([]);
    setThreadId(newChatId.toString());
    setQuery("");
    setCurrentView("products");
  };

  const handleSwitchChat = (chatId: number) => {
    debugger;
    const conversationIndex = conversationHistory.findIndex(
      (conv: any) => conv.conversationId === chatId
    );
    if (conversationIndex !== -1) {
      const conversation = conversationHistory[conversationIndex];
      setCurrentChatId(chatId);
      setMessages(conversation.messages || []);
      // setFavorites(typeof window !== 'undefined' && window.localStorage.getItem("wishlist") ? JSON.parse(window.localStorage.getItem("wishlist") || "[]") : [])
      setState({
        ...conversation.state,
        show_results: conversation.state.products.length > 0 ? true : false,
        favorites:
          typeof window !== "undefined" &&
          window.localStorage.getItem("wishlist")
            ? JSON.parse(window.localStorage.getItem("wishlist") || "[]")
            : [],
      });
      setCurrentView("products");
    }
  };

  const handleRenameChat = (chatId: number, newName: string) => {
    setConversationHistory((prev: any) =>
      prev.map((chat: any) =>
        chat.conversationId === chatId ? { ...chat, chatName: newName } : chat
      )
    );
  };

  const handleDeleteChat = (chatId: number) => {
    debugger;
    // if (conversationHistory.length <= 1) return // Don't delete the last chat

    // setChatSessions(prev => prev.filter(chat => chat.id !== chatId))
    setConversationHistory((prev: any) =>
      prev.filter((conv: any) => conv.conversationId !== chatId)
    );

    // If we're deleting the current chat, switch to another one
    if (currentChatId === chatId) {
      const remainingChats = conversationHistory.filter(
        (chat: any) => chat.conversationId !== chatId
      );
      if (remainingChats.length > 0) {
        handleSwitchChat(remainingChats[0].conversationId);
      } else {
        if (typeof window !== "undefined") {
          window.localStorage.setItem(
            "conversationHistory",
            JSON.stringify([])
          );
          window.location.reload();
        }
      }
    }
  };

  const toggleWishlist = (productId: string) => {
    debugger;
    console.log("state?.favorites", state);

    if (state?.favorites.map((id: any) => id.id).includes(productId)) {
      setState({
        ...state,
        favorites: state?.favorites?.filter(
          (product: any) => product.id !== productId
        ),
        // wishlist: state?.wishlist?.filter((product: any) => product.id !== productId)
      });
      if (typeof window !== "undefined") {
        window.localStorage.setItem(
          "wishlist",
          JSON.stringify(
            state?.favorites?.filter((product: any) => product.id !== productId)
          )
        );
      }
      setConversationHistory((prev: any) =>
        prev.map((conversation: any) =>
          conversation.conversationId === currentChatId
            ? {
                ...conversation,
                state: {
                  ...conversation.state,
                  favorites: state?.favorites?.filter(
                    (product: any) => product.id !== productId
                  ),
                },
              }
            : conversation
        )
      );
    } else {
      setState({
        ...state,
        favorites: [
          ...state?.favorites,
          ...state?.products?.filter(
            (product: any) => product.id === productId
          ),
        ],
        // wishlist: [...state?.wishlist, ...state?.products?.filter((product: any) => product.id === productId)]
      });
      if (typeof window !== "undefined") {
        window.localStorage.setItem(
          "wishlist",
          JSON.stringify([
            ...state?.favorites,
            ...state?.products?.filter(
              (product: any) => product.id === productId
            ),
          ])
        );
      }
      setConversationHistory((prev: any) =>
        prev.map((conversation: any) =>
          conversation.conversationId === currentChatId
            ? {
                ...conversation,
                state: {
                  ...conversation.state,
                  favorites: [
                    ...state?.favorites,
                    ...state?.products?.filter(
                      (product: any) => product.id === productId
                    ),
                  ],
                },
              }
            : conversation
        )
      );
    }
  };

  const deleteProduct = (productId: string) => {
    const productToDelete = state?.products?.find(
      (p: any) => p.id === productId
    );
    if (!productToDelete) return;

    if (state?.buffer_products?.length > 0) {
      let a = state?.buffer_products.pop();
      setState({
        ...state,
        products: [
          ...state?.products?.filter((p: any) => p.id !== productId),
          ...(a ? [a] : []),
        ],
      });
    } else {
      setState({
        ...state,
        products: state?.products?.filter((p: any) => p.id !== productId),
      });
    }
  };

  // useEffect(() => {
  //   setWishlist(state?.products?.filter((product: any) => state?.favorites?.includes(product.id)))
  //   window.localStorage.setItem("wishlist", JSON.stringify(state?.products?.filter((product: any) => state?.favorites?.includes(product.id))))
  // }, [state?.products, state?.favorites])

  const goToReport = () => {
    setCurrentView("report");
  };

  const goToWishlist = () => {
    setCurrentView("wishlist");
  };

  const exitToProducts = () => {
    setCurrentView("products");
  };

  const handleSearch = async (searchQuery: string) => {
    setIsSearching(true);
    setQuery(searchQuery);

    // Set agent decisions based on search

    // Simulate API call
    setTimeout(() => {
      if (
        searchQuery.toLowerCase().includes("laptop") ||
        searchQuery.toLowerCase().includes("computer")
      ) {
        // setProducts(mockProducts)
      }
      setIsSearching(false);
    }, 2000);
  };

  const wishlistProducts = state?.products?.filter((product: any) =>
    state?.favorites?.includes(product.id)
  );

  /*
   * 🎨 GENERATIVE UI WITH AGENT STATE RENDERING
   *
   * useCoAgentStateRender: Renders dynamic UI components based on real-time agent state
   *
   * 🌟 WHAT IS GENERATIVE UI:
   * Generative UI creates dynamic, context-aware interface components that are generated
   * automatically based on agent state, tool executions, and real-time data. Unlike
   * static UI, these components adapt and respond to agent operations in real-time.
   *
   * 🔄 HOW IT WORKS:
   * 1. Agent state changes trigger the render function automatically
   * 2. Render function receives latest agent state as parameter
   * 3. Returns JSX/React component based on current state data
   * 4. Component appears in chat UI providing visual feedback
   * 5. Updates continuously as agent state evolves
   *
   * 🎯 USE CASES FOR GENERATIVE UI:
   * - Progress indicators during agent execution
   * - Real-time tool execution logs and status
   * - Dynamic data visualizations based on agent findings
   * - Interactive components that respond to agent state
   * - Custom feedback UI for long-running operations
   * - State-dependent charts, graphs, or data displays
   *
   * 📍 INTEGRATION WITH CHAT:
   * - Renders directly in the chat interface
   * - Appears alongside text messages from the agent
   * - Updates without full page refresh
   * - Provides rich visual context to conversations
   * - Enhances user understanding of agent operations
   *
   * 🛠️ CONFIGURATION:
   * - name: Must match the agent name for state synchronization
   * - render: Function that receives state and returns JSX component
   * - Automatically triggered on any agent state change
   * - Can access any property from the agent's state object
   *
   * 💡 BEST PRACTICES:
   * - Return null when no UI should be shown
   * - Use state conditionals to show relevant components
   * - Keep render function lightweight for performance
   * - Design components to handle partial/incomplete state
   */
  useCoAgentStateRender({
    name: "shopping_agent_crewai",
    render: (state1: any) => {
      // useEffect(() => {
      // console.log(state1, "state1")
      // }, [state1])

      return <ToolLogs logs={state1?.state?.logs || []} />;
    },
  });

  /*
   * 🛠️ FRONTEND ACTIONS - AI-TO-UI INTERACTION
   *
   * useCopilotAction: Defines tools/actions that the AI agent can call to interact with the frontend
   *
   * 🔗 BIDIRECTIONAL AI-UI BRIDGE:
   * Frontend Actions create a powerful bridge between AI agents and user interfaces,
   * allowing agents to directly manipulate, update, and interact with frontend components
   * and application state in real-time.
   *
   * 🎯 KEY CAPABILITIES:
   * - AI can call frontend functions directly (handler mode)
   * - AI can render custom UI components (render mode)
   * - AI can pause and wait for user input (renderAndWaitForResponse mode)
   * - AI can update application state, trigger animations, show notifications
   * - AI can create interactive workflows with human-in-the-loop patterns
   *
   * 📋 CONFIGURATION PARAMETERS:
   * - name: Unique identifier for the action (used by AI to call it)
   * - description: Clear description of what the action does (for AI understanding)
   * - parameters: Schema defining expected arguments with types and descriptions
   * - available: "local" (frontend only) | "remote" (agent only) | "both" (default)
   *
   * 🔧 EXECUTION MODES:
   *
   * 1️⃣ HANDLER MODE (Function Execution):
   * - handler: Function that executes when AI calls the action
   * - Receives arguments from AI as parameters
   * - Can perform any frontend operation (state updates, API calls, etc.)
   * - Returns result back to AI for continued processing
   * - Perfect for: State updates, triggering UI changes, data manipulation
   *
   * 2️⃣ RENDER MODE (UI Generation):
   * - render: Function that returns JSX component based on AI call
   * - Creates custom UI components dynamically
   * - Receives arguments, result, and status as parameters
   * - Appears in chat interface as generative UI
   * - Perfect for: Data visualization, custom feedback, progress indicators
   *
   * 3️⃣ HUMAN-IN-THE-LOOP MODE (Interactive Workflows):
   * - renderAndWaitForResponse: Pauses AI and waits for human input
   * - Renders interactive UI component with respond function
   * - User interactions send data back to AI via respond()
   * - AI continues processing after receiving human input
   * - Perfect for: Confirmations, data collection, user choices
   *
   * 🎨 GENERATIVE UI INTEGRATION:
   * - Frontend Actions can generate dynamic UI components
   * - UI adapts based on AI decisions and real-time data
   * - Components appear contextually in chat interface
   * - Enables rich, interactive conversational experiences
   *
   * 💡 BEST PRACTICES:
   * - Use clear, descriptive names and descriptions for AI understanding
   * - Define comprehensive parameter schemas with types and descriptions
   * - Handle edge cases and validation in handler functions
   * - Keep render functions lightweight and responsive
   * - Use human-in-the-loop for critical decisions or confirmations
   */
  useCopilotAction({
    name: "edit_product_canvas",
    description:
      "Ability to edit the products like moving it to wishlist or removing it from playlist or removing it from the product canvas",
    parameters: [
      {
        name: "remove_from_canvas",
        type: "object[]",
        description:
          "When user explicity ask to remove the product from the canvas, you need set values. Otherwise, set values as empty array",
        attributes: [
          {
            name: "product_id",
            type: "string",
            description: "The id of the product to be removed from the canvas",
          },
        ],
      },
      {
        name: "move_to_wishlist",
        type: "object[]",
        description:
          "When user explicity ask to move the product to wishlist, you need set values. Otherwise, set values as empty array",
        attributes: [
          {
            name: "product_id",
            type: "string",
            description: "The id of the product to be moved to wishlist",
          },
        ],
      },
      {
        name: "remove_from_wishlist",
        type: "object[]",
        description:
          "When user explicity ask to remove the product from wishlist, you need set values. Otherwise, set values as empty array",
        attributes: [
          {
            name: "product_id",
            type: "string",
            description: "The id of the product to be removed from wishlist",
          },
        ],
      },
    ],
    // handler: Function that executes when the AI calls this action
    // The handler receives the arguments passed by the AI and can perform
    // frontend operations like updating state, making API calls, etc.
    handler: (args) => {
      console.log(args, "argsargsargsargs");
      debugger;
      if (args?.move_to_wishlist?.length > 0) {
        setState({
          ...state,
          favorites: [
            ...state?.favorites,
            ...state?.products?.filter((product: any) =>
              args?.move_to_wishlist
                ?.map((product: any) => product?.product_id)
                ?.includes(product?.id)
            ),
          ],
        });
        window.localStorage.setItem(
          "wishlist",
          JSON.stringify([
            ...state?.favorites,
            ...state?.products?.filter((product: any) =>
              args?.move_to_wishlist
                ?.map((product: any) => product?.product_id)
                ?.includes(product?.id)
            ),
          ])
        );
        return "Product Moved to wishlist successfully";
      }
      if (args?.remove_from_wishlist?.length > 0) {
        let itemsToRemove = args?.remove_from_wishlist?.map(
          (product: any) => product?.product_id
        );
        setState({
          ...state,
          favorites: state?.favorites?.filter(
            (product: any) => !itemsToRemove?.includes(product?.id)
          ),
        });
        window.localStorage.setItem(
          "wishlist",
          JSON.stringify(
            state?.favorites?.filter(
              (product: any) => !itemsToRemove?.includes(product?.id)
            )
          )
        );
        return "Product Removed from wishlist successfully";
      }
      if (args?.remove_from_canvas?.length > 0) {
        debugger;
        let itemsToRemove = args?.remove_from_canvas?.map(
          (product: any) => product?.product_id
        );
        if (state?.buffer_products?.length > 0) {
          let a = state?.buffer_products.pop();
          setState({
            ...state,
            products: [
              ...state?.products?.filter(
                (p: any) => !itemsToRemove?.includes(p?.id)
              ),
              ...(a ? [a] : []),
            ],
          });
        } else {
          setState({
            ...state,
            products: state?.products?.filter(
              (p: any) => !itemsToRemove?.includes(p?.id)
            ),
          });
        }
        return "Product Removed from canvas successfully";
      }
    },
  });

  useEffect(() => {
    console.log(state, "statestatestatestate");
  }, [state]);

  /*
   * 🤝 HUMAN-IN-THE-LOOP (HITL) FRONTEND ACTIONS
   *
   * useCopilotAction with renderAndWaitForResponse: Advanced interactive workflow control
   *
   * 🔄 HUMAN-IN-THE-LOOP WORKFLOW:
   * Human-in-the-Loop is a powerful pattern that allows AI agents to pause execution
   * and wait for human input, creating collaborative workflows where humans and AI
   * work together to achieve complex tasks.
   *
   * 🎯 HOW HITL WORKS:
   * 1. AI determines it needs human input for a decision
   * 2. AI calls action with renderAndWaitForResponse
   * 3. Custom UI component renders with interactive elements
   * 4. User interacts with the UI (buttons, forms, selections)
   * 5. User response is sent back to AI via respond() function
   * 6. AI continues processing with human input incorporated
   * 7. Workflow proceeds with enhanced human-AI collaboration
   *
   * 🛠️ RENDERANDWAITFORRESPONSE PARAMETERS:
   * - status: Current state ("in-progress", "complete", "error", etc.)
   * - respond: Function to send user's response back to the AI
   * - args: Arguments/data passed by the AI when calling this action
   * - Additional context and metadata available for decision making
   *
   * 🎨 INTERACTIVE UI PATTERNS:
   * - Confirmation dialogs for critical operations
   * - Data collection forms for missing information
   * - Choice selection interfaces for options/preferences
   * - Custom approval workflows for sensitive actions
   * - Progressive disclosure for complex decision trees
   * - Multi-step wizards for guided processes
   *
   * 📋 USE CASES FOR HITL:
   * - Product approval/rejection workflows (like this shopping example)
   * - Data validation and correction processes
   * - Creative review and feedback cycles
   * - Risk assessment and security confirmations
   * - Preference collection and customization
   * - Quality control and verification steps
   * - Ethical decision points requiring human judgment
   *
   * 🔒 BENEFITS OF HITL:
   * - Maintains human control over critical decisions
   * - Leverages human intuition and domain expertise
   * - Prevents fully automated actions in sensitive areas
   * - Enables collaborative problem-solving workflows
   * - Builds trust through transparent decision points
   * - Allows for course correction during AI execution
   *
   * 💡 IMPLEMENTATION TIPS:
   * - Design clear, intuitive UI for user interactions
   * - Provide sufficient context for informed decisions
   * - Handle edge cases (user cancellation, timeouts)
   * - Use loading states during AI processing
   * - Consider mobile-friendly interactive designs
   * - Implement proper error handling and recovery
   */
  useCopilotAction({
    name: "list_products",
    description: "A list of products that are scraped from web",
    // renderAndWaitForResponse: Creates interactive UI that pauses AI execution
    // - status: Current state of the action ("in-progress", "complete", etc.)
    // - respond: Function to send user's response back to the AI
    // - args: Arguments passed by the AI when calling this action
    renderAndWaitForResponse: ({ status, respond, args }) => {
      // console.log(args, "argsargsargsargs")

      return (
        <DialogBox
          isDisabled={respond == undefined}
          contentList={args?.products?.map((product: any) => ({
            title: product.title,
            url: product.product_url,
          }))}
          onAccept={() => {
            debugger;
            if (respond) {
              respond("Accepted");
              setState({
                ...state,
                products: args?.products,
                buffer_products: args?.buffer_products.slice(
                  5,
                  args?.buffer_products.length
                ),
                logs: [],
              });
              let conversations = conversationHistory;
              conversations.forEach((conversation: any) => {
                if (conversation.conversationId == currentChatId) {
                  conversation.chatName = args?.chat_name;
                }
              });
              setConversationHistory(conversations);
              setCurrentChatId(currentChatId);
              console.log(currentChatId, "currentChatId");
              // setConversationHistory((prev: any) => prev.map((conversation: any) => conversation.conversationId === currentChatId ? { ...conversation, chatName: args?.chat_name } : conversation))
              // setProducts(args?.products)
            }
          }}
          onReject={() => {
            if (respond) {
              respond("Rejected");
              setState({
                ...state,
                logs: [],
              });
            }
          }}
          onNeedInfo={() => {
            debugger;
            if (respond) {
              respond("Show more products");
              setState({
                ...state,
                products: args?.buffer_products?.slice(0, 10),
                buffer_products: args?.buffer_products.slice(
                  10,
                  args?.buffer_products.length
                ),
                logs: [],
              });

              let conversations = conversationHistory;
              conversations.forEach((conversation: any) => {
                if (conversation.conversationId === currentChatId) {
                  conversation.chatName = args?.chat_name;
                }
              });
              console.log(currentChatId, "currentChatId");

              setConversationHistory(conversations);
              setCurrentChatId(currentChatId);
              // setConversationHistory((prev: any) => prev.map((conversation: any) => conversation.conversationId === currentChatId ? { ...conversation, chatName: args?.chat_name } : conversation))
              // setProducts(args?.buffer_products?.slice(0, 10))
            }
          }}
        />
      );
    },
  });

  /*
   * 💡 INTELLIGENT CHAT SUGGESTIONS
   *
   * useCopilotChatSuggestions: Generates contextual, AI-powered suggestions for user interactions
   *
   * 🧠 SMART SUGGESTION SYSTEM:
   * Chat suggestions provide users with intelligent, contextual prompts that help them
   * discover capabilities, explore features, and engage more effectively with the AI assistant.
   * These suggestions are dynamically generated based on current context and application state.
   *
   * 🎯 HOW SUGGESTIONS WORK:
   * 1. AI analyzes current conversation context and application state
   * 2. Generates relevant suggestions based on instructions and capabilities
   * 3. Suggestions appear as clickable options in the chat interface
   * 4. Users can click suggestions to automatically send as messages
   * 5. Suggestions update dynamically as conversation evolves
   *
   * 📋 CONFIGURATION OPTIONS:
   * - instructions: Detailed guidance for what types of suggestions to generate
   * - maxSuggestions: Maximum number of suggestions to display (typically 3-5)
   * - available: "enabled" | "disabled" - controls when suggestions are shown
   * - minSuggestions: Minimum number to generate (optional)
   * - contextual: Whether to consider current app state for suggestions
   *
   * 🔧 SUGGESTION GENERATION MODES:
   *
   * 1️⃣ AI-POWERED GENERATION:
   * - Uses LLM to generate contextually relevant suggestions
   * - Considers conversation history and current application state
   * - Adapts suggestions based on user behavior patterns
   * - Creates natural, conversational suggestion phrases
   *
   * 2️⃣ STATIC PREDEFINED SUGGESTIONS:
   * - Uses predefined suggestion templates
   * - Faster generation but less contextual
   * - Good for common use cases and feature discovery
   * - Can be combined with dynamic generation
   *
   * 🎨 SUGGESTION TYPES:
   * - Feature discovery: "Find laptops under $1500"
   * - Action prompts: "Compare gaming headphones"
   * - Capability exploration: "Show wireless earbuds with ANC"
   * - Context-specific: "Best smartphones for photography"
   * - Category browsing: "Budget 4K monitors under $400"
   * - Workflow guidance: "Generate a product comparison report"
   *
   * 🔍 CONTEXTUAL AWARENESS:
   * - Current conversation topic and history
   * - Application state and available data
   * - User's previous interactions and preferences
   * - Available features and capabilities
   * - Current view or section of the application
   *
   * 💡 UX BENEFITS:
   * - Reduces user cognitive load and decision fatigue
   * - Helps users discover features they might not know about
   * - Provides natural conversation starters and continuations
   * - Improves user engagement and interaction quality
   * - Guides users toward successful task completion
   * - Makes AI capabilities more discoverable and accessible
   *
   * 🎯 BEST PRACTICES:
   * - Write clear, specific instructions for suggestion generation
   * - Limit suggestions to 3-5 options to avoid overwhelming users
   * - Use natural, conversational language in suggestions
   * - Make suggestions action-oriented and specific
   * - Test suggestions with real users for effectiveness
   * - Update instructions based on user behavior and feedback
   */
  useCopilotChatSuggestions({
    available: "enabled",
    instructions:
      "You need to provide suggestions for the user to buy products like laptops, phones, headphones, etc. Example suggestions: Find laptops under $1500, Find good smartphones for photography, Get me some wireless earbuds with ANC, Best smartphones under $500, Budget 4K monitors under $400",
  });

  useEffect(() => {
    console.log(visibleMessages, "visible");
  });

  useEffect(() => {
    console.log(
      visibleMessages.filter((message: any) => message?.role === "user")
    );
    // if (state?.show_results) {
    const userMessages = visibleMessages.filter(
      (message: any) => message?.role === "user"
    );
    const lastUserMessage = userMessages[userMessages.length - 1];
    if (lastUserMessage && lastUserMessage instanceof TextMessage) {
      setQuery(lastUserMessage.content);
    }
    // }
    // visibleMessages.filter((message : any) => message.type)
  }, [isLoading]);

  return (
    <div className="flex h-screen bg-[#FAFCFA] overflow-hidden">
      <Sidebar
        setQuery={setQuery}
        clearState={setState}
        onSearch={handleSearch}
        suggestions={mockSuggestions}
        currentQuery={query}
        isLoading={isLoading}
        isSearching={isSearching}
        currentView={currentView}
        wishlistCount={state?.favorites?.length}
        goToProducts={exitToProducts}
        currentChatId={currentChatId}
        chatSessions={conversationHistory}
        onSwitchChat={handleSwitchChat}
        onCreateNewChat={handleCreateNewChat}
        onRenameChat={handleRenameChat}
        onDeleteChat={handleDeleteChat}
      />

      <div className="flex-1 flex flex-col min-w-0">
        {currentView === "report" ? (
          <ReportView
            isLoading={isLoading}
            products={state?.products}
            onExit={exitToProducts}
            searchQuery={query}
            report={state?.report}
          />
        ) : currentView === "wishlist" ? (
          <WishlistView
            clearAllWishlist={() => {
              debugger;
              setState({
                ...state,
                favorites: [],
              });
              setConversationHistory((prev: any) =>
                prev.map((conversation: any) =>
                  conversation.conversationId === currentChatId
                    ? {
                        ...conversation,
                        state: { ...conversation.state, favorites: [] },
                      }
                    : conversation
                )
              );
              if (typeof window !== "undefined") {
                window.localStorage.setItem("wishlist", JSON.stringify([]));
              }
            }}
            products={state?.favorites}
            onExit={exitToProducts}
            onToggleWishlist={toggleWishlist}
            onDeleteProduct={deleteProduct}
          />
        ) : (
          /*
           * 🌊 STREAMING AGENT RESPONSES TO CANVAS
           *
           * The Canvas component receives real-time streaming data from the agent through
           * the useCoAgent state. This demonstrates CopilotKit's predictive state updates
           * and continuous streaming capabilities:
           *
           * 🔄 STATE STREAMING FLOW:
           * 1. Agent executes and emits intermediate state updates via copilotkit_emit_state()
           * 2. useCoAgent hook receives these updates and updates the local state reactively
           * 3. Canvas component re-renders with new state, showing real-time progress
           * 4. Users see live updates as the agent searches, analyzes, and processes products
           *
           * 📊 STREAMED STATE PROPERTIES:
           * - canvasLogs: Real-time progress messages and status updates from agent
           * - products: Product results that stream in as they're discovered and processed
           * - show_results: Boolean flag that updates when agent has results to display
           * - isLoading: Loading state that reflects agent execution status
           * - report: Analysis reports that stream in as agent completes research
           *
           * 🎯 PREDICTIVE STATE BENEFITS:
           * - Immediate user feedback during long-running agent operations
           * - No blocking UI - users see progress continuously
           * - Enhanced UX with real-time visual indicators
           * - Ability to show intermediate results before final completion
           *
           * 💡 IMPLEMENTATION NOTES:
           * - State updates are reactive - Canvas automatically re-renders on changes
           * - Agent can emit state at any point during execution using copilotkit_emit_state
           * - Frontend receives these updates without polling or manual refresh
           * - State is persistent across agent node transitions in LangGraph
           */
          <Canvas
            // Real-time progress logs streamed from agent execution
            canvasLogs={state?.canvas_logs}
            // Function to start/restart agent execution
            start={run}
            // Boolean indicating if agent has results ready to display
            show_results={state?.show_results}
            // Analysis report that streams in as agent completes research
            report={state?.report}
            // Product array that grows as agent finds and processes items
            products={state?.products}
            // Loading state synchronized with agent execution status
            isLoading={isLoading && !state?.show_results}
            query={query}
            wishlistLength={state?.favorites?.length}
            wishlist={state?.favorites}
            onToggleWishlist={toggleWishlist}
            onDeleteProduct={deleteProduct}
            onGoToWishlist={goToWishlist}
            onGoToReport={goToReport}
          />
        )}
      </div>
    </div>
  );
}
