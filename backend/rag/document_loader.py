from pathlib import Path
import pymupdf


def load_pdf(file_path):
    path = Path(file_path)
    documents = []
    with pymupdf.open(path) as pdf:
        for number, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()
            if text:
                documents.append({
                    "text": text,
                    "metadata": {"source": path.name, "page": number}
                })
    return documents


def load_multiple_pdfs(folder_path):
    documents = []
    for path in sorted(Path(folder_path).iterdir()):
        if path.is_file() and path.suffix.lower() == ".pdf":
            try:
                documents.extend(load_pdf(path))
            except (OSError, RuntimeError, ValueError) as error:
                print(f"Error processing {path.name}: {error}")
    return documents
