from ai_support_desk.files.document_extraction import DocumentExtractor
from ai_support_desk.files.docx_extraction import DocxDocumentExtractor
from ai_support_desk.files.pdf_extraction import PdfExtractionPolicy, PdfDocumentExtractor
from ai_support_desk.files.text_extractor import TextDocumentExtractor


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
