
"""
AI Shopping Assistant Agent

This file implements a comprehensive shopping assistant using CrewAI and CopilotKit.
The agent searches multiple retailer websites (Amazon, Target, eBay) for products,
extracts structured data, and provides intelligent product recommendations.

Main Components:
1. AgentState: Manages the complete state of the shopping workflow
2. ShoppingAgentFlow: Main workflow class that orchestrates the entire process
3. Utility Functions: Product extraction, URL processing, and data combination
4. Configuration: Schemas, patterns, and system messages for LLM interactions

Key Features:
- Multi-retailer product search using Tavily API
- Intelligent product data extraction using LLMs
- Real-time UI updates during processing
- Product comparison and recommendation generation
- Canvas-based product management (add, remove, wishlist)

Workflow Steps:
1. Parse user request and determine action type
2. Search retailer websites for relevant products
3. Extract and process webpage content in parallel
4. Use LLMs to structure product data
5. Combine results from multiple retailers
6. Present products to user for confirmation
7. Generate comparison reports on demand
"""

# Import required libraries for the shopping assistant agent
from crewai.flow.flow import Flow, start  # CrewAI flow framework for agent workflows
from litellm import completion  # LiteLLM for LLM completions
from copilotkit.crewai import copilotkit_stream, CopilotKitState, copilotkit_emit_state  # CopilotKit integration
from typing import List, Dict, Any, Optional  # Type hints for better code clarity
import asyncio  # Asynchronous programming support
from openai import AsyncOpenAI  # OpenAI client for async API calls
from jsonschema import Draft202012Validator  # JSON schema validation
import os  # Operating system interface
import json  # JSON handling
import re  # Regular expressions for pattern matching
from crewai.utilities.events.flow_events import FlowStartedEvent, MethodExecutionStartedEvent, MethodExecutionFinishedEvent, FlowFinishedEvent  # CrewAI events
from tavily import TavilyClient  # Tavily search API client
from concurrent.futures import ThreadPoolExecutor, as_completed  # Parallel processing
from bs4 import BeautifulSoup  # HTML parsing
import random  # Random number generation
from datetime import datetime  # Date and time handling
from urllib.parse import unquote, urlparse, urljoin  # URL parsing utilities
import uuid  # UUID generation for unique identifiers
from dotenv import load_dotenv  # Environment variable loading
load_dotenv()  # Load environment variables from .env file

class AgentState(CopilotKitState):
    """
    This is the state of the agent.
    It is a subclass of the MessagesState class from langgraph.
    Maintains all the data needed throughout the shopping assistant workflow.
    """
    # List of products currently displayed on the canvas
    products: List = []
    
    # List of user's favorite/saved products
    favorites: List = []
    
    # Temporary buffer to store products before confirmation
    buffer_products: List = []
    
    # User's wishlist of products
    wishlist: List = []
    
    # Activity logs to show processing status to user
    logs: List = []
    
    # Generated comparison report for products
    report: Any | None = None
    
    # Flag to control when to show results in UI
    show_results: bool = False
    
    # Canvas logging information with title and subtitle for UI updates
    canvas_logs : dict = { "title" : "", "subtitle" : "" }

class ShoppingAgentFlow(Flow[AgentState]):
    
    @start()
    async def start(self):
        """
        Main entry point for the shopping assistant workflow.
        This method handles the entire flow from user request to product results.
        """
        try:
            # Step 1: Initialize the workflow
            print("Starting Shopping Agent Flow")
            
            # Update canvas with initial status
            self.state.canvas_logs = {
                "title" : f"Parsing your request",
                "subtitle" : "Deciding to run product search or not"
            }
            await copilotkit_emit_state(self.state)
            await asyncio.sleep(0)
            
            # Step 2: Validate required environment variables
            if not os.getenv("TAVILY_API_KEY"):
                raise RuntimeError("Missing TAVILY_API_KEY")
            if not os.getenv("OPENAI_API_KEY"):
                raise RuntimeError("Missing OPENAI_API_KEY")
            
            # Step 3: Check if this is a report generation request (assistant message)
            if self.state.messages[-1]['role'] == 'assistant':
                # Generate and return product comparison report
                result =await generate_report(self.state.products)
                print(result, "result")
                self.state.report = json.loads(result)
                await copilotkit_emit_state(self.state)
                return
                
            # Step 4: Add initial processing log
            self.state.logs.append({
                "message" : "Analyzing user query",
                "status" : "processing"
            })
            await copilotkit_emit_state(self.state)
            
            # Step 5: Mark analysis as completed
            self.state.logs[-1]["status"] = "completed"
            await copilotkit_emit_state(self.state)
            
            # Step 6: Extract user query and prepare product data for LLM
            query = self.state.messages[-1]['content']
            products_for_prompt = []
            wishlist_for_prompt = []
            
            # Prepare simplified product data for the LLM prompt
            for product in self.state.products:
                products_for_prompt.append({
                    "name" : product["title"],
                    "id" : product["id"],
                })
            for product in self.state.favorites:
                wishlist_for_prompt.append({
                    "name" : product['title'],
                    "id" : product['id'],
                })
            
            # Step 7: Handle tool response messages
            if(self.state.messages[-1]['role'] == 'tool'):
                # Handle "Show more products" tool response
                if(self.state.messages[-1]['content'] == "Show more products"):
                    self.state.messages.append({
                        "role" : "assistant",
                        "content" : "Some more products also has been added to be shown in the canvas",
                        "id" : self.state.messages[-2]['tool_calls'][0]['id']
                    })
                    self.state.logs = []
                    self.state.show_results = True
                    await copilotkit_emit_state(self.state)
                    return self.state
                
                # Handle "Rejected" tool response
                if(self.state.messages[-1]['content'] == "Rejected"):
                    self.state.messages.append({
                        "role" : "assistant",
                        "content" : "You have rejected the products. Please try any other product search.",
                        "id" : self.state.messages[-2]['tool_calls'][0]['id']
                    })
                    self.state.logs = []
                    await copilotkit_emit_state(self.state)
                    return self.state
                
                # Handle "Accepted" tool response
                if(self.state.messages[-1]['content'] == "Accepted"):
                    self.state.messages.append({
                        "role" : "assistant",
                        "content" : "The top 5 products have been added to the canvas.",
                        "id" : self.state.messages[-2]['tool_calls'][0]['id']
                    })
                    self.state.logs = []
                    self.state.show_results = True
                    await copilotkit_emit_state(self.state)
                    return self.state
                
                # Handle other tool responses
                self.state.messages.append({
                    "role" : "assistant",
                    "content" : self.state.messages[-1]['content'],
                    "id" : self.state.messages[-2]['tool_calls'][0]['id']
                })
                self.state.logs = []
                if len(self.state.products) > 0:
                    self.state.show_results = True
                await copilotkit_emit_state(self.state)
                return self.state
                
            
            # Step 8: Determine if this is a product search request or canvas management
            messages = self.state.messages
            
            # Create system message to guide LLM decision making
            system_message = f"""You are a shopping assistant. You will be provided with the current products in canvas and wishlist. You will be able to edit the products in canvas and wishlist. If the products are not in the canvas or wishlist, you can just reply with 'No products found'. The current products in canvas are {json.dumps(products_for_prompt)} and the current products in wishlist are {json.dumps(wishlist_for_prompt)}.
            #IMPORTANT NOTE:
            -If the user asks any general question, you can just reply with some general replies. 
            -If user ask to search for any other product without explicitly saying to look in the canvas or wishlist, you need to just reply with 'SEARCH'. DO NOT TRIGGER the edit_product_canvas tool when user asks to search for any other product. Instead reply with 'SEARCH'.
            
            EXAMPLES:
            - Get me some amazing Dishwashers.
            - Get me some amazing Laptops.
                The above 2 shoule return 'SEARCH'
            - Move LG G5 to wishlist.
            - Remove LG G5 to wishlist.
                THe above 2 should trigger the edit_product_canvas tool.
            """
            
            # Filter actions to only include canvas editing tools
            self.state.copilotkit.actions = list(filter(lambda x: x['function']['name'] == "edit_product_canvas", self.state.copilotkit.actions))
            
            # Step 9: Use LLM to determine next action
            response0 = completion(
                model="gpt-5-mini",
                messages=[
                    {
                        "role": "system", 
                        "content": system_message
                    },
                    *messages
                ],
                tools= self.state.copilotkit.actions    
            )
                
            
            # Step 10: Handle tool call responses (canvas management)
            if hasattr(response0.choices[0].message, "tool_calls") and response0.choices[0].message.tool_calls and response0.choices[0].message.content == None:        
                self.state.logs = []
                await copilotkit_emit_state(self.state)
                self.state.messages.append({
                    "role" : "assistant",
                    "content" : "",
                    "tool_calls" : [
                        {
                            "id" : str(uuid.uuid4()),
                            "function" : {
                                "name" : response0.choices[0].message.tool_calls[0].function.name,
                                "arguments" : response0.choices[0].message.tool_calls[0].function.arguments
                            }
                        }
                    ]
                })
                return self.state
                
            # Step 11: Handle general conversation responses
            if (not response0.choices[0].message.content.startswith('SEARCH')):
                self.state.messages.append({
                    "role" : "assistant",
                    "content" : response0.choices[0].message.content
                })
                self.state.logs = []
                await copilotkit_emit_state(self.state)
                return self.state
            
            # Step 12: Initialize product search workflow
            query = self.state.messages[-1]['content']
            max_search_results = 6  # Maximum results per retailer
            self.state.show_results = False
            await copilotkit_emit_state(self.state)
            
            # Step 13: Set up Tavily search client and result containers
            tv = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))
            results_all: List[Dict[str, Any]] = []
            total_mappings_list = []
            
            # Step 14: Update user with search progress
            self.state.logs.append({
                "message" : "Identifying the sites to search",
                "status" : "processing"
            })
            self.state.canvas_logs={
                "title" : "Identifying the sites to search",
                "subtitle" : "Tavily search in progress...."
            }
            await copilotkit_emit_state(self.state)
            await asyncio.sleep(1)
            self.state.logs[-1]["status"] = "completed"
            await copilotkit_emit_state(self.state)
            # Step 15: Search across major retailers for product URLs
            urls = {}
            for retailer in RETAILERS:
                # Search each retailer's domain for products matching the query
                search = tv.search(
                    query=query,
                    include_domains=[retailer],
                    include_answer=False,
                    include_images=False,
                    include_raw_content=False,
                    search_depth="advanced",
                    max_results=max_search_results,
                )
                    
                # Extract URLs from search results
                urls[retailer] = [r["url"] for r in search.get("results", []) if r.get("url")]
                if not urls[retailer]:
                    continue

            # Step 16: Update progress and start content extraction
            self.state.logs.append({
                "message" : "Extracting the sites",
                "status" : "processing"
            })
            self.state.canvas_logs = {
                "title" : "Checking Amazon, eBay and Target for matching products",
                "subtitle" : "Tavily extraction in progress...."
            }
            await copilotkit_emit_state(self.state)
            await asyncio.sleep(1)
            
            # Step 17: Define function for parallel URL content extraction
            def extract_urls(urls: List[str], retailer: str) -> Dict[str, Any]:
                """Extract content from URLs for a specific retailer"""
                try:
                    print(f"Extracting urls for {retailer}. Started at {datetime.now()}")
                    ext1 = tv.extract(urls, extract_depth="advanced", include_images=True, timeout=120)
                    return [ext1, retailer]
                except Exception as e:
                    print(f"Error extracting urls: {e}")
                    return None
            
            # Step 18: Execute parallel extraction for all retailers
            ext_results = {}
            with ThreadPoolExecutor(max_workers=3) as executor:
                # Submit extraction tasks for each retailer
                futures = {executor.submit(extract_urls, urls[retailer], retailer) : retailer for retailer in RETAILERS}
                
                # Collect results as they complete
                for future in as_completed(futures):
                    result = future.result()
                    ext_results[result[1]] = result[0].get("results", [])
                    if result == None:
                        print("Condition met! Cancelling remaining tasks...")
                        # Cancel remaining futures if error occurs
                        for f in futures:
                            f.cancel()
                        break

            
            
            # Step 19: Mark extraction as completed and prepare for data processing
            self.state.logs[-1]["status"] = "completed"
            await copilotkit_emit_state(self.state)
            
            # Step 20: Initialize data structures for product processing
            target_listing_pdps: List[str] = []
            done = False
            self.state.logs.append({
                "message" : "Processing the data",
                "status" : "processing"
            })
            await copilotkit_emit_state(self.state)
            
            # Initialize product containers for each retailer
            products_from_each_site= {
                "target.com" : [],
                "amazon.com" : [],
                "ebay.com" : []
            }
            
            # Initialize URL replacement counters for each retailer
            retailer_counters = {
                "target.com": {"product": 0, "image": 0},
                "amazon.com": {"product": 0, "image": 0},
                "ebay.com": {"product": 0, "image": 0}
            }
            
            # Step 21: Define async function for processing extracted data
            async def process_data(ext_results1: Dict[str, Any], retailer: str, retailer_counters: Dict[str, Dict[str, int]]) -> str:
                """Process extracted web content and convert to structured product data"""
                print(f"Processing data for {retailer}. Started at {datetime.now()}")
                
                for item in ext_results1:
                    url = item["url"]
                    raw = item.get("raw_content") or ""
                    if not raw:
                        return None
                    
                    # Set up URL replacement patterns for each retailer
                    product_base = ""
                    image_base = ""
                    if retailer == "target.com":
                        product_base = "https://tgt.com/url{}"
                        image_base = "https://tgt.com/img/url{}"
                    elif retailer == "amazon.com":
                        product_base = "https://amzn.com/url{}"
                        image_base = "https://amzn.com/img/url{}"
                    elif retailer == "ebay.com":
                        product_base = "https://ebay.com/url{}"
                        image_base = "https://ebay.com/img/url{}"
                    
                    # Replace URLs with standardized product and image links
                    modiefied_text, mappings_list, updated_product_counter, updated_image_counter = replace_urls_with_product_and_image_links(text= raw, product_base= product_base, image_base=image_base, product_counter=retailer_counters[retailer]["product"], image_counter=retailer_counters[retailer]["image"])
                    
                    # Update counters
                    retailer_counters[retailer]["product"] = updated_product_counter
                    retailer_counters[retailer]["image"] = updated_image_counter
                    total_mappings_list.extend(mappings_list)
                    
                    # Determine retailer and page type
                    dom = retailer_of(url)
                    detail_hint = is_pdp(url)
                    
                    # Get structured data assistance for Target specifically
                    assist = parse_target_structured(modiefied_text) if "target.com" in dom else None
                    
                    # Build prompt for LLM product extraction
                    prompt = build_llm_prompt(modiefied_text, url, assist=assist, detail_hint=detail_hint)
                    
                    try:
                        # Limit products per retailer to avoid overwhelming results
                        if len(products_from_each_site[retailer]) > 2:
                            break
                        print(f"Calling LLM for {url}")
                        data = await call_llm(prompt)
                        print(f"Completed extracting {url}")
                    except Exception as e:
                        # Skip this page if LLM extraction fails
                        print(f"LLM 1st-pass failed for {url}: {e}")
                        continue

                    # Add metadata to extracted data
                    data.setdefault("source_url", url)
                    data.setdefault("retailer", dom)
                    products_from_each_site[retailer] += data["products"]
                return "Completed"

            # Step 22: Define function for UI progress updates during processing
            async def logs_function():
                """Provide real-time UI updates while products are being processed"""
                print("Placeholder parallel task started")
                try:
                    print("logs started")
                    # Build a flat list of URLs from extraction results
                    urls_only = []
                    try:
                        for retailer, items in (ext_results or {}).items():
                            if not isinstance(items, list):
                                continue
                            for item in items:
                                candidate_url = item.get("url") if isinstance(item, dict) else (item if isinstance(item, str) else None)
                                if isinstance(candidate_url, str) and candidate_url.startswith("http"):
                                    urls_only.append(candidate_url)
                    except Exception as inner_e:
                        print(f"Error extracting urls_only: {inner_e}")

                    print(f"Extracted {len(urls_only)} URLs")
                    
                    # Continuously update UI with processing status
                    while True :
                        for url in urls_only:
                            # Randomly vary the status messages for variety
                            if(random.random() < 0.3):
                                self.state.canvas_logs={
                                    "title" : f"Processing the Markdown content from {unquote(url)}",
                                    "subtitle" : "LLM processing in progress...."
                                }
                            elif(random.random() < 0.6):
                                self.state.canvas_logs = {
                                    "title" : f"Summarizing pros & cons for products from {unquote(url)}",
                                    "subtitle" : "Summrazing different product characteristics"
                                }
                            else:
                                self.state.canvas_logs = {
                                    "title" : f"Articulating product titles, images and specs from {unquote(url)}",
                                    "subtitle" : "LLM processing in progress...."
                                }
                            
                            await copilotkit_emit_state(self.state)
                            await asyncio.sleep(4)
                except Exception as e:
                    print(f"Placeholder parallel task failed: {e}")
            
            
            # Step 23: Execute parallel processing tasks
            # Create tasks for processing each retailer's data
            tasks = [asyncio.create_task(process_data(ext_results[retailer], retailer, retailer_counters)) for retailer in ext_results]
            
            # Run all processing tasks concurrently
            gather_task = asyncio.gather(*tasks, return_exceptions=True)
            logs_task = asyncio.create_task(logs_function())
            results = await gather_task
            
            # Cancel the UI update task once processing is complete
            logs_task.cancel()
            
            # Handle any exceptions from processing tasks
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    print(f"Task failed with exception: {result}")
                elif result is None:
                    print("Condition met in one of the tasks")
            
            
            # Step 24: Combine and finalize product results
            results_all = combine_products_from_sites(products_from_each_site)
            print(len(results_all), "results_all here")
            
            # Add unique IDs to each product
            for item in results_all:
                item["id"] = str(uuid.uuid4())
            
            # Mark data processing as completed
            self.state.logs[-1]["status"] = "completed"
            await copilotkit_emit_state(self.state)
            
            # Step 25: Apply URL mappings and prepare final results
            updated_products = apply_url_mappings_to_products(results_all, total_mappings_list)
            print(len(updated_products), "updated_products here")
            self.state.buffer_products = updated_products
            
            print("HERE")
            # Generate a descriptive name for this chat session
            chat_name = await generate_name_for_chat(query)
            print(chat_name, "chat_name here")
            
            # Step 26: Send product list to user for confirmation
            self.state.messages.append({
                "role" : "assistant",
                "content" : "",
                "tool_calls" : [
                    {
                        "id" : str(uuid.uuid4()),
                        "function" : {
                            "name": "list_products", 
                            "arguments": json.dumps({
                                "products": self.state.buffer_products[:5],  # Show first 5 products
                                "buffer_products" : self.state.buffer_products,  # Keep all products in buffer
                                "chat_name" : chat_name
                            })
                        }
                    }
                ]
            })
            
            # Step 27: Reset state for user interaction
            self.state.logs = []
            self.state.report = None
            self.state.canvas_logs = {
                "title" : "Awaiting confirmation from the user",
                "subtitle" : "Choose to accept, reject or show all products"
            }
            await copilotkit_emit_state(self.state)
        except Exception as e:
            # Step 28: Handle any errors that occur during the workflow
            print(e, "error")
            
            # Handle specific error types with appropriate user messages
            if hasattr(e, 'code') and e.code == "context_length_exceeded":
                # Handle context length exceeded error (OpenAI API limit)
                error_message = {
                    "role" : "assistant",
                    "content" : "Context length limit exceeded. Please try your query in a new chat.",
                    "id" : str(uuid.uuid4())
                }
                self.state.logs = []
                self.state.messages.append(error_message)
            else:
                # Handle all other unexpected errors
                error_message = {
                    "role" : "assistant",
                    "content" : "Something went wrong. Please try your query in a new chat.",
                    "id" : str(uuid.uuid4())
                }
                self.state.messages.append(error_message)
                self.state.logs = []
            return self.state

        


# Configuration and Constants Section

# List of supported retail websites for product search
RETAILERS = ["target.com", "amazon.com", "ebay.com"]

# Regular expression patterns to identify product detail pages (PDPs) for each retailer
PDP_PATTERNS = {
    "amazon.com": re.compile(r"amazon\.com/.+?/dp/"),  # Amazon product detail pattern
    "target.com": re.compile(r"target\.com/p/"),       # Target product detail pattern
    "ebay.com":   re.compile(r"ebay\.com/(itm|p)/"),   # eBay product detail pattern
}

# Target-specific patterns for URL processing
TARGET_PDP_RX = PDP_PATTERNS["target.com"]  # Target product detail page regex
TARGET_ABS = re.compile(r"^https?://")       # Absolute URL pattern

# JSON Schema Definitions for data validation

# Schema for validating extracted product data structure
PRODUCTS_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},                    # Unique product identifier
        "source_url": {"type": "string"},            # Original source URL
        "retailer": {"type": "string"},              # Retailer domain name
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["title", "price_text", "product_url"],  # Required fields
                "properties": {
                    "title": {"type": "string"},                     # Product title
                    "product_url": {"type": "string"},               # Product detail page URL
                    "image_urls": {"type": "array", "items": {"type": "string"}},  # Product images
                    "price_text": {"type": "string"},                # Price as text
                    "price_value": {"type": ["number", "null"]},     # Numeric price value
                    "price_currency": {"type": ["string", "null"]},  # Currency code
                    "availability": {"type": ["string", "null"]},    # Stock availability
                    "rating_value": {"type": ["number", "null"]},    # Average rating
                    "rating_count": {"type": ["integer", "null"]},   # Number of ratings
                    "model": {"type": ["string", "null"]},           # Product model
                    "sku": {"type": ["string", "null"]},             # Stock keeping unit
                    "pros": {"type": "array", "items" : {"type" : "string"}},           # Product advantages
                    "cons": {"type": "array", "items" : {"type" : "string"}},           # Product disadvantages
                    "key_insights_from_reviews": {"type": "array", "items" : {"type" : "string"}},  # Review insights
                    "review_sentiment": {                            # Sentiment analysis of reviews
                        "type": ["object", "null"],
                        "properties": {
                            "positive_score": {"type": "number"},     # Positive sentiment score
                            "negative_score": {"type": "number"},     # Negative sentiment score
                            "neutral_score": {"type": "number"}       # Neutral sentiment score
                        },
                        "required": ["positive_score", "negative_score", "neutral_score"],
                        "additionalProperties": False
                    },
                    "recommendation_score_out_of_100": {"type": "number"},      # Overall recommendation score
                    "would_buy_again_score_out_of_100": {"type": "number"}      # Repurchase likelihood score
                    
                },
            },
        },
    },
    "required": ["products"],
    "additionalProperties": False,
}
# Schema for validating product comparison report structure
REPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "top_pick": {                        # Overall best product recommendation
            "type": "object",
            "properties": {
                "name": {"type": "string"},     # Product name
                "summary": {"type": "string"},  # Why it's the top pick
            }
        },
        "best_performance": {                # Best performing product
            "type": "object",
            "properties": {
                "name": {"type": "string"},     # Product name
                "summary": {"type": "string"},  # Performance highlights
            }
        },
        "best_value_for_money": {           # Best value proposition
            "type": "object",
            "properties": {
                "name": {"type": "string"},     # Product name
                "summary": {"type": "string"},  # Value explanation
            }
        },
        "products_specifications": {        # Technical specifications comparison
            "type": "object",
            "properties": {
                "name": {"type": "string"},     # Product name
                "specifications": {"type": "array", "items": {"type": "string"}},  # Spec list
            }
        }
    }
}

# System Messages for LLM Interactions

# Main system message for product extraction from web content
SYSTEM_MSG = """You are a precise web data extractor
Return STRICT JSON matching the provided JSON Schema.

Rules:
- If input is a PDP, emit exactly one rich product object.
- If input is a listing, emit up to ~20 DISTINCT products, each with a PDP product_url (not homepage or category).
- Include title, product_url, price_text; add image_urls, availability, rating_value, rating_count, model, sku.
- If image_urls is not present, then return empty array. But try to find the image urls from the text data. They have 'img' keyword in the data which is provided to you.
- Provide "pros" and "cons" as array of strings. Make sure to have 2 pros and 2 cons. If you cant find pros and cons from the text data, Generate it yourself.
- Provide at least 5 "key_insights_from_reviews" and "review_sentiment" (label: positive|neutral|negative, score in [0,1]).
- Parse price_value and price_currency when possible, else set null.
- Output ONLY minified JSON, no commentary.
- If the content has a product detail which is not relevant to other product details, then don't include that odd product detail in the product details.
"""

# System message for generating product comparison reports
SYSTEM_MSG1 = f"""You are a Products report generator
Return STRICT JSON matching the provided JSON Schema

Rules:
- You are given a list of products.
- You need to generate a report based on the given products.
- You should also generate specifications for all the products that is given. Make sure to have at least 5 specifications for each product. Also the specs titles should be uniform for all the products. like processor, ram, storage, display, battery, weight, ports, os, etc. You need to use web search for the specifications.
- The report should have the product with a top pick with a bit of summary.
- The report should have the product with best performance with a bit of summary.
- The report should have the product with best value for the money with a bit of summary

JSON_SCHEMA:
{json.dumps(REPORT_SCHEMA)}

"""

# System message for generating chat session names
SYSTEM_MSG2 = """
You are a name generator for a chat. You will be given a user query and you need to generate a name for the chat based on the query.
# RULES:
- The output should strictly contain only the name for the chat. DO NOT ADD ANYTHING ELSE.
- The name should be of appropriate length. Maximum 3 or 4 words.
- The name of the chat should be professional and should not be too casual.
"""

# Hint messages for different types of web pages
DETAIL_MODE_HINT = "IMPORTANT: This content is a PRODUCT DETAIL PAGE (PDP). Extract exactly 1 rich product."
LISTING_MODE_HINT = "IMPORTANT: This content is a LISTING. Extract distinct items and ensure each product_url is a PDP."

         
# Utility Functions Section
         
async def generate_name_for_chat(query: str) -> str:
    """
    Generate a descriptive name for the chat session based on the user's query.
    
    Args:
        query: The user's search query
        
    Returns:
        A short, professional name for the chat session
    """
    try:
        client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": SYSTEM_MSG2},
                {"role": "user", "content": query}
            ]
        )
        return response.choices[0].message.content
    except Exception as e:
        print(e, "error")
        raise e


async def generate_report(products: List[Dict[str, Any]]) -> str:
    """
    Generate a comprehensive comparison report for the given products.
    
    Args:
        products: List of product dictionaries to analyze
        
    Returns:
        JSON string containing the comparison report
    """
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        response_format= {"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_MSG1},
            {"role": "user", "content": json.dumps(products)}
        ]
    )
    return response.choices[0].message.content

def is_pdp(url: str) -> bool:
    """
    Determine if a URL is a Product Detail Page (PDP).
    
    Args:
        url: The URL to check
        
    Returns:
        True if the URL matches PDP patterns, False otherwise
    """
    host = urlparse(url).netloc.replace("www.", "")
    for dom, pat in PDP_PATTERNS.items():
        if dom in host and pat.search(url):
            return True
    return False

def retailer_of(url: str) -> str:
    """
    Extract the retailer domain from a URL.
    
    Args:
        url: The URL to analyze
        
    Returns:
        The domain name without 'www.' prefix
    """
    return urlparse(url).netloc.replace("www.", "")

def find_target_pdps_in_html(raw: str, base: str) -> List[str]:
    """
    Extract Target Product Detail Page (PDP) links from HTML content.
    
    This function searches for Target product URLs (/p/...) in category pages
    using both DOM parsing and regex fallback methods.
    
    Args:
        raw: Raw HTML content from the webpage
        base: Base URL for resolving relative links
        
    Returns:
        List of unique, normalized Target PDP URLs
    """
    out = []

    # Method 1: Parse DOM and extract href attributes
    try:
        soup = BeautifulSoup(raw, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            # Convert relative URLs to absolute
            if not TARGET_ABS.search(href):
                href = urljoin("https://www.target.com", href)
            # Check if it matches Target PDP pattern
            if TARGET_PDP_RX.search(href):
                out.append(href.split("?")[0])  # Remove query parameters
    except Exception:
        pass

    # Method 2: Regex fallback for text content
    if not out:
        rx = re.compile(r"https?://www\.target\.com/p/[^\s\"')]+")
        out = rx.findall(raw)

    # Step 3: De-duplicate and normalize URLs
    uniq = []
    seen = set()
    for u in out:
        u = u.split("?")[0]  # Remove query parameters
        if u not in seen and TARGET_PDP_RX.search(u):
            uniq.append(u)
            seen.add(u)
    return uniq

def parse_target_structured(raw: str) -> Dict[str, Any]:
    """
    Best-effort parse of Target’s on-page JSON (ld+json, Redux-like blobs).
    Returns a lightweight dict with fields we care about to assist the LLM.
    """
    info: Dict[str, Any] = {}
    soup = None
    try:
        soup = BeautifulSoup(raw, "html.parser")
    except Exception:
        return info

    # JSON-LD blocks
    for tag in soup.find_all("script", {"type": "application/ld+json"}):
        try:
            data = json.loads(tag.string or "{}")
        except Exception:
            continue

        # Some pages wrap in a list
        candidates = data if isinstance(data, list) else [data]
        for d in candidates:
            if not isinstance(d, dict):
                continue
            # Product schema
            if d.get("@type") == "Product":
                info.setdefault("title", d.get("name"))
                agg = d.get("aggregateRating") or {}
                info.setdefault("rating_value", agg.get("ratingValue"))
                info.setdefault("rating_count", agg.get("reviewCount") or agg.get("ratingCount"))
                offers = d.get("offers") or {}
                if isinstance(offers, list) and offers:
                    offers = offers[0]
                if isinstance(offers, dict):
                    info.setdefault("price_text", offers.get("price"))
                    info.setdefault("price_currency", offers.get("priceCurrency"))
                    info.setdefault("availability", offers.get("availability"))
                imgs = d.get("image")
                if isinstance(imgs, list):
                    info.setdefault("image_urls", imgs)
                elif isinstance(imgs, str):
                    info.setdefault("image_urls", [imgs])

    # Look for Redux/state blobs that include technical specs
    # Common key names observed: "product", "bullet_points", "attributes", "specifications", "tcin", "dpci"
    for tag in soup.find_all("script"):
        txt = (tag.string or "").strip()
        if not txt or ("{") not in txt:
            continue
        if any(k in txt for k in ["specifications", "bullet", "attributes", "tcin", "dpci", "price"]):
            # Try to extract the largest JSON object
            start = txt.find("{")
            end = txt.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    blob = json.loads(txt[start:end+1])
                    # naive walk for useful bits
                    def walk(o):
                        if isinstance(o, dict):
                            # price
                            for k in ["current_retail", "price", "formatted_current_price"]:
                                if k in o and "price_text" not in info:
                                    v = o[k]
                                    info["price_text"] = str(v)
                            # specs
                            for k in ["specifications", "attributes", "bullets", "bullet_points"]:
                                if k in o:
                                    specs = {}
                                    v = o[k]
                                    if isinstance(v, dict):
                                        for kk, vv in v.items():
                                            specs[str(kk)] = str(vv)
                                    elif isinstance(v, list):
                                        for item in v:
                                            if isinstance(item, dict) and "name" in item and "value" in item:
                                                specs[str(item["name"])] = str(item["value"])
                                            elif isinstance(item, str):
                                                # key: value lines
                                                if ":" in item:
                                                    kk, vv = item.split(":", 1)
                                                    specs[kk.strip()] = vv.strip()
                                    if specs:
                                        info.setdefault("specifications", specs)
                            # ids
                            for k in ["tcin", "dpci", "upc", "model"]:
                                if k in o and k not in info:
                                    info[k] = str(o[k])
                            # rating
                            for k in ["average_rating", "rating", "rating_value"]:
                                if k in o and "rating_value" not in info:
                                    try:
                                        info["rating_value"] = float(o[k])
                                    except Exception:
                                        pass
                            for k in ["total_reviews", "rating_count", "review_count"]:
                                if k in o and "rating_count" not in info:
                                    try:
                                        info["rating_count"] = int(o[k])
                                    except Exception:
                                        pass
                            for v in o.values():
                                walk(v)
                        elif isinstance(o, list):
                            for it in o:
                                walk(it)
                    walk(blob)
                except Exception:
                    pass

    # Normalize some fields
    if "tcin" in info and "sku" not in info:
        info["sku"] = info["tcin"]
    return info

def build_llm_prompt(raw: str, source_url: str, assist: Optional[Dict[str, Any]] = None, detail_hint: bool = False) -> str:
    """
    Build a comprehensive prompt for the LLM to extract product data from web content.
    
    Args:
        raw: Raw web page content (HTML/text)
        source_url: Original URL of the webpage
        assist: Optional structured data hints (from parse_target_structured)
        detail_hint: Whether this is a product detail page (True) or listing (False)
        
    Returns:
        Formatted prompt string for the LLM containing all necessary context
    """
    # Choose appropriate hint based on page type
    hint = DETAIL_MODE_HINT if detail_hint else LISTING_MODE_HINT
    
    # Convert assistance data to JSON string
    assist_str = json.dumps(assist or {}, ensure_ascii=False)
    
    # Build the complete prompt with all necessary sections
    return f"""SOURCE_URL: {source_url}

JSON_SCHEMA:
{json.dumps(PRODUCTS_SCHEMA)}

ASSIST_STRUCTURED_HINTS:
{assist_str}

HINTS:
{hint}

RAW_WEB_PAGE:
{raw[:200000]}"""  # Limit content to prevent context overflow

async def call_llm(prompt: str, model: str = "gpt-4o-mini") -> Dict[str, Any]:
    """
    Call the LLM to extract structured product data from web content.
    
    Args:
        prompt: The formatted prompt containing web content and instructions
        model: The LLM model to use for extraction
        
    Returns:
        Validated JSON dictionary containing extracted product data
        
    Raises:
        Exception: If LLM call fails or JSON validation fails
    """
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    # Make API call with JSON response format
    resp = await client.chat.completions.create(
        model="gpt-5-mini",
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_MSG},
            {"role": "user", "content": prompt},
        ],
    )
    
    # Parse and validate the response
    data = json.loads(resp.choices[0].message.content)
    Draft202012Validator(PRODUCTS_SCHEMA).validate(data)
    return data

def filter_only_pdps(products: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Filter product list to include only products with Product Detail Page URLs.
    
    Args:
        products: List of product dictionaries
        
    Returns:
        Filtered list containing only products with valid PDP URLs
    """
    out = []
    for p in products:
        u = p.get("product_url") or ""
        if is_pdp(u):
            out.append(p)
    return out



import re
from urllib.parse import urlsplit

def replace_urls_with_product_and_image_links(
    text: str,
    product_base: str = "https://amzn.com/url{}",
    image_base: str = "https://amzn.com/img/url{}",
    exempt_prefixes: tuple = (),
    product_counter: int = 0,
    image_counter: int = 0,
):
    """
    Replace URLs in text with unique placeholders to standardize product and image links.
    
    This function performs intelligent URL replacement to create consistent link patterns
    while maintaining URL mappings for later restoration.
    
    Args:
        text: Input text containing URLs to be replaced
        product_base: Template for product URL replacements (e.g., "https://amzn.com/url{}")
        image_base: Template for image URL replacements (e.g., "https://amzn.com/img/url{}")
        exempt_prefixes: Tuple of URL prefixes to leave untouched
        product_counter: Starting counter for product URLs (for uniqueness across calls)
        image_counter: Starting counter for image URLs (for uniqueness across calls)
        
    Returns:
        Tuple containing:
        - new_text: Text with all replacements applied
        - mappings_list: List of [replacement_url, original_url] pairs
        - final_product_counter: Updated product counter
        - final_image_counter: Updated image counter
        
    Rules:
        - Image URLs (with image extensions) -> image_base.format(i)
        - Non-image URLs -> product_base.format(j)
        - Same original URL always maps to the same replacement
        - URLs starting with exempt_prefixes are left untouched
        - Trailing punctuation like '),.;:!?]' is preserved
    """
    # Robust URL matcher for http/https inside natural text
    url_re = re.compile(r'\bhttps?://[^\s<>()"\']+', re.IGNORECASE)
    TRAILING_PUNCT = set('),.;:!?]')

    # Common image file extensions for detection
    IMAGE_EXTS = (
        ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp",
        ".svg", ".tif", ".tiff", ".avif", ".heic", ".heif", ".jfif"
    )

    def _is_image_url(u: str) -> bool:
        """Determine if a URL points to an image based on file extension."""
        # Strip query/fragment and check only the path
        path = urlsplit(u).path.lower()
        return any(path.endswith(ext) for ext in IMAGE_EXTS)

    # Mapping table for all URLs (both image and non-image)
    mapping: dict[str, str] = {}
    pairs: list[list[str, str]] = []

    # Use the passed counter values to maintain uniqueness
    current_product_counter = product_counter
    current_image_counter = image_counter

    def _repl(m: re.Match) -> str:
        """Replacement function for each URL match."""
        nonlocal current_product_counter, current_image_counter
        token = m.group(0)

        # Separate trailing punctuation that's often attached to URLs in text
        url = token
        trailing = ""
        while url and url[-1] in TRAILING_PUNCT:
            trailing = url[-1] + trailing
            url = url[:-1]

        # Skip URLs that match exempt prefixes
        if url.startswith(exempt_prefixes):
            return url + trailing

        # Generate or reuse replacement URL
        if url not in mapping:
            if _is_image_url(url):
                # This is an image URL
                current_image_counter += 1
                repl_url = image_base.format(current_image_counter)
            else:
                # This is a product/general URL
                current_product_counter += 1
                repl_url = product_base.format(current_product_counter)
            
            # Store the mapping
            mapping[url] = repl_url
            pairs.append([repl_url, url])  # [replacement, original]
        else:
            # Reuse existing replacement
            repl_url = mapping[url]

        return repl_url + trailing

    # Apply all URL replacements
    new_text = url_re.sub(_repl, text)
    return new_text, pairs, current_product_counter, current_image_counter



def apply_url_mappings_to_products(products: list[dict], mappings: list[list[str, str]]) -> list[dict]:
    """
    Apply URL mappings to restore original URLs in product data.
    
    This function takes products with placeholder URLs and restores the original URLs
    using the mapping table created during URL replacement.
    
    Args:
        products: List of product dictionaries with placeholder URLs
        mappings: List of [replacement_url, original_url] pairs from URL replacement
        
    Returns:
        List of product dictionaries with original URLs restored
        
    Note:
        - Replaces 'product_url' and 'image_urls' values where mappings exist
        - Only processes the first image URL in the image_urls array
        - Leaves other product data unchanged
    """
    # Convert mappings list to dictionary for quick lookups
    mapping_dict = dict(mappings)

    updated_products = []
    for product in products:
        # Create a copy to avoid modifying the original
        new_product = product.copy()

        # Restore original product_url if replacement exists in mappings
        if "product_url" in new_product and new_product["product_url"] in mapping_dict:
            # Find the mapping that contains this product URL
            new_product["product_url"] = next((mapping for mapping in mappings if product['product_url'] in mapping), None )
            new_product["product_url"] = new_product["product_url"][1]  # Get original URL
        
        # Restore original image URLs
        if "image_urls" in new_product:
            if(len(new_product["image_urls"]) > 0):
                # Find the mapping for the first image URL
                new_product["image_urls"] = next((mapping for mapping in mappings if new_product['image_urls'][0] in mapping), None )
                new_product["image_urls"] = [new_product["image_urls"][1]]  # Restore as single-item list
            else:
                # Keep empty array if no images
                new_product["image_urls"] = []

        updated_products.append(new_product)

    return updated_products


def combine_products_from_sites(products_from_each_site: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """
    Strategically combine products from multiple retailers to create a diverse result set.
    
    This function ensures representation from each retailer while maintaining variety
    and limiting the total number of products shown to the user.
    
    Args:
        products_from_each_site: Dictionary mapping retailer names to their product lists
        
    Returns:
        List of exactly 5 products (when possible) with balanced retailer representation
        
    Strategy:
        1. Take exactly one product from each retailer (guaranteed representation)
        2. Randomly select 2 additional products from remaining inventory
        3. Fill to 5 total products if available
        4. Randomly shuffle final selection
        5. Return all remaining products as additional inventory
    """
    retailers = list(products_from_each_site.keys())
    selected_products = []

    # Step 1: Guarantee at least one product from each retailer
    for retailer in retailers:
        products = products_from_each_site[retailer]
        print(len(products), f"products from {retailer} here")
        if products:  # Ensure products are available
            # Take the first product from this retailer
            selected_products.append(products[0])

    # Step 2: Create pool of remaining products for additional selection
    remaining_pool = []
    for retailer in retailers:
        products = products_from_each_site[retailer]
        if len(products) > 1:  # Skip the first product (already selected)
            remaining_pool.extend(products[1:])

    # Step 3: Randomly select 2 more products from remaining pool
    if len(remaining_pool) >= 2:
        additional_products = random.sample(remaining_pool, 2)
        selected_products.extend(additional_products)
        # Remove selected products from remaining pool
        remaining_pool = [p for p in remaining_pool if p not in additional_products]
    elif len(remaining_pool) == 1:
        # Take the single remaining product
        selected_products.extend(remaining_pool)
    # If no remaining products, we'll have only the guaranteed one from each retailer

    # Step 4: Fill up to 5 products if we don't have enough
    while len(selected_products) < 5:
        # Try to get more products from retailers that have them
        for retailer in retailers:
            products = products_from_each_site[retailer]
            # Find products not already selected
            used_indices = set()
            for selected in selected_products:
                if selected in products:
                    used_indices.add(products.index(selected))

            # Get products that haven't been selected yet
            available_products = [p for i, p in enumerate(products) if i not in used_indices]
            if available_products:
                selected_products.append(random.choice(available_products))
                break

    # Step 5: Shuffle the final selection for variety
    random.shuffle(selected_products)
    print(len(selected_products), "selected_products here")
    
    # Step 6: Add remaining products to the end for "show more" functionality
    selected_products.extend(remaining_pool)
    print(len(selected_products), "final_products here")
    
    return selected_products

