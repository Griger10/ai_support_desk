class FileValidationError(RuntimeError):
    pass


class FilePathError(FileValidationError):
    pass


class FileTypeError(FileValidationError):
    pass


class FileSizeError(FileValidationError):
    pass


class FileContentError(FileValidationError):
    pass


class FileArchiveError(FileValidationError):
    pass


class TemporaryFileStorageError(RuntimeError):
    pass


class DocumentExtractionError(RuntimeError):
    pass


class UnsupportedDocumentFormatError(DocumentExtractionError):
    pass


class DocumentReadError(DocumentExtractionError):
    pass


class EmptyDocumentError(DocumentExtractionError):
    pass


class EncryptedDocumentError(DocumentExtractionError):
    pass


class DocumentLimitError(DocumentExtractionError):
    pass


class TableExtractionError(RuntimeError):
    pass


class UnsupportedTableFormatError(TableExtractionError):
    pass


class TableReadError(TableExtractionError):
    pass


class EmptyTableError(TableExtractionError):
    pass


class TableLimitError(TableExtractionError):
    pass


class TableSheetError(TableExtractionError):
    pass


class DocumentAIContextError(RuntimeError):
    pass


class DocumentContextTooLargeError(DocumentAIContextError):
    pass


class DocumentContentAnalyzerError(RuntimeError):
    pass


class DocumentAnalysisRefusalError(DocumentContentAnalyzerError):
    pass


class IncompleteDocumentAnalysisError(DocumentContentAnalyzerError):
    pass


class InvalidDocumentAnalysisError(DocumentContentAnalyzerError):
    pass


class DocumentAIServiceError(RuntimeError):
    pass


class DocumentAIInputError(DocumentAIServiceError):
    pass


class DocumentAIPreparationError(DocumentAIServiceError):
    pass


class DocumentAIModelError(DocumentAIServiceError):
    pass


class DocumentChunkingError(DocumentAIContextError):
    pass


class DocumentSelectionError(DocumentChunkingError):
    pass


class TooManyDocumentChunksError(DocumentChunkingError):
    pass


class ImagePreparationError(RuntimeError):
    pass


class UnsupportedImageFormatError(ImagePreparationError):
    pass


class ImageQualityError(ImagePreparationError):
    pass


class ImageContentAnalyzerError(RuntimeError):
    pass


class ImageAnalysisRefusalError(ImageContentAnalyzerError):
    pass


class IncompleteImageAnalysisError(ImageContentAnalyzerError):
    pass


class InvalidImageAnalysisError(ImageContentAnalyzerError):
    pass


class UploadedFileStorageError(RuntimeError):
    pass


class UploadedFileNameError(UploadedFileStorageError):
    pass


class UploadedFileEmptyError(UploadedFileStorageError):
    pass


class UploadedFileSizeError(UploadedFileStorageError):
    pass
