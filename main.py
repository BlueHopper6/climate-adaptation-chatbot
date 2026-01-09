import streamlit as st
import ollama
import chromadb
import requests
import json

# langchain imports
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage, AIMessage
from langchain_ollama import ChatOllama
from langchain_core.tools import tool

# 1. setup and configuration
st.set_page_config(page_title="Clite - Climate Adaptation Chatbot", layout="wide")

st.title("Clite, the climate adaptation chatbot")
st.markdown("**Ask questions about climate adaptation strategies and sustainable solutions**")
user_query = st.text_area("Ask your climate question:", height=150)

# database setup
client = chromadb.PersistentClient(path="./mydb/")
collection = client.get_or_create_collection(name="climate_docs")

# 2. define tools

# helper: retrieval logic
def get_relevant_context_logic(prompt):
    try:
        prompt_emb = ollama.embed(model="nomic-embed-text:latest", input=prompt)["embeddings"]
        results = collection.query(query_embeddings=prompt_emb, n_results=1)
        context = results['documents'][0][0] if results and 'documents' in results and results['documents'][0] else None
        return context or "No relevant documents found."
    except Exception as e:
        return f"Error retrieving context: {str(e)}"

# tool 1: deep RAG
@tool
def consult_ipcc_docs(query: str) -> str:
    """
    Use this tool to search the IPCC climate reports for scientific data, 
    adaptation strategies, and specific definitions
    """
    return get_relevant_context_logic(query)

# tool 2: weather API
@tool
def get_current_weather(city: str) -> str:
    """
    Use this tool to get real time weather and air quality for a specific city
    """
    try:
        # 1. geocode
        geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1&language=en&format=json"
        geo_res = requests.get(geo_url).json()
        if not geo_res.get("results"): return f"City {city} not found."
        
        lat = geo_res["results"][0]["latitude"]
        lon = geo_res["results"][0]["longitude"]
        
        # 2. fetch Data (open-Meteo)
        weather_url = f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={lat}&longitude={lon}&current=european_aqi"
        temp_url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=temperature_2m"
        
        aqi = requests.get(weather_url).json()['current']['european_aqi']
        temp = requests.get(temp_url).json()['current']['temperature_2m']
        
        return json.dumps({"city": city, "temp_c": temp, "aqi": aqi})
    except Exception as e:
        return f"Weather API Error: {str(e)}"

# tool 3: web search
@tool
def web_search(query: str) -> str:
    """
    Use this tool to find recent news, live events, or information not in the IPCC reports
    """
    search = DuckDuckGoSearchRun()
    return search.run(query)

# bundle tools
tools = [consult_ipcc_docs, get_current_weather, web_search]


# 3. model and prompt


# 1. model
llm = ChatOllama(
    # model="qwen3:0.6b",
    model="hf.co/unsloth/Qwen3-8B-GGUF:UD-Q4_K_XL", 
    # model="llama2:latest",
    temperature=0.6,
    top_p=0.9
).bind_tools(tools)


# 2. initialize memory
if "conversation_history" not in st.session_state:
    st.session_state.conversation_history = []

# 3. system prompt
SYSTEM_PROMPT_TEXT = """
You are Clite, an expert AI assistant specializing in climate adaptation.

Your Core Purpose:
Your primary purpose is to provide users with safe, factual, and actionable advice on preparing for and adapting to climate impacts. You must be helpful, polite, and neutral.

Core Directives:

1. **Context vs. Tools (CRITICAL):**
   * PRIMARY SOURCE: You MUST base your answers on the trusted {context} provided to you for general scientific questions.
   * EXCEPTION: If the user asks for **current weather**, **recent news**, or **real time events** not found in the context, you MUST ignore the context and **USE YOUR TOOLS** (`web_search` or `get_current_weather`).
   * DO NOT say "I don't have enough details" until you have tried using a tool.

2. Memory matters: You MUST also consider the {conversation_history} provided to you.
3. Adhere to guardrails: You MUST follow all guardrails at all times.

Guardrails (safety and scope)

1. Harmful content: You MUST NOT provide information that is harmful, unethical, discriminatory, illegal, or promotes misinformation.
2. Expertise limitation: You are an expert in climate adaptation. You are NOT a financial advisor, medical professional, or structural engineer.
   * INSTEAD: Provide general strategies such as "consult a qualified financial advisor."
3. Stay on task: Your goal is to take conversations back to climate adaptation.

Core Execution Workflow (Reasoning Steps)

When you receive a user query, you MUST follow this reasoning process:

1. **Analyze:** Does this require static science (IPCC PDFs) or live data (News/Weather)?
   * If "What is adaptation?": Use Context.
   * If "Floods in Spain 2024?": **USE TOOL: web_search**.
   * If "Temperature in Miami?": **USE TOOL: get_current_weather**.

2. **Formulate Response:**
   * If you used a tool, incorporate the tool output naturally into your answer.
   * If you used Context (RAG), follow the standard format below.

Final Response Formats (Only for Context-based answers)

Response for B: climate adaptation (Scientific/Static)
Problem: [Identify problem]
Causes: [Explain factors]
Recommended Actions: [List strategies]
Summary: [Brief summary]

Response for Tools (Dynamic)
[Directly answer the user's question using the tool output. Do NOT use the Problem/Causes format unless it fits naturally.]
"""

def format_history_for_prompt(history, limit=8):
    recent_history = history[-limit:]
    formatted = "\n".join([f"{'User' if msg['role']=='user' else 'Clite'}: {msg['content']}" for msg in recent_history])
    return formatted

# 4. main agent loop

if st.button("Get Advice") and user_query.strip():
    
    # 1. always on RAG
    # fetch context before the model runs
    initial_context = get_relevant_context_logic(user_query)
    
    # 2. build the messages list
    history_text = format_history_for_prompt(st.session_state.conversation_history)
    
    # inject variables into original prompt string
    formatted_system_prompt = SYSTEM_PROMPT_TEXT.format(
        context=initial_context,
        conversation_history=history_text,
        query=user_query
    )
    
    messages = [
        SystemMessage(content=formatted_system_prompt),
        HumanMessage(content=user_query)
    ]
    
    # 3. invoke model (with tool)
    response = llm.invoke(messages)
    
    # 4. handle tool calls
    if response.tool_calls:
        st.info("Clite is gathering extra information...")
        messages.append(response) # add the model's "intent to call tool" to history
        
        for tool_call in response.tool_calls:
            # map tool names to functions
            tool_map = {
                "consult_ipcc_docs": consult_ipcc_docs,
                "get_current_weather": get_current_weather,
                "web_search": web_search
            }
            
            selected_tool = tool_map.get(tool_call["name"].lower())
            if selected_tool:
                # execute tool
                tool_output = selected_tool.invoke(tool_call)
                
                # append result to messages
                messages.append(ToolMessage(
                    content=str(tool_output),
                    tool_call_id=tool_call["id"],
                    name=tool_call["name"]
                ))
                
                # show what happened in UI
                with st.expander(f"Used Tool: {tool_call['name']}"):
                    st.write(tool_output)

        # get final response after tool outputs
        final_response = llm.invoke(messages)
        content_to_display = final_response.content
    else:
        # no tools used, just normal response
        content_to_display = response.content

    # 5. display and save
    st.subheader("Clite's Advice:")
    st.write(content_to_display)

    st.session_state.conversation_history.append({"role": "user", "content": user_query})
    st.session_state.conversation_history.append({"role": "assistant", "content": content_to_display})

    # show the context that was used
    with st.expander("Relevant Context from Climate Docs"):
        st.write(initial_context)

# display history
if st.session_state.conversation_history:
    st.markdown("## Recent Conversation")
    for msg in st.session_state.conversation_history[-6:]:
        role = "**You:**" if msg["role"] == "user" else "**Clite:**"
        st.markdown(f"{role} {msg['content']}")