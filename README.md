# 克罗地亚两轮车型报价与促销

车型表依据《克罗地亚两轮车型_按排量段 (2)(2).xlsx》中的 46 条登记记录。页面按 SC 和 MC 车型类别、排量段展示 2026 年 1–10 月登记量、段内份额和原表排名，车型采用图片卡片，支持筛选、卡片选车比价、移除恢复和 Excel 导出。图片和来源放在 assets/，登记名无法确认的 CF 700 保留待核对。车型卡片标注跨年款或不同配置的参考图。

车型报价是 **2026-11-30 核对的 EUR 快照**。基准优先取克罗地亚公开指导价，其次取当地渠道公开标价。价格旁列出版本、来源和参考范围。登记简称无法唯一匹配时标为参考，CF 700 保留待核对。基准报价位于 catalog.js，后续核对后可更新相应车型的 quote 与 checkedOn 字段。

促销页覆盖 Piaggio、Aprilia、Yamaha、Honda、Zontes、CFMOTO、Kawasaki。金额以欧元显示，保留发布方、期限、价目表或报价链接。Piaggio 品牌官方公告以已核对快照收录，Piaggio 和 Aprilia 的 Moto Mondo 活动同时进入扫描。其余来源为 Yamaha Centar Zagreb、HP Motori、Mimesa Zagreb、CFMOTO Hrvatska 和 Viktor Motosport。扫描遇到拦截时可在页面查看来源状态，旧记录保留并标记待核对。日期明确且已经结束的活动仍可从历史中查看。

价格对比按欧元计算。基准价可由车型卡片带入，也可手动填写。输入竞品新报价后，春风目标价 = 竞品新报价 × 春风基准价 ÷ 竞品基准价。

促销页的品牌入口与活动卡片含图片。已核对图片打包在 promotions/assets 及 assets/models，活动海报、车型参考图和来源链接在卡片上标明。抓取脚本会读取新活动来源公开提供的图片，加载失败时显示品牌车型参考图。

## GitHub 和 Netlify

如果仓库已发布带图片的车型图鉴，将本包中的 promotions/ 合并到仓库对应目录，再更新 scripts/scan_promotions.py。若线上促销数据的核对日期更晚，保留仓库里的 promotions/scan-data.js。

1. 将 ZIP 解压，将里面的内容提交到克罗地亚项目的 GitHub 仓库根目录。请一并提交 .github/workflows/update-promotions.yml。
2. 在 Netlify 中导入该仓库。仓库内的 netlify.toml 已设置 npm run build 和发布目录 public。
3. 促销工作流每 15 天到期更新一次，GitHub Actions 每天检查到期日期。也可以在 **Actions → Update Croatia promotions → Run workflow** 手动触发。更新成功后，工作流将结果提交回仓库，连接该仓库的 Netlify 站点会随提交重新部署。工作流需要仓库允许 GitHub Actions 向默认分支写入。

本地构建使用 Node.js 22 或更高版本。执行 npm run build 后，将 public 作为静态站点预览。手动运行促销扫描使用 Python 3、lxml 和 pdftotext，命令为 python scripts/scan_promotions.py --force。
