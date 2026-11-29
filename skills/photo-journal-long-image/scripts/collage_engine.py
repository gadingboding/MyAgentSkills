"""手机端优先的高分单列图文长图渲染引擎（基于 Pillow）。

使用新主题或微调版式时，重点改下面三个区域即可：
1. 字体配置：FontConfig（默认自动探测系统可用中文字体，也可手动指定字体文件）
2. 主题配色：Theme / PRESET_THEMES / make_theme()（白天浅色与夜景暗色预设）
3. 排版字号：LayoutConfig（字号、行高、边距、缩放倍率 scale、时间开关 show_time）
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

# ── 1. 字体配置（自动探测系统可用中文字体，也可手动指定） ────────────────────
# 常见系统字体候选（按 衬线/无衬线 分类），跨 Linux / macOS / Windows 自动回退
_SERIF_CANDIDATES: dict[str, list[tuple[str, int]]] = {
    "serif_bold": [
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 2),
        ("/usr/share/fonts/noto-cjk/NotoSerifCJK-Bold.ttc", 2),
        ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
        ("C:/Windows/Fonts/simsun.ttc", 0),
    ],
    "serif_semibold": [
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-SemiBold.ttc", 2),
        ("/usr/share/fonts/noto-cjk/NotoSerifCJK-SemiBold.ttc", 2),
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 2),
        ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
        ("C:/Windows/Fonts/simsun.ttc", 0),
    ],
    "serif_regular": [
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 2),
        ("/usr/share/fonts/noto-cjk/NotoSerifCJK-Regular.ttc", 2),
        ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
        ("C:/Windows/Fonts/simsun.ttc", 0),
    ],
}

_SANS_CANDIDATES: dict[str, list[tuple[str, int]]] = {
    "sans_bold": [
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2),
        ("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc", 2),
        ("/System/Library/Fonts/PingFang.ttc", 0),
        ("C:/Windows/Fonts/msyhbd.ttc", 0),
    ],
    "sans_medium": [
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc", 2),
        ("/usr/share/fonts/noto-cjk/NotoSansCJK-Medium.ttc", 2),
        ("/System/Library/Fonts/PingFang.ttc", 0),
        ("C:/Windows/Fonts/msyh.ttc", 0),
    ],
    "sans_regular": [
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
        ("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", 2),
        ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
        ("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf", 0),
        ("/System/Library/Fonts/PingFang.ttc", 0),
        ("C:/Windows/Fonts/msyh.ttc", 0),
    ],
}


@dataclass(frozen=True)
class FontConfig:
    """可选自定义字体路径（任意留空项将自动回退到系统可用中文字体）。"""

    serif_bold: str | Path | None = None
    serif_semibold: str | Path | None = None
    serif_regular: str | Path | None = None
    sans_bold: str | Path | None = None
    sans_medium: str | Path | None = None
    sans_regular: str | Path | None = None
    ttc_index: int = 0  # 自定义 .ttc 字体集合时的子字体索引

# 中文排版避头尾禁则字符集
NO_START_CHARS = set("，。、；：！？）》】」』”’·…—.,;:!?)")
NO_END_CHARS = set("（《【「『“‘(")


# ── 2. 主题与预设配色（按照片实际光线选用或微调） ─────────────────────────
@dataclass(frozen=True)
class Theme:
    """颜色主题配置，可按每组照片的实际光线和色调自由调整。"""

    bg: tuple[int, int, int]               # 画布底色
    surface: tuple[int, int, int]          # 随想/过渡卡片底色
    text_primary: tuple[int, int, int]     # 主标题、引言、卡片正文颜色
    text_body: tuple[int, int, int]        # 章节正文颜色
    text_caption: tuple[int, int, int]     # 照片下方小标题颜色
    text_muted: tuple[int, int, int]       # 右上角副标与底部落款颜色
    accent: tuple[int, int, int]           # 主点缀色（眉标、编号、色条、图注色块）
    accent_secondary: tuple[int, int, int] # 次点缀色（主标题下短双色条的第二段）
    divider: tuple[int, int, int]          # 分割线与卡片边框色
    photo_border: tuple[int, int, int, int]# 照片 1px 细描边 RGBA（深底用浅白、浅底用浅灰黑）
    shadow_alpha: int = 80                 # 照片投影透明度（暗色主题约 85-95，浅色主题约 18-28）
    glow_color: tuple[int, int, int] = (214, 167, 92)
    glow_strength: float = 0.05            # 顶部微光强度（浅色纸面建议设 0.0）


PRESET_THEMES: dict[str, Theme] = {
    # ── 白天 / 浅色主题 ──
    "daylight_paper": Theme(  # 浅纸白：通用白天、城市街拍、阴天、室内
        bg=(247, 245, 240),
        surface=(239, 236, 229),
        text_primary=(28, 30, 34),
        text_body=(58, 61, 67),
        text_caption=(108, 111, 116),
        text_muted=(136, 138, 142),
        accent=(68, 102, 126),
        accent_secondary=(176, 108, 86),
        divider=(218, 214, 206),
        photo_border=(0, 0, 0, 22),
        shadow_alpha=24,
        glow_color=(255, 255, 255),
        glow_strength=0.0,
    ),
    "warm_cream": Theme(  # 暖米白：晴天午后、老建筑、咖啡馆、暖色调画面
        bg=(246, 241, 232),
        surface=(238, 231, 219),
        text_primary=(38, 33, 28),
        text_body=(72, 65, 58),
        text_caption=(118, 110, 100),
        text_muted=(144, 136, 126),
        accent=(174, 104, 68),
        accent_secondary=(116, 132, 106),
        divider=(219, 210, 196),
        photo_border=(40, 30, 20, 24),
        shadow_alpha=24,
        glow_color=(240, 220, 190),
        glow_strength=0.0,
    ),
    "forest_day": Theme(  # 浅雾绿：爬山、公园、植物、自然徒步
        bg=(242, 245, 242),
        surface=(232, 238, 233),
        text_primary=(26, 36, 30),
        text_body=(56, 68, 60),
        text_caption=(102, 114, 106),
        text_muted=(130, 140, 134),
        accent=(68, 114, 88),
        accent_secondary=(158, 132, 86),
        divider=(210, 219, 212),
        photo_border=(20, 36, 26, 22),
        shadow_alpha=22,
        glow_color=(220, 236, 224),
        glow_strength=0.0,
    ),
    # ── 傍晚 / 夜景暗色主题 ──
    "night_ink": Theme(  # 暖炭墨黑：城市夜行、街景灯火
        bg=(16, 18, 22),
        surface=(25, 28, 35),
        text_primary=(242, 236, 227),
        text_body=(212, 206, 196),
        text_caption=(172, 166, 158),
        text_muted=(144, 138, 130),
        accent=(214, 167, 92),
        accent_secondary=(188, 76, 74),
        divider=(48, 52, 60),
        photo_border=(255, 255, 255, 30),
        shadow_alpha=90,
        glow_color=(214, 167, 92),
        glow_strength=0.055,
    ),
    "dusk_plum": Theme(  # 暮紫炭黑：傍晚、红霞、山景日落
        bg=(18, 17, 22),
        surface=(27, 26, 33),
        text_primary=(242, 236, 229),
        text_body=(212, 206, 198),
        text_caption=(174, 168, 164),
        text_muted=(146, 140, 136),
        accent=(222, 138, 118),
        accent_secondary=(142, 132, 176),
        divider=(50, 48, 58),
        photo_border=(255, 255, 255, 30),
        shadow_alpha=90,
        glow_color=(222, 138, 118),
        glow_strength=0.055,
    ),
    "coastal_night": Theme(  # 海湾深蓝灰：海边夜色、码头、蓝调时刻
        bg=(14, 18, 23),
        surface=(22, 27, 35),
        text_primary=(241, 236, 228),
        text_body=(210, 205, 196),
        text_caption=(170, 166, 160),
        text_muted=(142, 139, 134),
        accent=(212, 158, 94),
        accent_secondary=(196, 102, 72),
        divider=(46, 52, 62),
        photo_border=(255, 255, 255, 30),
        shadow_alpha=90,
        glow_color=(212, 158, 94),
        glow_strength=0.055,
    ),
}


def make_theme(base: str = "daylight_paper", **overrides) -> Theme:
    """基于某套预设主题，只覆盖需要微调的颜色字段。"""
    return replace(PRESET_THEMES[base], **overrides)


# ── 3. 版式与字号参数（默认按手机端免缩放直读调校） ────────────────────────
@dataclass(frozen=True)
class LayoutConfig:
    """基于 1080px 逻辑宽度的排版尺寸，渲染时统一按 scale 缩放。"""

    base_width: int = 1080
    margin: int = 56
    scale: float = 1.3333333  # 1080 * 1.333 -> 输出 1440px 宽（JPG 约 2-3 MB）
    title_size: int = 74
    compact_title_size: int = 58
    section_title_size: int = 46
    body_size: int = 40       # 每行约 21-22 个汉字，手机直读无需放大
    body_line_height: int = 68
    callout_size: int = 38
    callout_line_height: int = 64
    caption_size: int = 28
    meta_size: int = 24
    photo_radius: int = 12
    show_time: bool = False   # 时间线/时间点开关：默认关闭，需要时设为 True


@dataclass
class PhotoSpec:
    """单张全幅照片配置。"""

    path: str | Path
    caption: str = ""
    time_label: str = ""                     # 可选时间点（仅 LayoutConfig.show_time=True 时显示）
    focal: tuple[float, float] = (0.5, 0.5)  # 仅在设置了 aspect_override 需要裁切时生效
    aspect_override: float | None = None     # None 表示保持原图横竖比例，不做裁切
    enhance_contrast: float = 1.03
    enhance_color: float = 1.02
    sharpen: bool = True


# ── 4. 渲染实现（一般无需修改） ────────────────────────────────────────────
def _fc_match_zh(pattern: str) -> tuple[str, int] | None:
    """在支持 fontconfig 的系统上自动查找任意可用中文字体。"""
    if not shutil.which("fc-match"):
        return None
    try:
        out = subprocess.check_output(
            ["fc-match", "-f", "%{file}\n%{index}\n", pattern],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        ).splitlines()
        if out and Path(out[0]).exists():
            idx = int(out[1]) if len(out) > 1 and out[1].isdigit() else 0
            return out[0], idx
    except Exception:
        return None
    return None


class FontPack:
    def __init__(self, config: FontConfig | None = None) -> None:
        self.config = config or FontConfig()
        self._cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
        self._resolved: dict[str, tuple[str, int]] = {}

    def _resolve(self, style: str) -> tuple[str, int]:
        if style in self._resolved:
            return self._resolved[style]

        # 1. 优先使用用户通过 FontConfig 显式指定的字体
        custom = getattr(self.config, style, None)
        if custom is not None:
            result = (str(custom), self.config.ttc_index)
            self._resolved[style] = result
            return result

        # 2. 按常见系统路径自动探测
        candidates = _SERIF_CANDIDATES.get(style) or _SANS_CANDIDATES.get(style) or []
        for path_str, idx in candidates:
            if Path(path_str).exists():
                result = (path_str, idx)
                self._resolved[style] = result
                return result

        # 3. 通过 fontconfig 兜底查找任意可用中文字体
        fc_pattern = ":lang=zh:family=serif" if style.startswith("serif") else ":lang=zh:family=sans-serif"
        for pat in (fc_pattern, ":lang=zh"):
            found = _fc_match_zh(pat)
            if found:
                self._resolved[style] = found
                return found

        raise FileNotFoundError(f"未找到可用中文字体（{style}），请通过 FontConfig 指定字体文件路径。")

    def get(self, style: str, size: int) -> ImageFont.FreeTypeFont:
        key = (style, size)
        if key not in self._cache:
            path_str, idx = self._resolve(style)
            try:
                self._cache[key] = ImageFont.truetype(path_str, size=size, index=idx)
            except OSError:
                self._cache[key] = ImageFont.truetype(path_str, size=size, index=0)
        return self._cache[key]


def measure_tracked_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    tracking: float = 0.0,
) -> float:
    if not text:
        return 0.0
    if tracking == 0.0:
        return draw.textlength(text, font=font)
    total = 0.0
    for idx, ch in enumerate(text):
        total += draw.textlength(ch, font=font)
        if idx < len(text) - 1:
            total += tracking
    return total


def draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    pos: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
    tracking: float = 0.0,
) -> float:
    x, y = pos
    if tracking == 0.0:
        draw.text((x, y), text, font=font, fill=fill)
        return draw.textlength(text, font=font)
    cur_x = x
    for idx, ch in enumerate(text):
        draw.text((cur_x, y), ch, font=font, fill=fill)
        cur_x += draw.textlength(ch, font=font)
        if idx < len(text) - 1:
            cur_x += tracking
    return cur_x - x


def wrap_cjk_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: float,
    tracking: float = 0.0,
) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        cur = ""
        cur_w = 0.0
        for ch in paragraph:
            ch_w = draw.textlength(ch, font=font)
            add_w = ch_w + (tracking if cur else 0.0)
            if cur and cur_w + add_w > max_width:
                if ch in NO_START_CHARS:
                    cur += ch
                    lines.append(cur)
                    cur = ""
                    cur_w = 0.0
                    continue
                if cur[-1] in NO_END_CHARS and len(cur) > 1:
                    carry = cur[-1]
                    lines.append(cur[:-1])
                    cur = carry + ch
                    cur_w = measure_tracked_text(draw, cur, font, tracking)
                    continue
                lines.append(cur)
                cur = ch
                cur_w = ch_w
            else:
                cur += ch
                cur_w += add_w
        if cur:
            lines.append(cur)
    return lines


def load_and_fit_photo(
    spec: PhotoSpec,
    target_w: int,
    target_h: int,
    radius: int,
    border_color: tuple[int, int, int, int],
    border_width: int = 1,
) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(spec.path)).convert("RGB")
    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h

    if abs(src_ratio - target_ratio) > 0.005:
        if src_ratio > target_ratio:
            new_w = int(round(src_h * target_ratio))
            left = int(round((src_w - new_w) * min(max(spec.focal[0], 0.0), 1.0)))
            img = img.crop((left, 0, left + new_w, src_h))
        else:
            new_h = int(round(src_w / target_ratio))
            top = int(round((src_h - new_h) * min(max(spec.focal[1], 0.0), 1.0)))
            img = img.crop((0, top, src_w, top + new_h))

    img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    if spec.enhance_contrast != 1.0:
        img = ImageEnhance.Contrast(img).enhance(spec.enhance_contrast)
    if spec.enhance_color != 1.0:
        img = ImageEnhance.Color(img).enhance(spec.enhance_color)
    if spec.sharpen:
        img = img.filter(ImageFilter.UnsharpMask(radius=0.8, percent=38, threshold=3))

    rgba = img.convert("RGBA")
    aa = 3
    mask_hi = Image.new("L", (target_w * aa, target_h * aa), 0)
    ImageDraw.Draw(mask_hi).rounded_rectangle(
        (0, 0, target_w * aa - 1, target_h * aa - 1),
        radius=radius * aa,
        fill=255,
    )
    rgba.putalpha(mask_hi.resize((target_w, target_h), Image.Resampling.LANCZOS))

    if border_color[3] > 0:
        rim = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
        ImageDraw.Draw(rim).rounded_rectangle(
            (0, 0, target_w - 1, target_h - 1),
            radius=radius,
            outline=border_color,
            width=border_width,
        )
        rgba = Image.alpha_composite(rgba, rim)

    return rgba


class MobileLongImageBuilder:
    """手机端单列图文长图构建器。"""

    def __init__(
        self,
        theme: Theme | str = "daylight_paper",
        layout: LayoutConfig | None = None,
        fonts: FontConfig | None = None,
    ) -> None:
        self.theme = PRESET_THEMES[theme] if isinstance(theme, str) else theme
        self.cfg = layout or LayoutConfig()
        self.scale = self.cfg.scale
        self.width = int(round(self.cfg.base_width * self.scale))
        self.margin = int(round(self.cfg.margin * self.scale))
        self.content_w = self.width - 2 * self.margin
        self.fonts = FontPack(fonts)
        self._ops: list[callable] = []
        self._ddraw = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        self.cursor_y = 0

    def px(self, logical: float) -> int:
        return int(round(logical * self.scale))

    def trk(self, logical: float) -> float:
        return logical * self.scale

    def font(self, style: str, logical_size: float) -> ImageFont.FreeTypeFont:
        return self.fonts.get(style, self.px(logical_size))

    def add_spacer(self, height: int) -> None:
        self.cursor_y += self.px(height)

    def add_masthead(
        self,
        eyebrow: str,
        title: str,
        lead: str = "",
        meta_right: str = "",
        compact: bool = False,
    ) -> None:
        """顶部页眉与引言；拆分为下篇时设 compact=True。"""
        y0 = self.cursor_y
        y = y0 + self.px(64 if not compact else 54)

        f_eye = self.font("sans_medium", self.cfg.meta_size)
        f_title = self.font("serif_bold", self.cfg.compact_title_size if compact else self.cfg.title_size)
        f_lead = self.font("serif_regular", self.cfg.body_size)

        lead_lines = (
            wrap_cjk_text(self._ddraw, lead, f_lead, self.content_w, tracking=self.trk(1.2))
            if lead
            else []
        )
        lead_lh = self.px(self.cfg.body_line_height)

        y_eye = y
        y_rule1 = y_eye + self.px(44)
        y_title = y_rule1 + self.px(42 if not compact else 34)
        y_accent = y_title + self.px(114 if not compact else 88)
        y_lead = y_accent + self.px(40)
        y_end = (
            y_lead + len(lead_lines) * lead_lh + self.px(30)
            if lead_lines
            else y_title + self.px(96)
        )

        def render(canvas: Image.Image, draw: ImageDraw.ImageDraw) -> None:
            if self.theme.glow_strength > 0:
                glow_h = min(self.px(560), y_end - y0 + self.px(100))
                glow = Image.new("RGBA", (self.width, glow_h), (0, 0, 0, 0))
                gd = ImageDraw.Draw(glow)
                cx, cy = self.width // 2, self.px(120)
                max_r = int(self.width * 0.68)
                gr, gg, gb = self.theme.glow_color
                for i in range(24, 0, -1):
                    frac = i / 24
                    r = int(max_r * frac)
                    alpha = int(255 * self.theme.glow_strength * ((1.0 - frac) ** 1.8))
                    if alpha > 0:
                        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(gr, gg, gb, alpha))
                glow = glow.filter(ImageFilter.GaussianBlur(radius=self.px(36)))
                canvas.alpha_composite(glow, (0, y0))

            draw_tracked_text(draw, (self.margin, y_eye), eyebrow, f_eye, self.theme.accent, self.trk(2.5))
            if meta_right:
                rw = measure_tracked_text(draw, meta_right, f_eye, self.trk(2.0))
                draw_tracked_text(
                    draw, (self.width - self.margin - rw, y_eye), meta_right, f_eye, self.theme.text_muted, self.trk(2.0)
                )

            draw.line((self.margin, y_rule1, self.width - self.margin, y_rule1), fill=self.theme.divider, width=max(1, self.px(1.5)))
            draw_tracked_text(
                draw, (self.margin, y_title), title, f_title, self.theme.text_primary, self.trk(8.0 if not compact else 5.0)
            )

            if not compact:
                bar_h = max(3, self.px(4))
                draw.rectangle((self.margin, y_accent, self.margin + self.px(64), y_accent + bar_h), fill=self.theme.accent)
                draw.rectangle((self.margin + self.px(74), y_accent, self.margin + self.px(90), y_accent + bar_h), fill=self.theme.accent_secondary)

            cy_l = y_lead
            for line in lead_lines:
                draw_tracked_text(draw, (self.margin, cy_l), line, f_lead, self.theme.text_primary, self.trk(1.2))
                cy_l += lead_lh

        self._ops.append(render)
        self.cursor_y = y_end

    def add_section(
        self,
        index_label: str,
        title: str,
        body: str = "",
        time_range: str = "",
    ) -> None:
        """带编号的章节标题与正文段落；time_range 仅在 show_time=True 时显示。"""
        y = self.cursor_y + self.px(18)
        f_idx = self.font("sans_bold", 26)
        f_title = self.font("serif_semibold", self.cfg.section_title_size)
        f_time = self.font("sans_regular", self.cfg.meta_size)
        f_body = self.font("serif_regular", self.cfg.body_size)

        y_rule = y
        y_head = y_rule + self.px(40)
        y_body = y_head + self.px(76)

        body_lines = (
            wrap_cjk_text(self._ddraw, body, f_body, self.content_w, tracking=self.trk(1.0))
            if body
            else []
        )
        body_lh = self.px(self.cfg.body_line_height)
        y_end = y_body + (len(body_lines) * body_lh + self.px(24) if body_lines else self.px(8))

        def render(canvas: Image.Image, draw: ImageDraw.ImageDraw) -> None:
            draw.line((self.margin, y_rule, self.width - self.margin, y_rule), fill=self.theme.divider, width=max(1, self.px(1.5)))
            draw.rectangle((self.margin, y_rule - self.px(1.5), self.margin + self.px(42), y_rule + self.px(1.5)), fill=self.theme.accent)

            draw_tracked_text(draw, (self.margin, y_head + self.px(16)), index_label, f_idx, self.theme.accent, self.trk(2.0))
            idx_w = measure_tracked_text(draw, index_label, f_idx, self.trk(2.0))
            sep_x = int(self.margin + idx_w + self.px(20))
            draw.line((sep_x, y_head + self.px(17), sep_x, y_head + self.px(49)), fill=self.theme.divider, width=max(2, self.px(2)))
            draw_tracked_text(draw, (sep_x + self.px(20), y_head), title, f_title, self.theme.text_primary, self.trk(2.5))

            if self.cfg.show_time and time_range:
                tw = measure_tracked_text(draw, time_range, f_time, self.trk(1.5))
                draw_tracked_text(
                    draw, (self.width - self.margin - tw, y_head + self.px(18)), time_range, f_time, self.theme.text_muted, self.trk(1.5)
                )

            cy = y_body
            for line in body_lines:
                draw_tracked_text(draw, (self.margin, cy), line, f_body, self.theme.text_body, self.trk(1.0))
                cy += body_lh

        self._ops.append(render)
        self.cursor_y = y_end

    def add_text(self, text: str) -> None:
        """不带章节编号的独立正文段。"""
        y = self.cursor_y + self.px(8)
        f_body = self.font("serif_regular", self.cfg.body_size)
        lines = wrap_cjk_text(self._ddraw, text, f_body, self.content_w, tracking=self.trk(1.0))
        lh = self.px(self.cfg.body_line_height)
        y_end = y + len(lines) * lh + self.px(24)

        def render(canvas: Image.Image, draw: ImageDraw.ImageDraw) -> None:
            cy = y
            for line in lines:
                draw_tracked_text(draw, (self.margin, cy), line, f_body, self.theme.text_body, self.trk(1.0))
                cy += lh

        self._ops.append(render)
        self.cursor_y = y_end

    def add_photo(self, spec: PhotoSpec) -> None:
        """单张全幅原比例照片 + 底部小标题。"""
        y = self.cursor_y + self.px(10)
        with Image.open(spec.path) as raw:
            src_w, src_h = ImageOps.exif_transpose(raw).size
        ratio = spec.aspect_override if spec.aspect_override else (src_w / src_h)

        w_px = self.content_w
        h_px = int(round(w_px / ratio))

        f_cap = self.font("sans_regular", self.cfg.caption_size)
        if self.cfg.show_time and spec.time_label:
            full_caption = f"{spec.time_label}  ·  {spec.caption}" if spec.caption else spec.time_label
        else:
            full_caption = spec.caption

        cap_lines = (
            wrap_cjk_text(self._ddraw, full_caption, f_cap, self.content_w - self.px(28), tracking=self.trk(1.2))
            if full_caption
            else []
        )
        cap_lh = self.px(42)
        cap_block_h = (self.px(20) + len(cap_lines) * cap_lh + self.px(32)) if cap_lines else self.px(38)
        y_end = y + h_px + cap_block_h

        def render(canvas: Image.Image, draw: ImageDraw.ImageDraw) -> None:
            radius = self.px(self.cfg.photo_radius)
            if self.theme.shadow_alpha > 0:
                pad = self.px(14)
                shadow = Image.new("RGBA", (w_px + pad * 2, h_px + pad * 2), (0, 0, 0, 0))
                ImageDraw.Draw(shadow).rounded_rectangle(
                    (pad, pad + self.px(4), pad + w_px - 1, pad + h_px + self.px(3)),
                    radius=radius,
                    fill=(0, 0, 0, self.theme.shadow_alpha),
                )
                shadow = shadow.filter(ImageFilter.GaussianBlur(radius=self.px(7)))
                canvas.alpha_composite(shadow, (self.margin - pad, y - pad))

            photo = load_and_fit_photo(
                spec, w_px, h_px, radius=radius, border_color=self.theme.photo_border, border_width=max(1, self.px(1))
            )
            canvas.alpha_composite(photo, (self.margin, y))

            if cap_lines:
                cy = y + h_px + self.px(22)
                draw.rectangle(
                    (self.margin + self.px(2), cy + self.px(10), self.margin + self.px(10), cy + self.px(26)),
                    fill=self.theme.accent,
                )
                for line in cap_lines:
                    draw_tracked_text(draw, (self.margin + self.px(24), cy), line, f_cap, self.theme.text_caption, self.trk(1.2))
                    cy += cap_lh

        self._ops.append(render)
        self.cursor_y = y_end

    def add_callout_note(self, text: str) -> None:
        """带左侧点缀条的独立感想/过渡卡片。"""
        y = self.cursor_y + self.px(8)
        pad_x = self.px(36)
        pad_top = self.px(32)
        pad_bottom = self.px(34)
        f_text = self.font("serif_regular", self.cfg.callout_size)

        inner_w = self.content_w - pad_x * 2 - self.px(12)
        lines = wrap_cjk_text(self._ddraw, text, f_text, inner_w, tracking=self.trk(1.0))
        lh = self.px(self.cfg.callout_line_height)
        text_block_h = (len(lines) - 1) * lh + self.px(48) if lines else 0
        card_h = pad_top + text_block_h + pad_bottom
        y_end = y + card_h + self.px(34)

        def render(canvas: Image.Image, draw: ImageDraw.ImageDraw) -> None:
            draw.rounded_rectangle(
                (self.margin, y, self.width - self.margin, y + card_h),
                radius=self.px(12),
                fill=self.theme.surface,
                outline=self.theme.divider,
                width=max(1, self.px(1.5)),
            )
            draw.rounded_rectangle(
                (self.margin + self.px(2), y + self.px(26), self.margin + self.px(8), y + card_h - self.px(26)),
                radius=self.px(3),
                fill=self.theme.accent,
            )
            cy = y + pad_top
            for line in lines:
                draw_tracked_text(draw, (self.margin + pad_x, cy), line, f_text, self.theme.text_primary, self.trk(1.0))
                cy += lh

        self._ops.append(render)
        self.cursor_y = y_end

    def add_colophon(self, footer_meta: str) -> None:
        """底部极简分割线与落款。"""
        y = self.cursor_y + self.px(26)
        f_meta = self.font("sans_regular", self.cfg.meta_size)
        y_rule = y
        y_meta = y_rule + self.px(42)
        y_end = y_meta + self.px(92)

        def render(canvas: Image.Image, draw: ImageDraw.ImageDraw) -> None:
            cx = self.width // 2
            rule_w = max(1, self.px(1.5))
            gap_c = self.px(26)
            draw.line((self.margin, y_rule, cx - gap_c, y_rule), fill=self.theme.divider, width=rule_w)
            draw.line((cx + gap_c, y_rule, self.width - self.margin, y_rule), fill=self.theme.divider, width=rule_w)
            d = self.px(7)
            draw.polygon([(cx, y_rule - d), (cx + d, y_rule), (cx, y_rule + d), (cx - d, y_rule)], fill=self.theme.accent)
            mw = measure_tracked_text(draw, footer_meta, f_meta, self.trk(2.5))
            draw_tracked_text(draw, ((self.width - mw) / 2, y_meta), footer_meta, f_meta, self.theme.text_muted, self.trk(2.5))

        self._ops.append(render)
        self.cursor_y = y_end

    def render(self, output_path: str | Path, quality: int = 92) -> Path:
        """渲染并导出长图；quality 建议 90-95，控制单张在 2-3 MB 左右。"""
        canvas = Image.new("RGBA", (self.width, self.cursor_y), (*self.theme.bg, 255))
        draw = ImageDraw.Draw(canvas)
        for op in self._ops:
            op(canvas, draw)

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        rgb = canvas.convert("RGB")
        if out.suffix.lower() in {".jpg", ".jpeg"}:
            rgb.save(out, format="JPEG", quality=quality, subsampling=0, optimize=True)
        else:
            rgb.save(out, format="PNG", optimize=True)
        return out
