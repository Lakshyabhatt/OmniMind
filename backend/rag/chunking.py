from langchain_text_splitters import RecursiveCharacterTextSplitter


def split_documents(documents, chunk_size=1000, chunk_overlap=200):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap,
        length_function=len, separators=["\n\n", "\n", " ", ""]
    )
    chunks = []
    for document in documents:
        parts = splitter.split_text(document["text"])
        for i, part in enumerate(parts, start=1):
            chunks.append({
                "text": part,
                "metadata": {**document["metadata"], "chunk_id": i}
            })
    return chunks
