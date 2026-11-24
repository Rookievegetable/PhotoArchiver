"""Tests for application bootstrap dependency assembly."""

from pathlib import Path

from PySide6.QtCore import QThreadPool
import pytest

import photo_archiver.app.bootstrap as bootstrap_module
from photo_archiver.app import ApplicationRepositories, ApplicationServices, bootstrap_application
from photo_archiver.application import SettingsService
from photo_archiver.application.dtos.settings import UserPreferences
from photo_archiver.domain import Folder, Person, PersonIdentity, Photo, PhotoPath
from photo_archiver.infrastructure.ai import InsightFaceLoader
from photo_archiver.infrastructure.config import AppSettings
from photo_archiver.infrastructure.persistence import InMemoryUserSettingsStore


def build_settings(tmp_path: Path) -> AppSettings:
    """Build isolated settings for bootstrap tests."""
    return AppSettings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'data' / 'app.db'}",
        log_directory=tmp_path / "logs",
        model_path=tmp_path / "models",
    )


def stub_model_pack_available(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force the InsightFace loader probe to succeed so real services assemble.

    The real ``load()`` is replaced with a lightweight stand-in: the detector /
    recognizer constructors only store the analysis object, so no model pack
    (and no onnxruntime) is touched while the recognition wiring runs.
    """
    monkeypatch.setattr(InsightFaceLoader, "is_available", lambda self: True)
    monkeypatch.setattr(InsightFaceLoader, "load", lambda self: object())


def test_bootstrap_application_assembles_sqlite_repositories(tmp_path: Path) -> None:
    """Bootstrap initializes runtime directories, SQLite schema, and repositories."""
    settings = build_settings(tmp_path)

    context = bootstrap_application(settings)

    assert context.settings is settings
    assert isinstance(context.repositories, ApplicationRepositories)
    assert isinstance(context.services, ApplicationServices)
    assert context.repositories.folders is not None
    assert context.repositories.photos is not None
    assert context.services.scan_and_register_photos is not None
    assert settings.database_path.exists()

    person = Person(name="Alice", identity=PersonIdentity("A001"))
    context.repositories.people.add(person)
    folder = Folder(path=PhotoPath("school"), total_photos=1)
    context.repositories.folders.add(folder)
    photo = Photo(path=PhotoPath("school/event.jpg"), folder_id=folder.id)
    context.repositories.photos.add(photo)

    assert context.repositories.people.find_by_identity(PersonIdentity("A001")) == person
    assert context.repositories.folders.find_by_path(PhotoPath("school")) == folder
    assert context.repositories.photos.find_by_path(PhotoPath("school/event.jpg")) == photo


def test_bootstrap_application_reraises_repository_initialization_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bootstrap preserves repository initialization failures for callers."""
    settings = build_settings(tmp_path)
    expected_error = RuntimeError("database unavailable")

    def fail_build_sqlite_repositories(database_path: Path) -> ApplicationRepositories:
        raise expected_error

    monkeypatch.setattr(
        bootstrap_module,
        "build_sqlite_repositories",
        fail_build_sqlite_repositories,
    )

    with pytest.raises(RuntimeError) as exc_info:
        bootstrap_application(settings)

    assert exc_info.value is expected_error


def test_bootstrap_injected_settings_service_drives_recognition_and_executor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Injected preferences form the startup snapshot and win over AppSettings.

    The GUI entry point builds a QSettings-backed SettingsService before
    bootstrap; here the same injection path is exercised with an InMemory
    store holding non-default preferences to prove injection priority.
    """
    stub_model_pack_available(monkeypatch)
    # AppSettings deliberately disagrees with the injected preferences so the
    # assertions can only pass when the injection (not the fallback) is used.
    settings = AppSettings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'data' / 'app.db'}",
        log_directory=tmp_path / "logs",
        model_path=tmp_path / "models",
        match_threshold=0.9,
        max_workers=1,
    )
    injected_store = InMemoryUserSettingsStore(
        UserPreferences(match_threshold=0.65, max_workers=3)
    )
    injected = SettingsService(user_settings_store=injected_store, system_settings=None)

    pool_before = QThreadPool.globalInstance().maxThreadCount()
    try:
        context = bootstrap_application(settings, injected)

        # The injected service identity is preserved end-to-end ...
        assert context.services.settings is injected
        # ... and the rebind-to-QSettings step was skipped (store untouched).
        assert context.services.settings._user_settings_store is injected_store
        # Startup snapshot drives the recognition services (never AppSettings).
        # Owner 2026-11-24：有效阈值由「匹配强度」档位映射产生——0.65 按最近
        # 档位（strict=0.55）生效（注入优先级的语义不变）。
        assert context.services.match_persons._matcher._threshold == 0.55
        assert context.services.match_persons._max_workers == 3
        assert context.services.run_recognition is not None
        assert context.services.run_recognition._max_workers == 3
        # QtWorkerExecutor uses the same max_workers (global pool capability).
        assert context.worker_executor.thread_pool.maxThreadCount() == 3
    finally:
        QThreadPool.globalInstance().setMaxThreadCount(pool_before)


def test_bootstrap_without_injection_keeps_app_settings_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No injection: recognition services keep reading AppSettings as before."""
    stub_model_pack_available(monkeypatch)
    settings = AppSettings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'data' / 'app.db'}",
        log_directory=tmp_path / "logs",
        model_path=tmp_path / "models",
        match_threshold=0.55,
        max_workers=2,
    )

    pool_before = QThreadPool.globalInstance().maxThreadCount()
    try:
        context = bootstrap_application(settings)

        assert context.services.match_persons._matcher._threshold == 0.55
        assert context.services.match_persons._max_workers == 2
        assert context.services.run_recognition is not None
        assert context.services.run_recognition._max_workers == 2
        # Fallback path must not touch the global thread pool capacity.
        assert context.worker_executor.thread_pool.maxThreadCount() == pool_before
    finally:
        QThreadPool.globalInstance().setMaxThreadCount(pool_before)


def test_bootstrap_without_injection_and_model_pack_still_boots(tmp_path: Path) -> None:
    """No injection and no model pack: fallback path still boots cleanly."""
    settings = build_settings(tmp_path)
    context = bootstrap_application(settings)
    assert isinstance(context.services.settings, SettingsService)
    # Model pack absent in the test environment: recognition degrades to the
    # unavailable placeholder and no RunRecognitionService is assembled.
    assert context.services.run_recognition is None
