from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_support_desk.chat import ChatService, RedisSessionClient
from ai_support_desk.conversation import ConversationSummaryService
from ai_support_desk.files.document_ai_service import DocumentAIService
from ai_support_desk.files.documents.default_document_extractor import (
    build_default_document_extractor,
)
from ai_support_desk.files.documents.document_ai_context import (
    DocumentContextPreparer,
    TableContextPreparer,
)
from ai_support_desk.files.documents.document_chunking import (
    DocumentChunkPreparer,
    DocumentChunkingPolicy,
)
from ai_support_desk.files.documents.document_content_analyzer import DocumentContentAnalyzer
from ai_support_desk.files.documents.large_document_analyzer import (
    LargeDocumentAnalyzer,
    LargeDocumentAnalysisPolicy,
)
from ai_support_desk.files.images.image_content_analyzer import ImageContentAnalyzer
from ai_support_desk.files.images.preparation import ImageInputPreparer, ImagePreparationPolicy
from ai_support_desk.files.tables.default_table_extractor import build_default_table_extractor
from ai_support_desk.files.tables.table_analysis import TableAnalyzer
from ai_support_desk.files.tables.table_extraction import TableExtractionPolicy
from ai_support_desk.files.temporary_storage import TemporaryFileStorage
from ai_support_desk.files.upload_storage import UploadedFileStorage
from ai_support_desk.files.validation import FileValidationPolicy, FileValidator
from ai_support_desk.history import SlidingWindowHistory, TokenCounter
from ai_support_desk.llm import LLMClient
from ai_support_desk.llm.cost import LLMCostEstimator
from ai_support_desk.observability.llm import LLMObserver
from ai_support_desk.shared import Settings
from ai_support_desk.support_request_analyzer import SupportRequestAnalyzer
from ai_support_desk.tools import BoundedToolLoop
from ai_support_desk.tools.default_registry import build_default_tool_registry
from ai_support_desk.tools.execution import ToolExecutor


@dataclass(slots=True, frozen=True)
class ApplicationContainer:
    settings: Settings
    chat_service: ChatService
    request_analyzer: SupportRequestAnalyzer
    document_ai_service: DocumentAIService
    upload_storage: UploadedFileStorage
    llm_client: LLMClient
    llm_observer: LLMObserver
    cost_estimator: LLMCostEstimator
    tool_executor: ToolExecutor
    upload_runtime: TemporaryDirectory[str]

    def close(self) -> None:
        with ExitStack() as cleanup:
            cleanup.callback(self.upload_runtime.cleanup)
            cleanup.callback(self.chat_service.close)
            cleanup.callback(self.llm_client.close)
            cleanup.callback(self.tool_executor.close)


def build_application(settings: Settings) -> ApplicationContainer:
    cost_estimator = LLMCostEstimator(
        input_price_per_million=settings.llm_input_price_per_million,
        output_price_per_million=settings.llm_output_price_per_million,
        currency=settings.llm_cost_currency,
    )

    llm_observer = LLMObserver(cost_estimator)

    llm_client = LLMClient(settings, observer=llm_observer)

    upload_runtime = TemporaryDirectory(prefix="ai-support-api-")
    upload_root = Path(upload_runtime.name)

    upload_storage = UploadedFileStorage(
        root=upload_root,
        max_size_bytes=settings.file_max_size_bytes,
    )

    tool_registry = build_default_tool_registry()
    tool_executor = ToolExecutor(tool_registry)
    tool_loop = BoundedToolLoop(
        client=llm_client,
        registry=tool_registry,
        executor=tool_executor,
        max_steps=settings.tool_max_steps,
    )

    token_counter = TokenCounter()
    history_policy = SlidingWindowHistory(
        token_counter=token_counter,
        input_token_budget=settings.chat_input_token_budget,
    )
    summary_service = ConversationSummaryService(llm_client)

    document_service = build_document_ai_service(
        llm_client=llm_client,
        allowed_root=upload_root,
        max_size_bytes=settings.file_max_size_bytes,
    )

    session_client = RedisSessionClient(
        host=settings.redis_config.host,
        port=settings.redis_config.port,
        db=settings.redis_config.db,
    )

    chat_service = ChatService(
        tool_loop=tool_loop,
        history_policy=history_policy,
        summary_service=summary_service,
        stream_timeout_seconds=settings.stream_timeout_seconds,
        session_client=session_client,
    )
    request_analyzer = SupportRequestAnalyzer(llm_client)

    return ApplicationContainer(
        settings=settings,
        chat_service=chat_service,
        request_analyzer=request_analyzer,
        llm_client=llm_client,
        tool_executor=tool_executor,
        upload_storage=upload_storage,
        upload_runtime=upload_runtime,
        document_ai_service=document_service,
        cost_estimator=cost_estimator,
        llm_observer=llm_observer,
    )


def build_document_ai_service(
    llm_client: LLMClient,
    allowed_root: Path,
    max_size_bytes: int = 10 * 1_024 * 1_024,  # 10 MiB
) -> DocumentAIService:
    file_policy = FileValidationPolicy(
        allowed_root=allowed_root,
        max_size_bytes=max_size_bytes,
    )
    validator = FileValidator(file_policy)
    storage = TemporaryFileStorage(max_size_bytes=file_policy.max_size_bytes)

    document_extractor = build_default_document_extractor()

    table_policy = TableExtractionPolicy(
        max_rows=5_000,
        max_columns=100,
    )
    table_extractor = build_default_table_extractor(table_policy)
    table_analyzer = TableAnalyzer()
    content_analyzer = DocumentContentAnalyzer(llm_client)
    document_chunk_preparer = DocumentChunkPreparer(
        DocumentChunkingPolicy(
            max_chunk_characters=12_000,
            max_chunks=8,
        )
    )
    large_document_analyzer = LargeDocumentAnalyzer(
        content_analyzer=content_analyzer,
        policy=LargeDocumentAnalysisPolicy(
            max_reduce_characters=32_000,
        ),
    )

    image_preparer = ImageInputPreparer(
        ImagePreparationPolicy(
            max_images=4,
            max_pixels=25_000_000,
            max_side=2_048,
        )
    )
    image_analyzer = ImageContentAnalyzer(llm_client)

    return DocumentAIService(
        file_policy=file_policy,
        validator=validator,
        storage=storage,
        document_extractor=document_extractor,
        table_extractor=table_extractor,
        document_context_preparer=DocumentContextPreparer(),
        table_context_preparer=TableContextPreparer(table_analyzer),
        content_analyzer=DocumentContentAnalyzer(llm_client),
        document_chunk_preparer=document_chunk_preparer,
        large_document_analyzer=large_document_analyzer,
        image_preparer=image_preparer,
        image_analyzer=image_analyzer,
    )
