import os
from pypdf import PdfReader
# from langchain.text_splitter import CharacterTextSplitter
from langchain_text_splitters import CharacterTextSplitter
import chromadb
import ollama

# Step 2.1: Read all PDFs in the "data" folder
data_folder = "data"
all_texts = []

for filename in os.listdir(data_folder):
    if filename.endswith(".pdf"):
        pdf_path = os.path.join(data_folder, filename)
        print(f"Reading {pdf_path}...")
        reader = PdfReader(pdf_path)
        text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        if text.strip():
            all_texts.append(text)

print(f"Loaded {len(all_texts)} PDFs.")

# Step 2.2: Split each PDF into chunks (1000 chars per doc)
text_splitter = CharacterTextSplitter(
    separator="\n",
    chunk_size=1000,
    chunk_overlap=100
)

documents = []
for doc_text in all_texts:
    chunks = text_splitter.split_text(doc_text)
    documents.extend(chunks)

print(f"Total documents created: {len(documents)}")

# Step 2.3: Store in ChromaDB
client = chromadb.PersistentClient(path="./mydb/")
collection = client.get_or_create_collection(name="climate_docs")

for i, doc in enumerate(documents):
    response = ollama.embed(model="nomic-embed-text:latest", input=doc)
    embeddings = response["embeddings"]
    collection.add(
        ids=[str(i)],
        embeddings=embeddings,
        documents=[doc]
    )

print("All documents added to ChromaDB")
