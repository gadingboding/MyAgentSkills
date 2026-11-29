---
name: photo-journal-long-image
description: >-
  将本地旅行或日常照片与用户口述/文字记录整理成适合手机直接阅读的单列图文长图。
  当用户希望把照片拼成长图、画册或图文游记，并根据照片实际光线定制主题配色时使用此 skill。
---

# 手机端图文长图制作（Photo Journal Long Image）

将本地照片文件夹与用户口述的经历整理为清晰、适合手机免缩放直读的单列长图。

## 目录说明

- 通用渲染引擎：[collage_engine.py](./scripts/collage_engine.py)（不含任何写死的图片或文案，供每次行程复用或按需微调）
- 调用模板：[build_template.py](./examples/build_template.py)（新建行程脚本时的最小参考）

运行依赖：`pillow`（若未安装可执行 `uv add pillow`）以及任意支持中文的字体（引擎会自动探测系统可用中文字体，也可通过 `FontConfig` 指定自定义字体文件）。

## 工作流程

1. **先看照片**：写脚本前必须逐张读取照片，确认实际光线（白天/阴天/傍晚/夜景）、画面主体与自然顺序。
2. **按实际光线选主题或改配色（不要机械复用黑底）**：
   - 白天 / 明亮户外 / 室内：优先从 `"daylight_paper"`（浅纸白）、`"warm_cream"`（暖米白）、`"forest_day"`（浅雾绿）起步（浅色主题已配合深色细描边、轻投影 `shadow_alpha ~ 20-26` 与 `glow_strength = 0.0`）。
   - 傍晚 / 晚霞 / 夜景：优先从 `"dusk_plum"`（暮紫炭黑）、`"coastal_night"`（海湾深蓝灰）、`"night_ink"`（暖炭墨黑）起步。
   - 鼓励用 `make_theme("<预设名>", accent=(...), bg=(...))` 从实际照片里提取点缀色，或直接按需修改 [collage_engine.py](./scripts/collage_engine.py) 中的主题与排版参数。
3. **单列排版与拆分**：
   - 采用**纯单列全幅原比例**从上到下排列（不做并排拼图），每张图下方配简短小标题。
   - 单个地点超过约 6–7 张照片（或长宽比超过 `1:7`）时，按自然段落拆分为「上 / 下」两张，续篇页眉设 `compact=True`。
   - 同一趟行程包含多个地点时，做好上一张结尾到下一张开头的自然衔接，注意不要把同一句话重复两遍。
4. **编写当次行程的生成脚本**：参考 [build_template.py](./examples/build_template.py) 引入引擎，写入当次照片路径与文案，输出到 `output/`。
5. **生成后必须自审视觉效果**：
   - 检查输出尺寸与体积（默认宽约 `1440px`，单张体积控制在 `2–3 MB` 左右，可通过 `LayoutConfig.scale` 和 `render(..., quality=...)` 调节）。
   - 将长图按手机视口高度切片后用 `read_file` 亲自查看，修掉单字成行、裁切不当、对比度不足或多余留白后再交付。

## 内容整理准则

- **以用户所说为准，不要加戏**：写什么、用什么语气完全跟着用户的口述或文字走，只做顺畅的整理和分段；不要擅自脑补情绪、堆砌形容词、强行加抒情过渡句或结尾金句。
- **不擅自补充专有名词**：用户说「一个学校」「海边的塔」就按原话写，不要从照片招牌里抄出官方全称硬塞进文案。
- **时间线与时间点（默认关闭，按需开启）**：默认 `LayoutConfig(show_time=False)` 不展示具体时刻；如果某次行程需要记录时间顺序，开启 `show_time=True` 并传入 `time_range` / `time_label` 即可显示。

## 常用修改速查

- **改配色 / 换明暗主题**：改 [collage_engine.py](./scripts/collage_engine.py) 里的 `PRESET_THEMES`，或在调用时用 `make_theme()` 覆盖字段（`bg` 背景、`surface` 卡片底、`text_*` 各级字色、`accent` 主点缀色、`photo_border` 照片细边、`shadow_alpha` 阴影深浅、`glow_strength` 顶部微光）。
- **改手机端字号与留白**：改 `LayoutConfig`（默认基于 `1080px` 逻辑宽、`body_size=40`，每行约 21–22 个汉字，手机无需缩放即可舒适阅读）。
- **换自定义字体**：默认自动探测系统可用中文字体；想换指定字体时，传 `FontConfig(serif_regular="/path/to/font.ttf", ...)` 给 `MobileLongImageBuilder` 即可。
- **开关时间点显示**：`LayoutConfig(show_time=True)` 开启后，会渲染 `add_section(..., time_range=...)` 和 `PhotoSpec(..., time_label=...)`；为 `False` 时即使传了也不会显示。
- **改清晰度与文件大小**：调 `LayoutConfig(scale=...)` 和 `mb.render(path, quality=...)`。
- **增减版式组件**：直接修改或扩展 `MobileLongImageBuilder` 的方法（`add_masthead` 页眉、`add_section` 章节、`add_text` 纯正文、`add_photo` 单图+图注、`add_callout_note` 随想卡片、`add_colophon` 落款）。
