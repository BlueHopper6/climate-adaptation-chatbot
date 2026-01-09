# Clite: The Climate Adaptation Chatbot

Clite is an RAG-powered AI agent designed to bridge the gap between scientific climate reports and real-time adaptation needs


## Features
- **RAG (Retrieval Augmented Generation):** Consults IPCC AR6 Reports for scientific grounding
- **Real-Time Weather:** Uses Open-Meteo API for live temperature and air quality data
- **Web Search:** Uses DuckDuckGo to find recent news (post-2022 events)


## Setup
1. Clone the repo.
2. Install dependencies from `requirements.md` using `pip install`
3. Install Ollama and pull the model: `ollama pull qwen2.5:7b` (or your preferred model)
4. Generate the database: `python generate_embeddings.py`
5. Run the app: `streamlit run main.py`