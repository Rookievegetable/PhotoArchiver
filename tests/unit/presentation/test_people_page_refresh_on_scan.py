"""追加轮 25（Owner 实机）：扫描/聚类终态后特征数据下拉必须刷新.

scan_photos 任务会创建识别运行（提取特征 N 张）——``_refresh_task_results``
必须随任务终态重读特征数据下拉，否则下拉停在构建期空态、「运行人脸聚类」
保持灰色（重启才恢复）。Owner 2026-11-22（迁移主线·阶段 2）：聚类卡自
人员页迁往数据处理中心——刷新链随之改写：scan/run_recognition 终态重读
数据中心聚类卡下拉 + 人员页标记统计（全库最新代际锚点）；face_clustering
终态重读数据中心整页（下拉+代际+簇）。真实 bootstrap + 真实 SQLite（冒烟
同构）：预置识别运行 → 触发终态刷新 → 断言下拉出现该运行且聚类键可用。
"""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from pathlib import Path
from unittest.mock import Mock

from photo_archiver.app import bootstrap_application
from photo_archiver.domain import RecognitionRun
from photo_archiver.infrastructure.config import AppSettings
from photo_archiver.presentation.views.main_window import MainWindow


def test_scan_completion_refreshes_clustering_card(qtbot, tmp_path: Path) -> None:
    settings = AppSettings(database_url=f"sqlite:///{tmp_path / 'scan.db'}")
    settings.ensure_runtime_directories()
    context = bootstrap_application(settings)
    run = RecognitionRun(parameters={})
    context.repositories.recognition_runs.add_run(run)

    window = MainWindow(context)
    qtbot.addWidget(window)
    page = window._data_processing_page

    # 构建期即应能看到运行（页面自刷新）；随后模拟扫描终态前的陈旧态：
    page.refresh_clustering()
    assert page._cluster_run_combo.count() == 1
    assert page._cluster_run_button.isEnabled() is True

    # 回归点：scan_photos 终态刷新链必须重读聚类卡（此前缺失——停在空态）。
    page._cluster_run_combo.blockSignals(True)
    page._cluster_run_combo.clear()  # 模拟陈旧空态（构建期无运行的残留显示）
    page._cluster_run_combo.blockSignals(False)
    assert page._cluster_run_combo.count() == 0

    window._refresh_task_results("scan_photos")

    assert page._cluster_run_combo.count() == 1  # 运行重新上拉
    assert page._cluster_run_button.isEnabled() is True  # 聚类键恢复可用


def test_scan_completion_refreshes_card_and_roster_marks(
    qtbot, tmp_path: Path, monkeypatch,
) -> None:
    """scan_photos 终态＝数据中心下拉重读 + 人员页标记统计重读（双联动）。"""
    settings = AppSettings(database_url=f"sqlite:///{tmp_path / 'scan_state.db'}")
    settings.ensure_runtime_directories()
    context = bootstrap_application(settings)
    run = RecognitionRun(parameters={})
    context.repositories.recognition_runs.add_run(run)
    window = MainWindow(context)
    qtbot.addWidget(window)
    card_refresh = Mock()
    marks_refresh = Mock()
    monkeypatch.setattr(
        window._data_processing_page, "refresh_clustering", card_refresh,
    )
    monkeypatch.setattr(
        window._people_admin_page, "refresh_match_state", marks_refresh,
    )

    window._refresh_task_results("scan_photos")

    card_refresh.assert_called_once_with()
    marks_refresh.assert_called_once_with()


def test_clustering_completion_still_refreshes_clustering_card(
    qtbot, tmp_path: Path,
) -> None:
    """face_clustering 终态的原有刷新行为不回归（数据中心整页重读）。"""
    settings = AppSettings(database_url=f"sqlite:///{tmp_path / 'cluster.db'}")
    settings.ensure_runtime_directories()
    context = bootstrap_application(settings)
    run = RecognitionRun(parameters={})
    context.repositories.recognition_runs.add_run(run)
    window = MainWindow(context)
    qtbot.addWidget(window)
    page = window._data_processing_page
    page._cluster_run_combo.blockSignals(True)
    page._cluster_run_combo.clear()
    page._cluster_run_combo.blockSignals(False)

    window._refresh_task_results("face_clustering")

    assert page._cluster_run_combo.count() == 1
