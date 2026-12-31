# Vision Research Hub

研究方向：视频生成 / 世界模型 / 可控生成 / 图像生成 / 动态重建 / 4D 重建 / 4D 生成 / 高斯渲染 / 三维几何 / 几何基础模型 / 多模态与具身视觉。

网站： https://suyuan945.github.io/vision-research-daily/

## 已实现

- 今日：最新日报与该期关联的独立论文
- 论文库：以 arXiv ID 去重的静态论文索引，支持标题、摘要、ID 和研究方向过滤
- 我的收藏：一键收藏、取消收藏，研究状态（待读、精读中、待复现、已完成）
- JSON 导入/导出：收藏默认只保存在当前浏览器 localStorage，不自动云同步；导入将按论文 ID 覆盖同 ID 状态
- AI 解读：复制带论文链接和技术标签的五部分 ChatGPT 技术解读问题，重点分析核心方法与创新，并核实实验、适用性和开源状态；再由使用者自行打开 ChatGPT 粘贴提问
- 历史日报：原有12期摘要和未来自动生成日报，保留旧链接 `issues/YYYY-MM-DD.html`

## 技术结构

```text
content/YYYY-MM-DD.json    每日来源内容（公开）
scripts/generate.py        arXiv API + DeepSeek AI 生成新日报、源论文元数据
scripts/build.py           静态编译：site/index.json、site/papers.json、论文详情HTML
site/assets/research-store.js  本地收藏状态schema，导入导出
site/assets/app.js         检索、收藏、页面路由、AI解读
.github/workflows/daily.yml   GitHub Pages 部署、日常采集
```

## 部署与密钥

GitHub Settings > Pages 选择 **GitHub Actions**。GitHub Actions Secrets 中设置 `DEEPSEEK_API_KEY`（不要写入源码）。

GitHub Actions 可以定时及手动执行；网站代码推送也会触发重新构建。Pages 产物按运行尝试编号命名，避免重跑生成步骤时部署选中同名旧产物。已有 ChatGPT 每日推送独立保留，网页版不是原消息的逐字镜像。API 余额由 DeepSeek 平台管理。

## 收藏的隐私与局限

收藏数据保存在浏览器本地的 `vision-research-v2` 条目。清理网站数据、切换浏览器或设备后无法自动恢复，建议经常使用「导出收藏 JSON」备份并妥善保管。数据不存入公开 GitHub 仓库。当前没有云端同步、账号、笔记同步，也不会直接调用 ChatGPT 账户接口。

首次导入的历史论文可能只带有日报中的缩写标题和链接，不表示已核实发表日期、摘要或开源状态；新的论文将优先使用 arXiv 元数据。

## 本地构建

```bash
pip install -r requirements.txt
python scripts/build.py
cd site
python -m http.server 8000
```

## 研究覆盖与使用评估（2026-11-14）

- 配色采用中性灰白底、石墨灰文字与低饱和青绿强调；移除外部字体依赖与偏向三维的首页装饰图。
- 首页显示今日采集状态、最新一期日期和各方向已收录数量。数量允许交叉，不表示研究热度或完整覆盖。
- 论文方向筛选覆盖全部归档；选择日历日期会清除旧筛选，避免隐藏条件导致误判空结果。支持清除筛选和方向直达链接。
- 视频生成、世界模型和可控生成分别分类。共享规则位于 `scripts/topics.py`，用于 arXiv 候选匹配、论文分类和公众号过滤。
- arXiv 分六组按提交时间获取候选，每组最多40条、回看8天，请求间隔5秒。动态与4D重建、4D生成各有独立检索组。同一论文可有多个方向标签。每日精选3–6篇，优先关注同步稀疏多视角重建，以及具备跨视角一致性或可用于几何优化的生成方法。任一查询失败时记录失败，不把部分失败当作无新论文。HTTP 429 或临时网络错误采用 30/60/120/240 秒退避；尊重 Retry-After，超过单次等待上限则停止本次运行。北京时间13:30自动补跑当天缺失或失败的论文日报，已发布或确认无新论文则跳过，不重复消耗生成额度。API 规范参考 https://info.arxiv.org/help/api/user-manual.html 。
- GitHub 解除世界模型的3D限定，覆盖视频生成、视频编辑、可控生成、图像生成、动态重建、4D 重建、4D 生成和VLA。仓库搜索和关键词分类存在漏检，标题与摘要提及其他方向也可能交叉归类。
- 保留现有收藏导入导出、阅读状态、按日归档、来源链接及失败提示。下一优先级是提高来源覆盖和核实开源状态，不增加缺少数据支撑的排行榜或趋势评分。
- 公众号受订阅源可用性限制，知识星球仍需要授权可读的内容；私密内容不会写入公开站点。


## 论文中文速览与资源核查

每日采集后优先运行 `python scripts/enrich.py --limit 0 --summary-limit 60 --summary-scope latest`，只处理最新收录日的缺失速览；资源核查随后独立运行 `python scripts/enrich.py --limit 12 --summary-limit 0`（无新增 Python 依赖）。
复用已有 `DEEPSEEK_API_KEY` / `DEEPSEEK_MODEL`，每批最多6篇，中文速览80–150个非空白字符，说明问题、方法与收益；已合格速览按 arXiv ID 缓存，不重复生成。未通过校验的条目按3篇、单篇最多重试两次，日志记录有效、缺失、过长、过短、中文不足及历史覆盖率，不输出模型正文或密钥。缺失 Key、模型输出异常和网络失败保留原论文，后续重试；不影响正常日报及部署。速览依据 arXiv 摘要（归档摘要可能截断），不是全文精读。

- 资源链接仅提取作者在 arXiv 摘要/备注中明确提供的链接，以及作者链接的 GitHub Pages 项目主页上明确标注的资源按钮。其他域名主页仅显示作者链接，暂不主动访问。不会用模型猜测 URL。未发现链接不代表未开源。
- GitHub 公开非 fork 仓库检查文件树中是否有代码及许可证标识；Hugging Face 检查模型文件名及 gated/private 状态；Space 检查存在性。代码可见不保证可运行，许可证标识不等同于法律许可审查，权重未下载，Demo 未实测。
- 按 arXiv ID 写入 `content/paper-metadata/enrichment.json`（与原有日报分离）。独立的 Backfill Chinese paper overviews 工作流每小时第17分钟检查缺失队列（GitHub 调度可能延迟），每次最多60篇，最新收录优先，历史失败至少间隔1小时再重试；全部补齐或暂时没有可重试条目时跳过模型、构建及部署。资源成功检查约7天后重查，失败约24小时后重试。摘要缺失时请求 arXiv 元数据。历史回填不运行论文、GitHub 或公众号采集，和日报共享发布锁，缓存不变不发布；可手动触发该工作流。
- 页面列表、收藏、详情页统一展示中文速览、存在的资源链接和核查状态；尚无速览时直接展示原英文摘要，不显示内部待补/失败状态。原英文摘要仍保留在详情页，速览加入搜索索引。
- 可本地执行 `python -m unittest discover -s tests -v`、`node --test tests/*.cjs` 与 `python scripts/build.py`；测试使用模拟响应，不耗费 API 额度。默认 Actions 增强步骤为可失败的独立步骤，超时12分钟。

