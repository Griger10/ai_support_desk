from ai_support_desk.files.documents.document_extraction import DocumentExtractor
from ai_support_desk.files.documents.docx_extraction import DocxDocumentExtractor
from ai_support_desk.files.documents.pdf_extraction import PdfExtractionPolicy, PdfDocumentExtractor
from ai_support_desk.files.documents.text_extractor import TextDocumentExtractor


def build_default_document_extractor(
    pdf_policy: PdfExtractionPolicy | None = None,
) -> DocumentExtractor:
    return DocumentExtractor(
        extractors=(
            TextDocumentExtractor(),
            PdfDocumentExtractor(policy=pdf_policy),
            DocxDocumentExtractor(),
        )
    )
