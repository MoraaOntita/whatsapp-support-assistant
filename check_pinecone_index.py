import os
from dotenv import load_dotenv
from pinecone import Pinecone

load_dotenv()

PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
INDEX_NAME = os.getenv("PINECONE_INDEX_NAME")

pc = Pinecone(api_key=PINECONE_API_KEY)

if INDEX_NAME not in pc.list_indexes().names():
    print(f"❌ Index '{INDEX_NAME}' NOT FOUND.")
else:
    index = pc.Index(INDEX_NAME)
    stats = index.describe_index_stats()
    vector_count = stats['total_vector_count']
    print(f"Index '{INDEX_NAME}' contains {vector_count} vectors.")
