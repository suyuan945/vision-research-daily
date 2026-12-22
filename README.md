# Vision Research Hub

研究方向：视频生成 / 世界模型 / 可控生成 / 图像生成 / 动态重建 / 4D 重建 / 4D 生成 / 高斯渲染 / 三维几何 / 几何基础模型 / 多模态与具身视觉。

网站： https://suyuan945.github.io/vision-research-daily/

## 已实现

- 今日：最新日报与该期关联的独立论文
- 论文库：以 arXiv ID 去重的静态论文索引，支持标题、摘要、ID 和研究方向过滤
- 我的收藏：一键收藏、取消收藏，研究状态（待读、精读中、待复现、已完成）
- JSON 导入/导出：收藏默认只保存在当前浏览器 localStorage，不自动云同步；导入将按论文 ID 覆盖同 ID 状态
- AI 解读：复制带论文链接、研究偏好和复现实验清单的 ChatGPT 研究问题；再由使用者自行打开 ChatGPT 粘贴提问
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

GitHub Actions 可以定时及手动执行；网站代码推送也会触发重新构建。已有 ChatGPT 每日推送独立保留，网页版不是原消息的逐字镜像。API 余额由 DeepSeek 平台管理。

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
- arXiv 分七组按提交时间获取候选，每组最多40条、回看8天，请求间隔3.1秒。动态与4D重建、4D生成各有独立检索组。同一论文可有多个方向标签。每日精选3–6篇，优先关注同步稀疏多视角重建，以及具备跨视角一致性或可用于几何优化的生成方法。任一查询失败时记录失败，不把部分失败当作无新论文。API 规范参考 https://info.arxiv.org/help/api/user-manual.html 。
- GitHub 解除世界模型的3D限定，覆盖视频生成、视频编辑、可控生成、图像生成、动态重建、4D 重建、4D 生成和VLA。仓库搜索和关键词分类存在漏检，标题与摘要提及其他方向也可能交叉归类。
- 保留现有收藏导入导出、阅读状态、按日归档、来源链接及失败提示。下一优先级是提高来源覆盖和核实开源状态，不增加缺少数据支撑的排行榜或趋势评分。
- 公众号受订阅源可用性限制，知识星球仍需要授权可读的内容；私密内容不会写入公开站点。


## P0：几何引导多视角视频

- 独立 arXiv 检索组：3D/4D Proxy、Mesh/Point Cloud/Gaussian/Depth 条件视频扩散、多视角联合生成与修复、共享 4D Noise 和 world-equivariant diffusion。候选标记 P0，排序优先；有 P0 候选时日报必须包含至少一篇，保留原有 3–6 篇及去重逻辑。
- GitHub 独立于 arXiv 查找新建或近期 push 的相关公共仓库，包括无论文链接的项目；保留原有新仓库查询、watch 清单和 release 采集。P0 搜索同时检查 README，按查询最多收录 4 个仓库；对匹配仓库检查近期 release 与默认分支最近 30 条 commit。按事件 ID 去重，错误时保留历史并显示采集失败状态。
- 重要代码更新由 commit 标题关键词启发式筛选，不代表已检查实际代码、权重可下载或项目可运行；公开仓库也不一定具有开源许可证。结果仍受搜索结果数量、API 限额、关键词与默认分支范围限制。
- 论文方向和开源动态页面显示新分类；开源页可过滤“重要代码更新”。无需改变收藏数据格式或新增密钥。

回归检查：`python -m unittest discover -s tests -v`；`node --check site/assets/app.js`。PR CI 执行静态站构建及测试，不调用 DeepSeek 或发布 Pages。
