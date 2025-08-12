import asyncio
import logging
from ai_layer.rag.config_loader import load_config
from ai_layer.rag.retrieval.retriever import RAGRetriever
from ai_layer.rag.generation.generator import RAGGenerator

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def run_rag_pipeline():
    """
    Run the retrieval + generation pipeline in an interactive loop.
    """
    config = load_config()

    retriever = RAGRetriever(config)
    generator = RAGGenerator(config=config)  # Pass full config dict here

    print("Welcome to LagosMum AI RAG! Type 'exit' to quit.")

    while True:
        query = input("\nEnter your query: ")
        if query.strip().lower() == "exit":
            logger.info("Shutting down RAG pipeline.")
            break
        if not query.strip():
            logger.warning("Empty query received.")
            continue

        try:
            # Step 1: Retrieval
            matches = await retriever.retrieve(query)
            if not matches:
                print("No results found.")
                continue

            # Step 2: Generation
            answer = await generator.generate(query, matches)

            print("\nGenerated Answer:")
            print(answer)
            print("-" * 40)

        except Exception as e:
            logger.exception(f"Error running RAG pipeline for query '{query}': {e}")


if __name__ == "__main__":
    asyncio.run(run_rag_pipeline())
