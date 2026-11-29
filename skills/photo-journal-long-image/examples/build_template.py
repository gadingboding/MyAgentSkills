"""单次行程长图组装的最小模板。

每次新行程可复制改写此模板：
1. 先看照片光线，从预设里挑合适的主题，按需要微调主点缀色或背景色。
2. 替换照片路径、标题与基于用户口述整理的内容。
3. 单个地点超过约 6-7 张图时拆成上下两篇，下篇页眉加 compact=True。
"""

import sys
from pathlib import Path

# 从同 skill 的 scripts/ 引入通用引擎
SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from collage_engine import LayoutConfig, MobileLongImageBuilder, PhotoSpec, make_theme


def build_example(photo_dir: Path, out_dir: Path) -> Path:
    # 按照片光线选预设，也可直接覆盖任意字段：
    # 白天浅色预设："daylight_paper" / "warm_cream" / "forest_day"
    # 傍晚夜景预设："night_ink" / "dusk_plum" / "coastal_night"
    theme = make_theme(
        "daylight_paper",
        accent=(76, 110, 128),  # 可选：替换为从照片中提取的点缀色
    )

    # 可选：通过 LayoutConfig 调整宽幅缩放、字号或开启时间点显示
    layout = LayoutConfig(
        scale=1.3333333,  # 输出 1440px 宽
        show_time=False,  # 设为 True 时显示章节 time_range 与照片 time_label
    )

    mb = MobileLongImageBuilder(theme=theme, layout=layout)

    mb.add_masthead(
        eyebrow="2026.11.29  ·  01",
        meta_right="PLACE NAME",
        title="地点标题",
        lead="开头引言，基于用户说的内容整理。",
    )

    mb.add_section(
        index_label="01",
        title="分段小标题",
        body="这里写基于用户口述整理的经过或想法。",
        time_range="14:00 — 15:30",  # 仅 show_time=True 时渲染
    )
    mb.add_photo(PhotoSpec(photo_dir / "photo_01.jpg", caption="简洁图注", time_label="14:10"))
    mb.add_photo(PhotoSpec(photo_dir / "photo_02.jpg", caption="简洁图注", time_label="14:35"))

    mb.add_callout_note("结尾随想，或过渡到下一站的衔接句。")
    mb.add_colophon("2026.11.29  ·  地点标题")

    # 调整 quality（90-95）控制成品在 2-3 MB 左右
    return mb.render(out_dir / "01_地点标题.jpg", quality=92)
