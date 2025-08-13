import os
from dotenv import load_dotenv
from pinecone import Pinecone

load_dotenv()

API_KEY = os.getenv("PINECONE_API_KEY")
ENV = os.getenv("PINECONE_ENVIRONMENT")
INDEX_NAME = os.getenv("PINECONE_INDEX_NAME")

# Create a Pinecone client instance
pc = Pinecone(api_key=API_KEY)

# Connect to your index
index = pc.Index(INDEX_NAME)

# Delete all vectors by using the new API
index.delete(delete_all=True)

print(f"All vectors deleted from Pinecone index '{INDEX_NAME}'.")
