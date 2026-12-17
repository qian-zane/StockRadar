# StockRadar 美股快讯

[English](README.md) · [测试记录](TESTING.md) · [版本下载](https://github.com/qian-zane/StockRadar/releases)

在本机查看公司公告、财报、SEC 文件、FDA 消息、临床登记更新和财经新闻。核心程序仅依赖 Python 标准库及系统时区数据，无付费接口，不调用 OpenAI。MIT 许可适用于程序代码，新闻版权归原发布方。

![Docker 实例真实运行截图](https://github.com/qian-zane/StockRadar/releases/download/v4.0.0-rc.2/dashboard.png)

## Windows 10 / 11 64 位（x64）

下载 [StockRadar-Windows-x64.zip](https://github.com/qian-zane/StockRadar/releases/download/v4.0.0-rc.2/StockRadar-Windows-x64.zip)，核对 SHA256SUMS 后解压，双击 **StockRadar.exe**。免装 Python 和 Docker。程序未进行数字签名。也可以下载源码，使用 Python 3.11 以上版本双击 **Start.cmd**，首次启动会在虚拟环境安装所需的时区数据。

配置 Telegram 或 SEC 前请先停止程序，双击 **Configure.cmd**。完成后会启动监控。EXE 版把配置和数据放在 %LOCALAPPDATA%\StockRadar，源码版保存在项目目录。请勿分享 .env 和数据库。

## Mac 与 Linux 一键启动

在已安装 Git 和 Python 3.11 以上版本的 Mac 或 Linux 上执行一次

```sh
git clone https://github.com/qian-zane/StockRadar.git && cd StockRadar && sh start.command
```

已下载 ZIP 的用户解压后进入项目目录执行 `sh start.command`。Mac 自动打开[控制台](http://127.0.0.1:8765)，按 Control+C 停止。下次在同一目录执行启动命令即可。

点右上角「中文」切换语言。点「自选股」输入用空格或逗号分隔的代码，保存后参与轮询。筛选栏支持股票代码、关键词、来源、重要性、方向及时间范围。点击标题打开原文。列表右侧是本机入库时间，下方是原始发布时间。无筛选操作时每 5 秒刷新。

默认显示全部保留的新闻，最新入库的排在前面。可选按发布时间筛选，或按重要程度排序。首页快讯每 7 秒轮换，可暂停、查看未读。分数分为重大（90+）、重要（80+）、关注（65+）和一般。支持本地翻译的 Chrome 可在中文界面下载语言包，启用中英标题对照。网页翻译不影响 Telegram 消息。

Mac 解压后可在目录里运行 `sh connect.command` 配置 Telegram 和 SEC。普通启动用 `sh start.command`。部署到已有 Docker 的新 Linux 主机可用 `bash deploy.command`，只向可信主机传输配置。

## 覆盖范围和延迟

- 每天从维基百科刷新标普 500 和纳斯达克 100 名单，合并 V3 的 141 个热门代码及自选股。缓存保留上一次有效名单。股类和指数重叠会影响总数。
- NVDA、MU、AMD 官方 RSS 每 90 秒检查一次。其他公司可用 EXTRA_FEEDS 添加可信 HTTPS 订阅。Moderna 旧 RSS 已失效，保留媒体及临床登记查询。
- SEC 每 30 秒读取最多 300 条最新文件，按 CIK 匹配。高峰期可能漏报。仅分析标题，不提取每股收益或一致预期。
- FDA 每 5 分钟检查新闻稿。临床试验每 2 分钟轮到一家赞助方，默认 9 家，每次最多 50 项。登记变更不代表试验成功，也可能匹配合作方。
- CNBC 每 2 分钟刷新。Google News 每次查一只，完成后等待 5 秒。每三次给自选股和六个重点代码一次优先机会。560 只完整轮询至少 70 分钟，网络、限流及退避会延长时间。搜索结果可能与股票无关。
- 标题按链接和 24 小时内规范化文本去重，仍可能重复或误合并。评分仅供阅读排序，方向可能误判，请核实原文。

## 配置推送和中文翻译

首次启动后在本地编辑 .env，参考 [.env.example](.env.example)，每行一个键值对，不加外层引号。保存后重启。不要把文件上传到 GitHub 或聊天窗口。

| 设置 | 用途 |
|---|---|
| SEC_USER_AGENT | 本人或机构名称及有效联系邮箱，只发送给 SEC。留空关闭 |
| TELEGRAM_TOKEN、TELEGRAM_CHAT_ID | 在目标聊天启动机器人后填写两项。启用后标题、代码和链接会发给 Telegram |
| ALERT_THRESHOLD | 默认 75。临床风险 95，指引变动 90，财报 80。设为 65 可覆盖更多普通申报 |
| ALERT_SESSIONS | 默认 pre,regular,post,closed 全开。按纽约工作日 04:00、09:30、16:00、20:00 切分，未处理交易所假期和提前收盘 |
| UNIVERSE | custom 仅轮询自选代码，FDA、CNBC 仍是全局源。更改专属 IR 名单需重启 |
| MEDIA | 设为 0 可关闭向 Google 发送股票查询 |
| RETENTION_DAYS | 默认 3 天，未成功投递的队列记录保留 |
| TRANSLATE | 默认 0。中文事件标签开箱可用，整句翻译需要另装本地模型 |

完整标题翻译可在独立 Python 环境安装 argostranslate 及 [Argos 英译中模型](https://github.com/argosopentech/argos-translate)，设置 TRANSLATE=1 后用该环境运行 radar.py。基础镜像不含模型。翻译异步执行，消息可能先于译文发出。

每个来源首次成功读取只建历史。后续符合分数和采集时段条件的消息才入队。已知时间早于 24 小时或超前 5 分钟以上会静默，缺时间的记录无法判断。未配置推送期间不补发。重试可能跨时段，最多尝试十次。确认送达接口后若进程在写库前退出，可能重复推送。

```sh
python3 radar.py probe       # 实测来源，不发消息
python3 radar.py test-alert  # 给已配置聊天发一条测试消息
python3 radar.py retry       # 配置修复后重新排队失败的消息
python3 -m unittest -v
```

## Docker 和免费云主机

在已有免费额度、持久磁盘及 Docker Compose 的 Linux 主机上克隆项目，进入目录执行

```sh
test -f .env || cp .env.example .env
chmod 600 .env
docker compose up -d --build --wait
docker compose logs --tail 30
```

在自己电脑运行 `ssh -N -L 8765:127.0.0.1:8765 user@host`，替换用户名和主机地址，再打开本机控制台。不要把端口暴露到公网，控制台没有登录和 TLS。免费额度、网络和主机费用由服务商决定。

容器异常退出自动重启，健康检查不能自行恢复卡死进程。用 `docker compose down` 停止，保留命名卷。本机 data/ 与 Docker 数据卷独立。一个数据库只运行一个实例。升级前停机备份，不要直接复用旧版数据库或提交 config.json。

[架构图](README.md#architecture) · [贡献指南](CONTRIBUTING.md) · [更新记录](CHANGELOG.md)
