import os
import logging
from typing import List
from openai import OpenAI
import asyncio
from dotenv import load_dotenv

# Import your retriever
from ai_layer.retrieval.retriever import RAGRetriever

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class Generator:
    def __init__(self, openai_api_key: str = None, model: str = "gpt-4.1-mini"):
        self.client = OpenAI(api_key=openai_api_key or os.getenv("OPENAI_API_KEY"))
        self.model = model

    async def generate_answer(self, query: str, retrieved_texts: List[str]) -> str:
        context = "\n\n---\n\n".join(retrieved_texts)

        prompt = (
            f"You are a helpful assistant. Use the following context to answer the question.\n\n"
            f"Context:\n{context}\n\n"
            f"Question: {query}\n\n"
            f"Answer:"
        )

        logger.info("Sending prompt to OpenAI for generation...")

        response = await asyncio.to_thread(
            self.client.chat.completions.create,
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_completion_tokens=512,
        )


        answer = response.choices[0].message.content.strip()
        logger.info("Generation complete.")
        return answer


async def main():
    retriever = RAGRetriever()
    generator = Generator()

    print("Welcome to LagosMum AI RAG! Type your query and press Enter. Type 'exit' to quit.")

    while True:
        query = input("\nEnter your query: ").strip()
        if query.lower() == "exit":
            print("Goodbye!")
            break
        if not query:
            print("Please enter a non-empty query.")
            continue

        matches = await retriever.retrieve(query)
        retrieved_texts = [m.metadata.get("text", "") for m in matches if m.metadata and "text" in m.metadata]

        if not retrieved_texts:
            print("No relevant context found. Try rephrasing your query.")
            continue

        answer = await generator.generate_answer(query, retrieved_texts)
        print("\nGenerated answer:\n", answer)


if __name__ == "__main__":
    asyncio.run(main())
