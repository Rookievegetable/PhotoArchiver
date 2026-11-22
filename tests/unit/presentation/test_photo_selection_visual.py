"""Photo wall selection-state rendering probes (2026-09-30 选中态优化).

Direct delegate paint onto QImage — no view, no pipeline: the delegate reads
a stub index and the probe asserts painted pixels. Selected cells must carry
(a) an inner-edge stroke in the **live palette** Highlight around the actual
scaled-pixmap rect and (b) a top-left geometric checkmark badge (Highlight
fill + HighlightedText polyline check — zero font dependency); unselected
cells must not. All color assertions compare against the palette object
handed to the delegate with a deliberately non-default Highlight — never
fixed RGB (Stage 14-CI contract: local dark+purple palette vs CI light+blue).

Geometry notes (production-accurate, 参考图基线 2026-10-30 卡片化后): cell =
delegate sizeHint 172×190; card pad 6 → thumbnail box = 160×min(160,
190-24-12)=154; a 400×300 source scales to 160×120 centered → y offset 23.
Badge = 16px circle at pixmap top-left + 4px margin; status pill anchored to
the pixmap top-right (G-4 → 参考图基线).

阶段 2 照片占位（2026-11-22）：无缩略图（None / 路径不存在 / 不可解码）不再
退回平台裸文本项，而是同一张圆角卡片内的中性占位卡——Window 底 +
PlaceholderText 前景 + Fluent photo 图标（字体缺失仍画「暂无缩略图」文字）+
文件名；选中占位卡照常画 Highlight 内缘描边 + 勾选章。断言只对比交给委托
的调色板对象（与 Highlight 同一契约），不做平台脆弱的固定像素断言；图标
字体存在与否不进入断言（Windows 有 Segoe、CI Linux 无——两种情况都必须
通过，占位内容像素存在性即可）。
"""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")
pytest.importorskip("PIL")

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPalette
from PySide6.QtWidgets import QStyle, QStyleOptionViewItem

from PIL import Image

from photo_archiver.presentation.views.photo_list_delegate import (
    _BADGE_PILL_MARGIN,
    _CARD_PAD,
    _CHECK_BADGE_MARGIN,
    _CHECK_BADGE_SIZE,
    _TEXT_HEIGHT,
    _THUMBNAIL_BOX,
    PhotoThumbnailDelegate,
    name_color,
    pill_colors,
)
from photo_archiver.presentation.views.photo_list_model import (
    STATUS_BADGE_ROLE,
    THUMBNAIL_ROLE,
)
from photo_archiver.presentation import ui_text as text

_CELL = QRect(0, 0, 172, 190)
_SOURCE_COLOR = (196, 42, 88)
# 刻意区别于任何平台默认调色板的主题中立色——断言只认 option.palette。
_HIGHLIGHT = QColor(24, 98, 51)
_HIGHLIGHTED_TEXT = QColor(250, 250, 210)
# 占位/文件名断言同样只认 option.palette 的角色色（非平台默认值）。
_WINDOW = QColor(234, 236, 240)
_PLACEHOLDER_FG = QColor(120, 120, 128)
_BASE = QColor(255, 255, 255)
_TEXT = QColor(26, 26, 26)

# 400×300 源图 KeepAspectRatio 装进 160×154 缩略框 → 160×120 居中。
_SCALED_W, _SCALED_H = 160, 120


class _StubIndex:
    """Minimal index stand-in: the delegate reads only ``data(role)``."""

    def __init__(self, thumbnail: object, name: str = "LEI00572.JPG",
                 badge: object = None) -> None:
        self._thumbnail = thumbnail
        self._name = name
        self._badge = badge

    def data(self, role: int) -> object:
        if role == THUMBNAIL_ROLE:
            return self._thumbnail
        if role == Qt.ItemDataRole.DisplayRole:
            return self._name
        if role == STATUS_BADGE_ROLE:
            return self._badge
        return None


def _write_source_image(tmp_path: Path) -> Path:
    """Solid-color lossless PNG → every painted thumbnail pixel is exact."""
    source = tmp_path / "sample.png"
    Image.new("RGB", (400, 300), _SOURCE_COLOR).save(source)
    return source


@pytest.fixture(autouse=True)
def _qt_app(qapp):
    """Direct QPainter probes require a live QApplication (no qtbot here)."""


def _pixmap_rect() -> QRect:
    """The scaled-pixmap rect exactly as the delegate computes it."""
    box_left = _CELL.left() + _CARD_PAD
    box_top = _CELL.top() + _CARD_PAD
    box_width = _CELL.width() - 2 * _CARD_PAD
    box_height = min(
        _THUMBNAIL_BOX,
        max(1, _CELL.height() - _TEXT_HEIGHT - 2 * _CARD_PAD),
    )
    return QRect(
        box_left + (box_width - _SCALED_W) // 2,
        box_top + (box_height - _SCALED_H) // 2,
        _SCALED_W,
        _SCALED_H,
    )


def _placeholder_rect() -> QRect:
    """The placeholder rect exactly as the delegate computes it（整个缩略框）."""
    box_left = _CELL.left() + _CARD_PAD
    box_top = _CELL.top() + _CARD_PAD
    box_width = _CELL.width() - 2 * _CARD_PAD
    box_height = min(
        _THUMBNAIL_BOX,
        max(1, _CELL.height() - _TEXT_HEIGHT - 2 * _CARD_PAD),
    )
    return QRect(box_left, box_top, box_width, box_height)


def _pill_rect(badge_text: str, option: QStyleOptionViewItem) -> QRect:
    """The status-pill rect exactly as the delegate computes it."""
    metrics = QFontMetrics(option.font)
    chip_width = metrics.horizontalAdvance(badge_text) + 2 * 6  # _PADDING
    chip_height = metrics.height() + 2
    rect = _pixmap_rect()
    return QRect(
        rect.right() - chip_width - _BADGE_PILL_MARGIN,
        rect.top() + _BADGE_PILL_MARGIN,
        chip_width,
        chip_height,
    )


def _badge_origin(rect: QRect | None = None) -> QPoint:
    """The check-badge origin for a photo/placeholder rect (delegate formula)."""
    target = _pixmap_rect() if rect is None else rect
    return QPoint(target.left() + _CHECK_BADGE_MARGIN, target.top() + _CHECK_BADGE_MARGIN)


def _make_option(selected: bool, hovered: bool = False) -> QStyleOptionViewItem:
    option = QStyleOptionViewItem()
    option.rect = QRect(_CELL)
    option.state = QStyle.StateFlag.State_Enabled
    if selected:
        option.state |= QStyle.StateFlag.State_Selected
    if hovered:
        option.state |= QStyle.StateFlag.State_MouseOver
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Highlight, _HIGHLIGHT)
    palette.setColor(QPalette.ColorRole.HighlightedText, _HIGHLIGHTED_TEXT)
    palette.setColor(QPalette.ColorRole.Base, _BASE)
    palette.setColor(QPalette.ColorRole.Text, _TEXT)
    palette.setColor(QPalette.ColorRole.Window, _WINDOW)
    palette.setColor(QPalette.ColorRole.PlaceholderText, _PLACEHOLDER_FG)
    option.palette = palette
    return option


def _paint(option: QStyleOptionViewItem, thumbnail: object, badge: object = None) -> QImage:
    image = QImage(option.rect.size(), QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    try:
        PhotoThumbnailDelegate().paint(painter, option, _StubIndex(thumbnail, badge=badge))
    finally:
        painter.end()
    return image


def test_unselected_cell_has_no_selection_visuals(tmp_path: Path) -> None:
    source = _write_source_image(tmp_path)
    image = _paint(_make_option(selected=False), source)
    rect = _pixmap_rect()
    # 内缘描边应在的位置必须仍是照片本色；左上角没有任何 Highlight 色块。
    assert image.pixelColor(rect.left() + 1, rect.center().y()) == QColor(*_SOURCE_COLOR)
    assert image.pixelColor(rect.right() - 1, rect.center().y()) == QColor(*_SOURCE_COLOR)
    badge = _badge_origin()
    for x in range(badge.x(), badge.x() + _CHECK_BADGE_SIZE):
        for y in range(badge.y(), badge.y() + _CHECK_BADGE_SIZE):
            assert image.pixelColor(x, y) != _HIGHLIGHT


def test_selected_cell_draws_inner_stroke_and_badge(tmp_path: Path) -> None:
    source = _write_source_image(tmp_path)
    option = _make_option(selected=True)
    image = _paint(option, source)
    highlight = option.palette.color(QPalette.ColorRole.Highlight)
    highlighted_text = option.palette.color(QPalette.ColorRole.HighlightedText)
    rect = _pixmap_rect()
    # 内缘描边：色值 == 交给委托的活调色板 Highlight（非固定 RGB）。
    assert image.pixelColor(rect.left() + 1, rect.center().y()) == highlight
    assert image.pixelColor(rect.right() - 1, rect.center().y()) == highlight
    assert image.pixelColor(rect.top() + rect.width() // 2, rect.top() + 1) == highlight
    # 照片本体不被整体覆盖（描边只吃边缘 ≤2px）。
    assert image.pixelColor(rect.center()) == QColor(*_SOURCE_COLOR)
    # 勾选章：Highlight 圆片填充 + HighlightedText 几何折线（零字体依赖）。
    badge = _badge_origin()
    assert image.pixelColor(badge.x() + 3, badge.y() + 3) == highlight
    assert image.pixelColor(badge.x() + 9, badge.y() + 8) == highlighted_text


def test_selection_visuals_survive_hover_combinations(tmp_path: Path) -> None:
    """§22：Selected+Hovered 不丢失描边/章，Unselected+Hovered 不误画。"""
    source = _write_source_image(tmp_path)
    rect = _pixmap_rect()
    badge = _badge_origin()

    selected_hovered = _paint(_make_option(selected=True, hovered=True), source)
    assert selected_hovered.pixelColor(rect.left() + 1, rect.center().y()) == _HIGHLIGHT
    assert selected_hovered.pixelColor(badge.x() + 3, badge.y() + 3) == _HIGHLIGHT

    unselected_hovered = _paint(_make_option(selected=False, hovered=True), source)
    assert unselected_hovered.pixelColor(
        rect.left() + 1, rect.center().y()
    ) == QColor(*_SOURCE_COLOR)
    assert unselected_hovered.pixelColor(badge.x() + 3, badge.y() + 3) != _HIGHLIGHT


# ── 阶段 2 照片占位（2026-11-22）：无缩略图 → 同一卡片内的中性占位卡 ──


def _assert_placeholder_card(option: QStyleOptionViewItem, image: QImage) -> None:
    """Shared probes: neutral placeholder base + some placeholder content.

    断言全部相对 option.palette（与 Highlight 同一契约）；「内容存在」用采样
    网格而非具体像素——图标字体在 Windows 有、CI Linux 无，两种降级都必须
    通过（有图标看图标，无图标看「暂无缩略图」文字）。
    """
    box = _placeholder_rect()
    # 占位底：与缩略框同几何的中性圆角矩形（取点避开居中图标/文字与圆角）。
    assert image.pixelColor(box.left() + 4, box.center().y()) == _WINDOW
    assert _WINDOW != _BASE  # 占位底必须与卡片底色拉开层次（防白底白块）。
    # 占位内容（图标或文字）确实画上了：内部网格里必有非占位底的像素。
    content = [
        image.pixelColor(x, y) != _WINDOW
        for x in range(box.left() + 8, box.right() - 8, 4)
        for y in range(box.top() + 8, box.bottom() - 8, 4)
    ]
    assert any(content)


def _assert_filename_painted(option: QStyleOptionViewItem, image: QImage) -> None:
    """文件名始终在卡片底部以 Text 角色绘制（占位/正常图同一契约）。"""
    text_rect = QRect(
        _CELL.left() + _CARD_PAD,
        _placeholder_rect().bottom() + 2,
        _CELL.width() - 2 * _CARD_PAD,
        _TEXT_HEIGHT,
    )
    dark_pixels = [
        image.pixelColor(x, y)
        for x in range(text_rect.left(), text_rect.right() + 1, 2)
        for y in range(text_rect.top(), text_rect.bottom() + 1, 2)
        if image.pixelColor(x, y) == _TEXT
    ]
    assert dark_pixels  # 文件名字形的核心像素 == 调色板 Text（可读）


@pytest.mark.parametrize("thumbnail", [None, Path("Z:/definitely/missing/thumb.png")])
def test_unselected_placeholder_card_replaces_platform_fallback(
    tmp_path: Path, thumbnail: object,
) -> None:
    """None / 路径不存在 → 中性占位卡，不再走平台裸文本项。"""
    option = _make_option(selected=False)
    image = _paint(option, thumbnail)
    _assert_placeholder_card(option, image)
    _assert_filename_painted(option, image)
    # 未选中占位卡：没有任何 Highlight 选中视觉。
    box = _placeholder_rect()
    assert image.pixelColor(box.left() + 1, box.center().y()) != _HIGHLIGHT
    badge = _badge_origin(box)
    assert image.pixelColor(badge.x() + 3, badge.y() + 3) != _HIGHLIGHT


def test_unselected_placeholder_card_for_undecodable_file(tmp_path: Path) -> None:
    """解码失败（垃圾字节）→ 同样的中性占位卡。"""
    garbage = tmp_path / "corrupt.png"
    garbage.write_bytes(b"this is not an image")
    assert garbage.is_file()  # 存在但不可解码——占位路径的唯一触发方式
    option = _make_option(selected=False)
    image = _paint(option, garbage)
    _assert_placeholder_card(option, image)
    _assert_filename_painted(option, image)


def test_selected_placeholder_card_draws_stroke_and_badge() -> None:
    """选中无图卡：Highlight 内缘描边 + 勾选章照常画（占位卡一视同仁）。"""
    option = _make_option(selected=True)
    image = _paint(option, None)
    highlight = option.palette.color(QPalette.ColorRole.Highlight)
    highlighted_text = option.palette.color(QPalette.ColorRole.HighlightedText)
    box = _placeholder_rect()
    # 内缘描边贴占位矩形（与照片描边同一几何公式）。
    assert image.pixelColor(box.left() + 1, box.center().y()) == highlight
    assert image.pixelColor(box.right() - 1, box.center().y()) == highlight
    assert image.pixelColor(box.left() + box.width() // 2, box.top() + 1) == highlight
    # 勾选章：Highlight 圆片 + HighlightedText 折线（几何绘制，零字体依赖）。
    badge = _badge_origin(box)
    assert image.pixelColor(badge.x() + 3, badge.y() + 3) == highlight
    assert image.pixelColor(badge.x() + 9, badge.y() + 8) == highlighted_text
    # 占位底色不被整体覆盖（描边只吃边缘 ≤2px）。
    assert image.pixelColor(box.left() + 4, box.center().y()) == _WINDOW
    # 文件名仍以 Text 角色绘制（选中不吞掉可读性）。
    _assert_filename_painted(option, image)


def test_placeholder_text_key_is_frozen_ui_text() -> None:
    """占位文案来自 ui_text 冻结键——零硬编码中文（委托层契约）。"""
    assert text.PHOTO_THUMBNAIL_PLACEHOLDER == "暂无缩略图"


def test_name_color_stays_on_card_text_role() -> None:
    """选中描边/勾选章承载选择态，文件名始终在 Base 卡面保持可读。"""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1a1a1a"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    assert name_color(palette, True) == palette.color(QPalette.ColorRole.Text)
    assert name_color(palette, False) == palette.color(QPalette.ColorRole.Text)
    assert name_color(palette, True) != palette.color(QPalette.ColorRole.Base)


# ── G-4 → 参考图基线（Owner 2026-10-30）：状态角标＝缩略图右上角语义胶囊 ──


def test_pill_colors_map_semantics_by_text() -> None:
    """复合串按语义判定：拒绝>通过>待审核>已归档，其余中性。"""
    assert pill_colors("已拒绝")[0] == QColor("#c62828")
    assert pill_colors("已通过 · 已归档")[0] == QColor("#107c10")
    assert pill_colors("待审核")[0] == QColor("#b45309")
    assert pill_colors("已归档")[0] == QColor("#1f4e79")
    neutral_bg, neutral_fg = pill_colors("未匹配")
    assert neutral_fg == QColor("#ffffff")
    assert neutral_bg.alpha() == 150  # 原黑签语义（半透明中性）


def test_status_badge_paints_pill_inside_pixmap(tmp_path: Path) -> None:
    """状态胶囊贴在实际缩略图右上角（竖图/横图都不再悬浮错位）。"""
    source = _write_source_image(tmp_path)
    option = _make_option(selected=False)
    image = _paint(option, source, badge="待审核")
    chip = _pill_rect("待审核", option)
    bg, fg = pill_colors("待审核")
    # 胶囊底色（取样避开居中文本的字形）＝语义 warning 橙。
    assert image.pixelColor(chip.left() + 1, chip.center().y()) == bg
    # 胶囊必须完全落在缩略图矩形内（对齐参考图「内嵌」语义）。
    pixmap = _pixmap_rect()
    assert pixmap.contains(chip)
    # 未选中态：勾选章区域依旧无 Highlight（选中视觉只属于选中态）。
    badge = _badge_origin()
    assert image.pixelColor(badge.x() + 3, badge.y() + 3) != _HIGHLIGHT


def test_status_pill_colors_differ_by_status(tmp_path: Path) -> None:
    """已通过（绿）与已拒绝（红）在照片上画出不同的语义底色。"""
    source = _write_source_image(tmp_path)
    option = _make_option(selected=False)
    approved = _paint(option, source, badge="已通过")
    rejected = _paint(option, source, badge="已拒绝")
    approved_chip = _pill_rect("已通过", option)
    rejected_chip = _pill_rect("已拒绝", option)
    assert (
        approved.pixelColor(approved_chip.left() + 1, approved_chip.center().y())
        == pill_colors("已通过")[0]
    )
    assert (
        rejected.pixelColor(rejected_chip.left() + 1, rejected_chip.center().y())
        == pill_colors("已拒绝")[0]
    )
