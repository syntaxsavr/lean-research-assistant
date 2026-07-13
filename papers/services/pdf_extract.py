from pypdf import PdfReader

from . import metrics


# external tool 1: pdf reader, pulls the plain text out of the upload
def extract(paper):
    with metrics.measure("pdf_extract"):
        reader = PdfReader(paper.file.path)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    paper.raw_text = text
    if not paper.title:
        for line in text.split("\n"):
            line = line.strip()
            if len(line) > 10:
                paper.title = line[:200]
                break
        else:
            paper.title = paper.file.name
    paper.status = "extracted"
    paper.save()
