<div align="center">

<h1>amazon-listing-kit</h1>

<p>在本地检查 RGB 255 与 85% 占比、自动修复主图，并渲染整套合规 listing 图。</p>

<p><a href="README.md">English</a> · <strong>简体中文</strong></p>

<p>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square" />
  <img alt="MIT License" src="https://img.shields.io/badge/License-MIT-22C55E?style=flat-square" />
  <img alt="MCP Server" src="https://img.shields.io/badge/MCP-Server-412991?style=flat-square" />
  <img alt="Agent Skill" src="https://img.shields.io/badge/Agent-Skill-D6B88D?style=flat-square" />
</p>

<img src="docs/assets/hero.jpg" alt="amazon-listing-kit 展示" width="100%" />

</div>

## 效果展示

<table>
  <tr>
    <td align="center" valign="top" width="33%">
      <img src="docs/assets/showcase-main.jpg" alt="MAIN — AURA S1 纯白背景主图" width="100%" />
      <br /><sub><b>MAIN</b></sub>
    </td>
    <td align="center" valign="top" width="33%">
      <img src="docs/assets/showcase-portrait.jpg" alt="杂志人像 — 金色时刻佩戴 AURA S1" width="100%" />
      <br /><sub><b>杂志人像</b></sub>
    </td>
    <td align="center" valign="top" width="33%">
      <img src="docs/assets/showcase-infographic.jpg" alt="PT01 — 卖点图：45dB 降噪，60 小时续航" width="100%" />
      <br /><sub><b>PT01 卖点图</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%">
      <img src="docs/assets/showcase-detail.jpg" alt="PT04 — 拉丝钛合金与缝线羊皮微距" width="100%" />
      <br /><sub><b>PT04 细节图</b></sub>
    </td>
    <td align="center" valign="top" width="33%">
      <img src="docs/assets/showcase-lifestyle.jpg" alt="生活场景 — 阳光咖啡馆人像" width="100%" />
      <br /><sub><b>生活场景</b></sub>
    </td>
    <td align="center" valign="top" width="33%">
      <img src="docs/assets/showcase-fit.jpg" alt="PT03 — 佩戴舒适：258g 超轻钛合金" width="100%" />
      <br /><sub><b>PT03 佩戴舒适</b></sub>
    </td>
  </tr>
</table>

<p align="center"><sub>AURA S1 示例套图由 Eluvana（<a href="https://app.eluvana.com">app.eluvana.com</a>）生成；合规检查、主图修复、ONNX 抠图和程序化槽位渲染由 amazon-listing-kit 在本地完成，全程不需要大模型 API Key。上方 MAIN 图已经过真实 <code>check_main_image</code> 校验：2000×2000、92% 占比、100% 纯白（RGB 255, 255, 255），6 项检查全部通过。</sub></p>

## 亮点

- **检查器** — 覆盖亚马逊主图的六项可量化规则：分辨率、1:1 画幅、格式 / 10 MB、纯白背景 **RGB 255, 255, 255**、产品占比 **85%**，以及边缘是否被裁切。
- **一键修复** — 把浅色或偏白的背景洗成真正的 RGB 255，重新构图到 2000×2000 画布，并返回一份新的检查报告。
- **Studio**（可选扩展）— 审查原图、用本地 ONNX 模型抠出产品，再程序化生成主图、卖点图、尺寸图、细节图、角度图、包装清单和对比图。生活场景图不在本工具范围内。
- **完全本地** — 不需要生成式模型 API Key，没有数据库，也没有计费。既是 [Agent Skill](https://agentskills.io)，也是 [MCP](https://modelcontextprotocol.io) 服务。

写给操作型 Agent 的 Skill 在 [`skills/amazon-listing-kit/SKILL.md`](skills/amazon-listing-kit/SKILL.md)：先做信息收集与事实抽取（避免文案槽位被凭空编造），再对照四套平台的合规矩阵，走完「诊断 → 抠图 → 修复 → 渲染 → 上传前质检」五步流程，并附带排障手册。各槽位的字数预算和「回应买家顾虑」的版式，在 [`skills/amazon-listing-kit/references/amazon-slot-playbook.md`](skills/amazon-listing-kit/references/amazon-slot-playbook.md)，按需加载。

## 安装

### Agent Skill

```bash
npx skills add blockCloth/amazon-listing-kit
```

### MCP 服务（检查 + 修复）

```bash
uvx --from git+https://github.com/blockCloth/amazon-listing-kit amazon-listing-kit
```

如需 Studio 扩展（抠图 + 整套 listing 渲染）：

```bash
uvx --from 'amazon-listing-kit[studio] @ git+https://github.com/blockCloth/amazon-listing-kit' amazon-listing-kit
```

也可以从本地仓库安装：

```bash
pip install -e .
pip install -e '.[studio]'   # 抠图 + 整套 listing
```

需要 Python 3.10+。基础依赖是 `fastmcp`、`pillow` 和 `pydantic`；`[studio]` 额外安装 `numpy` 和 `onnxruntime`。

### MCP 客户端配置

把服务加到 MCP 客户端（Claude Desktop、Cursor 等）：

```json
{
  "mcpServers": {
    "amazon-listing-kit": {
      "command": "uvx",
      "args": [
        "--from",
        "amazon-listing-kit[studio] @ git+https://github.com/blockCloth/amazon-listing-kit",
        "amazon-listing-kit"
      ]
    }
  }
}
```

如果只需要 `check_main_image` 和 `fix_main_image`，把 `--from` 参数里的 `[studio]` 去掉即可。

## MCP 工具

| 工具 | 扩展 | 作用 |
|---|---|---|
| `check_main_image(image_path, platform="amazon")` | 基础 | 输出亚马逊主图六项检查报告（`pass` / `warn` / `fail`）。 |
| `fix_main_image(image_path, output_path, size=2000, target_fill=0.88)` | 基础 | 清洗背景、重新构图到正方形画布，并再次检查。 |
| `inspect_and_cutout(image_path, output_path=None, model="isnet")` | `[studio]` | 检查分辨率 / 模糊 / 裁切，并用 ISNet 或 BiRefNet 导出 RGBA 抠图。 |
| `render_listing_set(cutout_path, output_dir, product_name, prefix="ASIN", slots=None, facts=None, platform="amazon")` | `[studio]` | 按 `{prefix}.{code}.jpg`（或对应平台的命名规则）渲染整套 listing 图。不需要 LLM Key。 |

在未安装扩展时调用 Studio 工具会抛出 `ImportError`，并提示安装 `amazon-listing-kit[studio]`。

## Python 快速开始

```python
from amazon_listing_kit.check import check_main_image
from amazon_listing_kit.fix import fix_main_image

report = check_main_image("mug.jpg")
print(report["status"], report["checks"])

fixed = fix_main_image("mug.jpg", "mug.MAIN.jpg", size=2000)
print(fixed["check"]["status"], fixed["output_path"])
```

Studio（需要安装 `amazon-listing-kit[studio]`）：

```python
from amazon_listing_kit.studio.listing import inspect_and_cutout, render_listing_set

cut = inspect_and_cutout("mug.jpg", "mug-cutout.png", model="isnet")
result = render_listing_set(
    cut["output_path"],
    "out/",
    product_name="Sunrise Mug",
    prefix="B0EXAMPLE",
    facts={
        "sellingPoints": [
            {"title": "Hand-glazed ceramic", "detail": "Unique glaze on every mug"},
            {"title": "12 oz capacity", "detail": "Comfortable everyday size"},
        ],
        "dimensions": {"width": 4.7, "height": 3.3, "length": 3.5, "unit": "in"},
        "inBox": [{"label": "Ceramic mug", "quantity": 1}],
        "comparison": {
            "rows": [
                {"feature": "Hand-glazed finish", "ours": True, "others": False},
            ]
        },
    },
)
print(result["files"])
```

如果你手头已经有透明底的 PNG，也可以把现成的 RGBA 抠图直接交给 `render_listing_set`，不必再跑一遍 ONNX。

## 支持的平台

| | Amazon 主图 | Shopify | Etsy | eBay |
|---|---|---|---|---|
| 推荐画布 | **2000×2000** | **2048×2048**，同一店铺内构图保持一致 | 短边 **2000 px**；本工具使用 **2000×2500** | **1600×1600**（长边） |
| 最低要求 | 长边 **1000 px**（保证放大清晰） | — | — | 长边 **500 px** |
| 背景 | 纯白 **RGB 255, 255, 255** | 不限，但要风格统一 | 允许场景感，不强制白底 | 更建议浅色纯净背景，不做强制 |
| 产品占比 | 不少于画面的 **85%**（修复器目标为 0.88） | 保持占比一致即可 | 按搜索结果的 **4:5** 裁切来构图，产品放在垂直方向中部 | 无强制要求 |
| 格式 / 体积上限 | JPEG、PNG、TIFF、GIF / **10 MB** | JPEG、PNG、WebP、HEIC、GIF / 20 MB | JPEG、PNG、GIF / 20 MB | JPEG、PNG、TIFF、BMP、GIF / **12 MB** |
| 文件名 | `{prefix}.{code}.jpg`（`MAIN`、`PT01`、`PT03`、`PT04`、`PT05`、`PT07`、`PT08`） | `{prefix}-{index}.jpg` | `{prefix}-{index}.jpg` | `{prefix}-{index}.jpg` |

Amazon 使用 `{prefix}.{code}.jpg` 命名。Shopify 是 `{prefix}-{index}.jpg`，画布 2048×2048。Etsy 使用 2000×2500（4:5）画布。eBay 为 1600×1600，体积上限 12 MB。

## 模型缓存与字体

第一次调用 `inspect_and_cutout` 时，会把 Apache-2.0 许可的 ISNet（约 180 MB）或 MIT 许可的 BiRefNet（约 220 MB）下载到 `~/.cache/amazon-listing-kit/models/`。可用 `AMAZON_LISTING_KIT_MODEL_DIR` 自定义缓存目录，或设置 `AMAZON_LISTING_KIT_AUTO_DOWNLOAD=0` 禁止自动下载。

排版使用随包分发的 Inter Variable（SIL Open Font License）。当文案包含中日文字时，会在首次使用时从官方 [`notofonts/noto-cjk`](https://github.com/notofonts/noto-cjk) 仓库下载 Noto Sans SC，缓存到 `~/.cache/amazon-listing-kit/fonts/`。详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 许可

[MIT](LICENSE)。
