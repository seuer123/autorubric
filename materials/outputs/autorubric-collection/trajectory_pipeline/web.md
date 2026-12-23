# WebArena 网页轨迹采集

使用原版 WebArena 的全部 812 题，`web-0` 到 `web-811`，覆盖 190 个意图模板。此前 AgentRewardBench 的 100 题索引和专家标注属于旧执行记录。新模型执行需要单独判定结果。[官方代码及任务版本](https://github.com/web-arena-x/webarena/tree/dce04686a56253aefba7b18a4fa0937cf1dc987b)

## 采集机

在包含 `trajectory_pipeline/` 的目录下操作。示例采用 Linux x86_64、Python 3.11 的独立环境，模型服务放在另一个环境。仅安装 WebArena 浏览器层所需依赖。机器已具备 Chromium 系统依赖时，可将 `install --with-deps chromium` 改成 `install chromium`。

```sh
git clone https://github.com/web-arena-x/webarena.git vendor/webarena
git -C vendor/webarena checkout --detach dce04686a56253aefba7b18a4fa0937cf1dc987b
export WEBARENA_DIR="$PWD/vendor/webarena"
python3.11 -m venv .venv-web
source .venv-web/bin/activate
python -m pip install gymnasium==0.29.1 playwright==1.32.1 Pillow beartype==0.12.0 numpy==1.26.4
python -m pip install --no-deps -e "$WEBARENA_DIR"
PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.playwright.dev python -m playwright install --with-deps chromium
python -B -m unittest -v trajectory_pipeline.test_web
python -m trajectory_pipeline prepare --domain web
```

`WEBARENA_DIR` 优先于 `worker.json` 的 `web.config`。程序检查 `config_files/test.raw.json` 的 SHA-256，使用公开意图、起始网址占位符、模板号与登录站点名。每台工作机使用相同版本，四项测试包括全量起始 URL 转换。准备清单和测试仅需源码。

## 自建站点与初始状态

按上游文档部署购物、商城后台、论坛、GitLab、地图及维基百科镜像。配置商城与 GitLab 的站点基地址。地图前端还依赖瓦片、地理编码与路线查询后端。用相同站点镜像和数据版本给各模型分配独立副本，记录快照版本。浏览器使用隔离网络，仅允许访问基准站点及其依赖。[站点部署及地图后端](https://github.com/web-arena-x/webarena/blob/dce04686a56253aefba7b18a4fa0937cf1dc987b/environment_docker/README.md)

按实际地址替换 `arena.lab`，保留协议、路径，去掉末尾斜杠。`HOMEPAGE` 是上游模块要求的配置项。客户端可导航到六个基准站点。[官方参数说明](https://github.com/web-arena-x/webarena/tree/dce04686a56253aefba7b18a4fa0937cf1dc987b#evaluation)

```sh
export SHOPPING="http://arena.lab:7770"
export SHOPPING_ADMIN="http://arena.lab:7780/admin"
export REDDIT="http://arena.lab:9999"
export GITLAB="http://arena.lab:8023"
export MAP="http://arena.lab:3000"
export WIKIPEDIA="http://arena.lab:8888/wikipedia_en_all_maxi_2022-05/A/User:The_other_Kiwix_guy/Landing"
export HOMEPAGE="http://arena.lab:4399"
```

每条轨迹按照“恢复初始站点 → 自动登录及校验 → 新浏览器会话 → 交互 → 选存终态 → 清理临时登录文件”的顺序执行。同一主机、相同站点配置且共享临时目录的进程通过文件锁串行运行。跨主机、跨容器并行时，每个并发工作进程独占一套可写站点。

浏览器从现有文档的导航记录读取 HTTP 状态。首次加载任一标签页出现 4xx 或 5xx，或后续页面出现 429 或 5xx 时，采集报错中止，修复环境后原命令重试。模型自行访问不存在的地址产生的 404 仍作为页面观察保留。访问令牌、表单密钥等常见 URL 参数会在发送给模型和写入记录前遮蔽。

## 配置站点恢复脚本

`worker.json` 中的 `web.reset` 是必填的可执行命令数组。`web.snapshot` 是可选的终态备份命令数组。使用绝对路径，脚本需有可执行权限。两个脚本分别限时 900 秒，返回 0 表示就绪或备份成功，非零时本次采集停止。脚本可读取上述站点环境变量和 `WEBARENA_TASK_ID`，备份脚本另收一个随机 `WEBARENA_SNAPSHOT_ID`。输出流被丢弃，运维日志可写在受控目录。

一种可用方案是将所有可写站点连同数据库部署在专用 libvirt/QEMU 虚拟机 `webarena-worker01`，采用支持内部快照的 qcow2 磁盘。采集进程、模型服务和结果目录放在虚拟机外。站点初始数据和登录测试通过后，在宿主机上执行一次 `virsh -c qemu:///system snapshot-create-as webarena-worker01 clean-v1 --atomic`。下述恢复操作会丢弃该虚拟机自初始快照以来的变动，仅针对专用实验副本。部署前把虚拟机名、快照名和站点地址改成实际值。[libvirt 快照操作](https://libvirt.org/manpages/virsh.html#snapshot-revert)

`/opt/web/reset-web.sh` 示例

```sh
#!/bin/sh
set -eu
virsh -c qemu:///system snapshot-revert webarena-worker01 clean-v1 --running
for url in "$SHOPPING" "$SHOPPING_ADMIN" "$REDDIT" "$GITLAB" "$MAP" "$WIKIPEDIA"
do
    curl -fsSL --max-time 8 --retry 8 --retry-delay 3 --retry-connrefused "$url" -o /dev/null
done
```

`/opt/web/snapshot-web.sh` 示例

```sh
#!/bin/sh
set -eu
test -n "$WEBARENA_SNAPSHOT_ID"
virsh -c qemu:///system snapshot-create-as webarena-worker01 "run-$WEBARENA_SNAPSHOT_ID" --atomic
```

全机快照占用磁盘较多。全量运行可改为按任务导出业务数据库差异与相关记录，用同一快照 ID 关联。省略终态备份时，从 `worker.json` 的 `web` 中删除 `snapshot`。此时仍有末次可见页面、最终 URL 和回答，只靠这些材料可能无法核查后台变更或额外副作用。需要这类判定的批次在采集时开启终态留存，备份保留在现场并与模型输入隔离。

## 检查一条轨迹

确认 `worker.json` 中的本地接口已经部署 `q35_35b` 指定的模型，先跑地图题，再跑需登录的商城后台题。检查 `records/` 的首步页面和后续操作回执，再扩大任务范围。

```sh
python -m trajectory_pipeline run --domain web --model q35_35b --task web-7 --out runs/web-q35_35b --limit 1
python -m trajectory_pipeline run --domain web --model q35_35b --task web-0 --out runs/web-q35_35b --limit 1
```

[提示词与动作示例](web.py) 的 `AGENT_PROMPT` 固定任务边界、观察方式和 12 种 JSON 动作。模型每轮依据可访问性树中的数字 ID 操作，例如 `{"action":"click","id":12}`，等待下一次观察。每次可见视口最多保留 20,000 个字符，超出时追加截断标记。返回 `{"action":"stop","answer":"..."}` 后结束。新轨迹使用站点代号表示网址，记录 `artifacts.final_url`、可选 `artifacts.snapshot_id`，最后一次浏览器观察保存在 `steps`。正式评价另行进行。
