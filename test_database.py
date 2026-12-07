
from database import initialize_database, search_sources, get_source

def main():
    initialize_database()

    print("=" * 50)
    print("     ACADEMIC TEACHING SUPPORT TOOL")
    print("=" * 50)
    print("Ask questions about your academic materials.")
    print("Type 'exit' to quit.\n")

    while True:
        question = input("You: ").strip()

        if question.lower() in ["exit", "quit"]:
            print("Goodbye!")
            break

        if not question:
            print("Please enter a question.")
            continue

        results = search_sources(question)

        if not results:
            print("\nAssistant: I couldn't find relevant material.\n")
            continue

        print("\nRelevant academic materials:")

        for source in results:
            print(f"\nTitle: {source['title']}")
            print(f"Course: {source['course']}")
            print(f"Content: {source['content']}")

        print("\n" + "-" * 50)


if __name__ == "__main__":
    main()
