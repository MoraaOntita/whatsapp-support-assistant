import asyncio
import logging

from ai_layer.rag.config_loader import load_config
from ai_layer.rag.retrieval.retriever import LagosMumsRetriever
from ai_layer.rag.generation.generator import RAGGenerator

from dotenv import load_dotenv
load_dotenv()


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def run_rag_pipeline():
    config = load_config()

    query_rewriter = None
    reranker = None
    context_expander = None

    retriever = LagosMumsRetriever(
        config=config,
        query_rewriter=query_rewriter,
        reranker=reranker,
        context_expander=context_expander
    )
    generator = RAGGenerator(config=config)

    print("Welcome to LagosMum AI RAG! Type 'exit' to quit.")

    while True:
        query = input("\nEnter your query: ").strip()
        if query.lower() == "exit":
            logger.info("Shutting down RAG pipeline.")
            break
        if not query:
            logger.warning("Empty query received.")
            print("Please enter a non-empty query.")
            continue

        try:
            matches = await retriever.retrieve(query)
            if not matches:
                print("No results found.")
                continue

            # Enable streaming by setting use_streaming=True
            answer = await generator.generate(query, matches, use_streaming=True)

            print("\nGenerated Answer:")
            print(answer)
            print("-" * 40)

        except Exception as e:
            logger.exception(f"Error running RAG pipeline for query '{query}': {e}")
            print(f"An error occurred: {e}")

if __name__ == "__main__":
    asyncio.run(run_rag_pipeline())