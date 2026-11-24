"""Application-level service assembly."""

from dataclasses import dataclass
import os
from pathlib import Path

from photo_archiver.app.repositories import ApplicationRepositories
from photo_archiver.application import (
    ArchiveExecutor,
    ConfirmImportService,
    ParseImportDraftService,
    ArchivePathBuilderService,
    ArchivePhotosService,
    ArchivePlanner,
    BackfillCaptureTimeService,
    BackfillContentHashService,
    CleanupThumbnailCacheService,
    ClusterFacesService,
    ClusterFolderExportService,
    ClusterResultsService,
    DeletePersonService,
    DeleteRunPeopleService,
    DeleteRunPhotosService,
    DeleteRunRecordService,
    ManualAttributionService,
    PhotoIgnoreService,
    BackfillHistoricalPeopleService,
    ListRecognitionRunsService,
    PairingWorkbenchService,
    RecognitionFailureService,
    RosterClusterStatsService,
    SuggestPairingsService,
    DeletePhotosService,
    DetectDuplicatesService,
    DisposeDuplicatesService,
    ExportService,
    ImportPeopleService,
    ListPersonsService,
    ManagePeopleService,
    MatchPersonsService,
    RunRecognitionService,
    PruneMissingPhotosService,
    RegisterPhotoService,
    ReferenceEligibilityService,
    ReferenceIntakeService,
    ReferenceSnapshotService,
    PredictionArtifactService,
    ReviewRecognitionService,
    ScanAndRegisterPhotosService,
    ScanPhotoFolderService,
    ScanRegisterAnalyzeService,
    SearchPhotosService,
    SettingsService,
)
from photo_archiver.application.dtos.settings import MATCH_LEVELS
from photo_archiver.application.dtos.workspace import ModelAvailability
from photo_archiver.application.services.identity_decision_service import (
    IdentityDecisionService,
)
from photo_archiver.application.services.projection_reconciler import (
    ProjectionReconciler,
)
from photo_archiver.application.services.workspace_readiness import WorkspaceReadinessService
from photo_archiver.infrastructure import (
    DispatchingPersonImportReader,
    NumpyCosineSimilarityFactory,
    ExcelPersonImportReader,
    FileRosterTableReader,
    InMemoryUserSettingsStore,
    LocalPhotoFileScanner,
    PillowPhotoMetadataReader,
    SQLiteUnitOfWork,
    TxtPersonImportReader,
)
from photo_archiver.infrastructure.exporters.failure_list_writer import CsvFailureListWriter
from photo_archiver.infrastructure.filesystem.archive_file_store import FilesystemArchiveFileStore
from photo_archiver.infrastructure.filesystem.snapshot_store import FilesystemSnapshotStore
from photo_archiver.infrastructure.config import AppSettings
from photo_archiver.infrastructure.image import ContentHashCalculator, ThumbnailCache


@dataclass(frozen=True, slots=True)
class ApplicationServices:
    """Use case services assembled for application runtime."""

    import_people: ImportPeopleService
    parse_import_draft: ParseImportDraftService
    confirm_import: ConfirmImportService
    manage_people: ManagePeopleService
    register_photo: RegisterPhotoService
    scan_photo_folder: ScanPhotoFolderService
    scan_and_register_photos: ScanAndRegisterPhotosService
    scan_register_analyze: ScanRegisterAnalyzeService
    match_persons: MatchPersonsService
    run_recognition: RunRecognitionService | None
    cluster_faces: ClusterFacesService
    list_recognition_runs: ListRecognitionRunsService
    cluster_results: ClusterResultsService
    roster_cluster_stats: RosterClusterStatsService
    suggest_pairings: SuggestPairingsService
    photo_ignore: PhotoIgnoreService
    pairing_workbench: PairingWorkbenchService
    reference_intake: ReferenceIntakeService
    reference_eligibility: ReferenceEligibilityService
    reference_snapshot: ReferenceSnapshotService
    prediction_artifact: PredictionArtifactService
    recognition_failures: RecognitionFailureService
    backfill_historical_people: BackfillHistoricalPeopleService
    archive_photos: ArchivePhotosService
    cluster_folder_export: ClusterFolderExportService
    review_recognition: ReviewRecognitionService
    manual_attribution: ManualAttributionService
    settings: SettingsService
    export: ExportService
    detect_duplicates: DetectDuplicatesService
    backfill_content_hash: BackfillContentHashService
    backfill_capture_time: BackfillCaptureTimeService
    search_photos: SearchPhotosService
    list_persons: ListPersonsService
    delete_photos: DeletePhotosService
    delete_person: DeletePersonService
    delete_run_people: DeleteRunPeopleService
    delete_run_photos: DeleteRunPhotosService
    delete_run_record: DeleteRunRecordService
    prune_missing_photos: PruneMissingPhotosService
    dispose_duplicates: DisposeDuplicatesService
    cleanup_thumbnails: CleanupThumbnailCacheService
    workspace_readiness: WorkspaceReadinessService


def archive_root_available(path: Path) -> bool:
    """Check the nearest existing ancestor without creating or scanning anything.

    This is an advisory access check, not a guarantee against later filesystem
    changes. A dangling symlink or a file ancestor is not a creatable directory.
    """
    candidate = path
    while not candidate.exists():
        if candidate.is_symlink() or candidate.parent == candidate:
            return False
        candidate = candidate.parent
    return candidate.is_dir() and os.access(candidate, os.W_OK | os.X_OK)


def thumbnail_cache_root(settings: AppSettings) -> Path:
    """Derive the thumbnail cache root (shared by UI assembly and CLI cleanup).

    ui_assembly renders through the same root — one derivation point keeps
    the cleanup service and the UI cache from drifting apart (ISSUE-023).
    """
    return (
        settings.output_root / "thumbnails"
        if settings.output_root is not None
        else Path.home() / ".photo_archiver" / "thumbnails"
    )


def build_application_services(
    repositories: ApplicationRepositories,
    settings: AppSettings,
    settings_service: SettingsService | None = None,
) -> ApplicationServices:
    """Build application services using runtime repositories and adapters.

    ``MatchPersonsService`` wires the recognition pipeline (detector → recognizer
    → matcher → face_embedding / recognition repos) that Step 8-10 shipped but
    never assembled. The matcher receives ``settings.match_threshold`` so the
    Step 13 system-level bound is honored at runtime, not only validated.

    ``ReviewRecognitionService`` is injected with the shared ``SQLiteUnitOfWork``
    so ISSUE-005 is closed: the in-memory ``approve()/reject()`` flip and the
    DB-side ``update_status`` commit atomically, mirroring ``ArchiveExecutor``.

    ``SettingsService`` uses an ``InMemoryUserSettingsStore`` here so CLI and
    CI contexts work without a Qt runtime; ``app/ui_assembly.py`` re-binds the
    desktop UI's service to a ``QSettingsUserSettingsStore`` after QSettings
    becomes available.

    Desktop injection: when ``settings_service`` is provided (GUI entry point
    builds a QSettings-backed one BEFORE this assembly), its ``load()`` forms a
    one-shot startup snapshot — ``match_threshold`` drives ``CosinePersonMatcher``
    and ``max_workers`` drives ``MatchPersonsService`` / ``RunRecognitionService``.
    The recognition services capture plain numbers, never the settings service
    itself, so later preference saves can never hot-update in-flight services.
    Without injection the ``AppSettings`` values are used exactly as before
    (CLI / CI / tests keep their AppSettings fallback).

    Model pack availability: ``InsightFaceLoader`` raises ``ModelPackMissing``
    when the model directory is absent or empty. We catch that and construct a
    ``MatchPersonsService`` with placeholder ports so the UI still boots (Scan /
    Import / Archive / Settings all work without recognition); the Match action
    surfaces the error to the user. This keeps dev / CI environments without the
    ~500MB model pack runnable for every other feature.
    """
    scanner = LocalPhotoFileScanner()
    # B1 重复图片检测：向 PillowPhotoMetadataReader 注入 ContentHashCalculator，
    # 让注册照片的同一 pass 内顺手算 SHA-256 填 PhotoMetadata.content_hash。既有
    # CLI/单测路径未注入 hasher 时 reader 不算哈希保持向后兼容——生产装配在此注入。
    metadata_reader = PillowPhotoMetadataReader(
        content_hasher=ContentHashCalculator(),
        # P2-002 fix: propagate the decompression-bomb guard from settings so
        # oversized images are refused with a clear per-photo error instead of
        # exhausting memory during scans.
        max_image_pixels=settings.max_image_pixels,
    )
    unit_of_work = SQLiteUnitOfWork(repositories._connection_provider)
    connection_provider = repositories._connection_provider
    projection_reconciler = ProjectionReconciler(
        recognition_repository=repositories.recognition,
        assignment_repository=repositories.cluster_assignments,
        cluster_repository=repositories.face_clusters,
        observation_repository=repositories.face_observations,
        photo_ignore_repository=repositories.photo_ignore_states,
    )
    photo_ignore_service = PhotoIgnoreService(
        repositories.photo_ignore_states,
        repositories.face_clusters,
        repositories.face_observations,
        repositories.cluster_assignments,
        reconciler=projection_reconciler,
        unit_of_work=unit_of_work,
    )
    pairing_workbench = PairingWorkbenchService(
        repositories.cluster_assignments,
        repositories.face_clusters,
        repositories.face_observations,
        repositories.people,
        repositories.recognition,
        repositories.person_face_samples,
        reconciler=projection_reconciler,
        # LOGIC-03/DATA-01：终审确认链单事务（S1-F9 同型 run_immediate）。
        transaction_runner=connection_provider.run_immediate,
    )
    reference_intake_instance = ReferenceIntakeService(
        repositories.calibration_annotations,
        repositories.face_clusters,
        repositories.face_observations,
        repositories.photos,
        ContentHashCalculator(),
        pairing_workbench,
    )
    reference_eligibility_instance = ReferenceEligibilityService(
        reference_intake=reference_intake_instance,
        calibration_repository=repositories.calibration_annotations,
        assignment_repository=repositories.cluster_assignments,
        cluster_repository=repositories.face_clusters,
        observation_repository=repositories.face_observations,
        photo_repository=repositories.photos,
        person_repository=repositories.people,
        sample_repository=repositories.person_face_samples,
        run_repository=repositories.recognition_runs,
        content_hasher=ContentHashCalculator(),
    )
    reference_snapshot_instance = ReferenceSnapshotService(
        eligibility_service=reference_eligibility_instance,
        reference_intake=reference_intake_instance,
        snapshot_store=FilesystemSnapshotStore(),
        observation_repository=repositories.face_observations,
        photo_repository=repositories.photos,
    )
    prediction_artifact_instance = PredictionArtifactService(
        snapshot_service=reference_snapshot_instance,
        artifact_store=FilesystemSnapshotStore(),
    )
    identity_decisions = IdentityDecisionService(
        recognition_repository=repositories.recognition,
        assignment_repository=repositories.cluster_assignments,
        cluster_repository=repositories.face_clusters,
        observation_repository=repositories.face_observations,
        person_repository=repositories.people,
        sample_repository=repositories.person_face_samples,
        reconciler=projection_reconciler,
        transaction_runner=connection_provider.run_immediate,
    )

    archive_path_builder = ArchivePathBuilderService()
    archive_planner = ArchivePlanner(
        path_builder=archive_path_builder,
        person_repository=repositories.people,
        photo_repository=repositories.photos,
        recognition_repository=repositories.recognition,
        archive_record_repository=repositories.archive_records,
    )
    archive_executor = ArchiveExecutor(
        repositories.archive_records,
        file_store=FilesystemArchiveFileStore(),
        unit_of_work=unit_of_work,
    )
    archive_photos_service = ArchivePhotosService(
        planner=archive_planner,
        executor=archive_executor,
        default_conflict_strategy=settings.archive_conflict_strategy,
    )
    # 数据处理中心（2.9.16）：按簇文件夹导出——与归档执行器共用同一
    # ArchiveFileStore 实现（.part 原子复制 + 包含性校验），但不写
    # ArchiveRecord（布局不同，不污染归档去重）。
    cluster_folder_export_service = ClusterFolderExportService(
        file_store=FilesystemArchiveFileStore(),
    )
    review_service = ReviewRecognitionService(
        repositories.recognition,
        unit_of_work=unit_of_work,
        identity_decision_service=identity_decisions,
    )
    # 追加轮 29：照片库指定人员归档（单脸未匹配照片 → 指定人员+批次）。
    # 身份批准走 review_service 内部决策链（自带事务）——本服务不做外层
    # 事务包裹（SQLite 不支持嵌套），逐张独立提交、允许部分成功。
    manual_attribution_service = ManualAttributionService(
        repositories.photos,
        repositories.face_observations,
        repositories.recognition,
        review_service,
        repositories.people,
        repositories.import_batches,
        run_repository=repositories.recognition_runs,
    )
    injected_settings_service = settings_service is not None
    if settings_service is None:
        settings_service = SettingsService(
            user_settings_store=InMemoryUserSettingsStore(),
            system_settings=None,
        )
    # 启动快照：识别服务装配前固化一次——注入路径取用户偏好 load()，
    # 未注入路径保持 AppSettings 回退（CLI/CI/测试现状不变）。快照固化为
    # 普通数值：识别服务不持有偏好服务引用，运行中保存偏好绝不热更新在飞服务。
    # Owner 2026-11-24：有效阈值改由「匹配强度」档位经 MATCH_LEVELS 映射产生
    # （match_threshold 退役为仅遗留读取字段）。
    if injected_settings_service:
        preferences_snapshot = settings_service.load()
        effective_match_threshold = MATCH_LEVELS[preferences_snapshot.match_level]
        effective_max_workers = preferences_snapshot.max_workers
    else:
        effective_match_threshold = settings.match_threshold
        effective_max_workers = settings.max_workers
    match_service, run_recognition_service = _build_recognition_services(
        repositories,
        settings,
        match_threshold=effective_match_threshold,
        max_workers=effective_max_workers,
    )
    scan_and_register_service = ScanAndRegisterPhotosService(
        scanner,
        repositories.folders,
        repositories.photos,
        metadata_reader,
        unit_of_work=unit_of_work,
    )
    export_service = ExportService(
        person_repository=repositories.people,
        photo_repository=repositories.photos,
        recognition_repository=repositories.recognition,
        archive_record_repository=repositories.archive_records,
    )
    detect_duplicates_service = DetectDuplicatesService(repositories.photos)
    # 一次性回填服务复用已注入 hasher 的 metadata_reader，
    # 让历史 NULL 哈希照片经 CLI 子命令补齐。reader 装配含 ContentHashCalculator
    # （上文已注入），故本服务调 reader.read 即可拿到含哈希的 fresh metadata。
    backfill_content_hash_service = BackfillContentHashService(
        repositories.photos,
        metadata_reader,
    )
    # Phase F F-1（ADR-035）：captured_at 一次性纠错回填（Issue-019 后）。
    # 复用同一 metadata_reader（子 IFD 降级链已修复），dry-run 默认。
    backfill_capture_time_service = BackfillCaptureTimeService(
        repositories.photos,
        metadata_reader,
    )
    search_photos_service = SearchPhotosService(repositories.photos)
    # Phase 9 FEAT-P9-2: read-only person catalog for the FilterBar person axis
    # (Presentation never touches the repository directly — DEP-003/DEP-004).
    list_persons_service = ListPersonsService(repositories.people)
    # Stage B: roster administration (add / edit / drag reorder / batch review)
    # over the same person registry; Presentation calls it directly.
    manage_people_service = ManagePeopleService(
        repositories.people,
        repositories.import_batches,
        unit_of_work=unit_of_work,
    )

    # Phase E E-3 (ADR-034): deletion management services — preview/execute
    # orchestration over the E-2 repository remove capability. Prune needs the
    # settings photo_root so PHOTO_ROOT-based relative registrations can be
    # resolved against disk; None keeps them conservatively unresolvable.
    delete_photos_service = DeletePhotosService(
        repositories.photos,
        repositories.recognition,
        repositories.archive_records,
        unit_of_work=unit_of_work,
    )
    delete_person_service = DeletePersonService(
        repositories.people,
        repositories.photos,
        repositories.recognition,
        repositories.face_embeddings,
        unit_of_work=unit_of_work,
        import_batch_repository=repositories.import_batches,
        assignment_repository=repositories.cluster_assignments,
        sample_repository=repositories.person_face_samples,
    )
    prune_missing_photos_service = PruneMissingPhotosService(
        repositories.photos,
        photo_root=settings.photo_root,
        unit_of_work=unit_of_work,
    )
    dispose_duplicates_service = DisposeDuplicatesService(
        repositories.photos,
        repositories.recognition,
        repositories.archive_records,
        unit_of_work=unit_of_work,
    )
    # 批次级删除（识别运行锚点）：名单侧与照片侧各自持有**唯一** UnitOfWork——
    # SQLite 不支持嵌套事务，两服务都自己开事务，不复用 delete_* 服务的
    # execute（那会开第二个事务）。
    delete_run_people_service = DeleteRunPeopleService(
        repositories.recognition_runs,
        repositories.face_clusters,
        repositories.cluster_assignments,
        repositories.people,
        delete_person_service,
        repositories.archive_records,
        repositories.calibration_annotations,
        pairing_service=pairing_workbench,
        unit_of_work=unit_of_work,
    )
    delete_run_photos_service = DeleteRunPhotosService(
        repositories.recognition_runs,
        repositories.photos,
        repositories.recognition,
        repositories.archive_records,
        repositories.face_observations,
        repositories.person_face_samples,
        repositories.face_clusters,
        repositories.cluster_assignments,
        repositories.calibration_annotations,
        unit_of_work=unit_of_work,
    )
    # 批次删除功能 C（追加轮 21）：运行记录清理——A/B 删完后的第三级，
    # 残留代际/观测/快照与运行行本身的终口（照片仍在时硬阻断）。
    delete_run_record_service = DeleteRunRecordService(
        repositories.recognition_runs,
        repositories.face_observations,
        repositories.face_clusters,
        repositories.cluster_assignments,
        repositories.calibration_annotations,
        unit_of_work=unit_of_work,
    )

    return ApplicationServices(
        # P0-3: extension dispatch routes .xlsx/.xlsm to the openpyxl reader —
        # before this wiring only the TXT reader was injected and the import
        # UI's Excel option fed binary workbooks to the csv parser.
        import_people=ImportPeopleService(
            DispatchingPersonImportReader(
                excel_reader=ExcelPersonImportReader(),
                text_reader=TxtPersonImportReader(),
            ),
            repositories.people,
            unit_of_work=unit_of_work,
        ),
        parse_import_draft=ParseImportDraftService(
            FileRosterTableReader(),
            repositories.import_batches,
            repositories.people,
        ),
        confirm_import=ConfirmImportService(
            repositories.import_batches,
            repositories.people,
            unit_of_work=unit_of_work,
        ),
        manage_people=manage_people_service,
        register_photo=RegisterPhotoService(repositories.photos, metadata_reader),
        scan_photo_folder=ScanPhotoFolderService(scanner),
        scan_and_register_photos=scan_and_register_service,
        # 扫描即识别（任务书 §3 A1）：组合登记 + 增量特征提取；模型缺失时
        # 组合服务降级为仅登记（run_recognition 为 None）。
        scan_register_analyze=ScanRegisterAnalyzeService(
            scan_service=scan_and_register_service,
            recognition_use_case=run_recognition_service,
            photo_repository=repositories.photos,
            recognition_run_repository=repositories.recognition_runs,
        ),
        match_persons=match_service,
        run_recognition=run_recognition_service,
        # 聚类只读既有 Observation，不依赖模型包——无模型环境同样可用。
        cluster_faces=ClusterFacesService(
            repositories.recognition_runs,
            repositories.face_observations,
            repositories.face_clusters,
            NumpyCosineSimilarityFactory(),
        ),
        list_recognition_runs=ListRecognitionRunsService(repositories.recognition_runs),
        suggest_pairings=SuggestPairingsService(
            repositories.face_clusters,
            repositories.face_observations,
            repositories.people,
            repositories.cluster_assignments,
            repositories.person_face_samples,
            NumpyCosineSimilarityFactory(),
            transaction_runner=connection_provider.run_immediate,
            photo_ignore_repository=repositories.photo_ignore_states,
            recognition_run_repository=repositories.recognition_runs,
            # Owner 2026-11-24：样本匹配阈值随「匹配强度」档位生效（启动快照）。
            sample_match_threshold=effective_match_threshold,
        ),
        pairing_workbench=pairing_workbench,
        photo_ignore=photo_ignore_service,
        reference_intake=reference_intake_instance,
        reference_eligibility=reference_eligibility_instance,
        reference_snapshot=reference_snapshot_instance,
        prediction_artifact=prediction_artifact_instance,
        recognition_failures=RecognitionFailureService(
            repositories.recognition_runs,
            repositories.face_observations,
            CsvFailureListWriter(),
        ),
        backfill_historical_people=BackfillHistoricalPeopleService(
            repositories.people,
            repositories.import_batches,
            unit_of_work,
        ),
        cluster_results=ClusterResultsService(
            repositories.recognition_runs,
            repositories.face_observations,
            repositories.face_clusters,
            repositories.cluster_assignments,
            photo_ignore_repository=repositories.photo_ignore_states,
        ),
        # P4（人员页统计面板）：锚点代际四数字薄读用例——与 cluster_results
        # 同端口（assignments 可选，生产装配必须注入以统计已匹配人物数）。
        roster_cluster_stats=RosterClusterStatsService(
            repositories.face_clusters,
            repositories.face_observations,
            repositories.cluster_assignments,
        ),
        workspace_readiness=WorkspaceReadinessService(
            repositories.recognition,
            archive_root_probe=archive_root_available,
            model_availability=(
                ModelAvailability.MISSING
                if isinstance(match_service, _UnavailableMatchService)
                else ModelAvailability.AVAILABLE
            ),
        ),
        archive_photos=archive_photos_service,
        cluster_folder_export=cluster_folder_export_service,
        review_recognition=review_service,
        manual_attribution=manual_attribution_service,
        settings=settings_service,
        export=export_service,
        detect_duplicates=detect_duplicates_service,
        backfill_content_hash=backfill_content_hash_service,
        backfill_capture_time=backfill_capture_time_service,
        search_photos=search_photos_service,
        list_persons=list_persons_service,
        delete_photos=delete_photos_service,
        delete_person=delete_person_service,
        delete_run_people=delete_run_people_service,
        delete_run_photos=delete_run_photos_service,
        delete_run_record=delete_run_record_service,
        prune_missing_photos=prune_missing_photos_service,
        dispose_duplicates=dispose_duplicates_service,
        cleanup_thumbnails=CleanupThumbnailCacheService(
            repositories.photos,
            ThumbnailCache(thumbnail_cache_root(settings)),
        ),
    )


def _build_recognition_services(
    repositories: ApplicationRepositories,
    settings: AppSettings,
    match_threshold: float,
    max_workers: int,
) -> tuple[MatchPersonsService, RunRecognitionService | None]:
    """Build both recognition pipelines from one model-pack probe/load.

    ``match_threshold`` / ``max_workers`` arrive as the effective startup
    snapshot (injected user preferences, else AppSettings) chosen by
    ``build_application_services`` — this builder never reads preferences
    itself so the snapshot is formed at exactly one point.
    """
    from photo_archiver.ai import InsightFaceDetector, InsightFaceRecognizer
    from photo_archiver.ai.similarity_matcher import CosinePersonMatcher
    from photo_archiver.infrastructure.ai import InsightFaceLoader

    loader = InsightFaceLoader(model_root=settings.model_path)
    if not loader.is_available():
        match_service: MatchPersonsService = _UnavailableMatchService(
            ModelPackMissing(
                f"InsightFace model pack not found at {loader.pack_path}; "
                "run scripts/download_models.py to fetch it"
            )
        )
        return match_service, None

    analysis = loader.load()
    detector = InsightFaceDetector(analysis)
    recognizer = InsightFaceRecognizer(analysis)
    matcher = CosinePersonMatcher(threshold=match_threshold)
    match_service = MatchPersonsService(
        detector=detector,
        recognizer=recognizer,
        matcher=matcher,
        face_embedding_repository=repositories.face_embeddings,
        recognition_repository=repositories.recognition,
        max_workers=max_workers,
    )
    run_service = RunRecognitionService(
        detector=detector,
        matcher=matcher,
        face_embedding_repository=repositories.face_embeddings,
        recognition_repository=repositories.recognition,
        recognition_run_repository=repositories.recognition_runs,
        face_observation_repository=repositories.face_observations,
        photo_repository=repositories.photos,
        max_workers=max_workers,
    )
    return match_service, run_service




class ModelPackMissing(Exception):
    """Raised when the InsightFace model pack is absent and Match cannot run."""


class _UnavailableMatchService(MatchPersonsService):
    """Placeholder MatchPersonsService that raises on execute() when model pack is absent.

    Subclassing MatchPersonsService keeps the ApplicationServices dataclass field
    type honest (callers get a MatchPersonsService, not a Union). The constructor
    bypasses real detector/recognizer/matcher wiring by passing lightweight
    stand-ins; only execute() is overridden to raise the captured ModelPackMissing.
    """

    def __init__(self, error: ModelPackMissing) -> None:
        """Store the error to raise on execute(); wire stand-in ports to satisfy base."""
        from uuid import uuid4

        from photo_archiver.ai.similarity_matcher import CosinePersonMatcher
        from photo_archiver.application.dtos import MatchResult

        # Stand-in ports never exercised because execute() is overridden to raise.
        class _NoOpDetector:
            def detect(self, image):  # noqa: ANN001
                return []

        class _NoOpRecognizer:
            def extract(self, image, box):  # noqa: ANN001
                return None

        super().__init__(
            detector=_NoOpDetector(),  # type: ignore[arg-type]
            recognizer=_NoOpRecognizer(),  # type: ignore[arg-type]
            matcher=CosinePersonMatcher(threshold=-1.0),
            face_embedding_repository=_NoOpFaceEmbeddingRepository(),  # type: ignore[arg-type]  # mock repo
            recognition_repository=_NoOpRecognitionRepository(),  # type: ignore[arg-type]  # mock repo
        )
        self._error = error
        self._MatchResult = MatchResult  # keep import reachable for type checks
        self._uuid4 = uuid4

    def execute(self, command):  # noqa: ANN001
        """Raise the captured ModelPackMissing so the UI surfaces it honestly."""
        raise self._error


class _NoOpFaceEmbeddingRepository:
    """Stand-in repository returning empty candidates so base __init__ survives."""

    def list_all(self) -> dict:
        """Return empty mapping; never exercised because execute() raises."""
        return {}


class _NoOpRecognitionRepository:
    """Stand-in repository accepting add() so base __init__ survives."""

    def add(self, result) -> None:
        """No-op; never exercised because execute() raises."""

    def add_many(self, results) -> None:
        """No-op batch variant kept symmetric with ``add``."""
