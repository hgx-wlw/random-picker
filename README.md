# 随机抽人（Random Picker）

一个基于 PySide6 的桌面端随机抽取工具，用于课堂点名、比赛抽签、活动抽奖等场景。支持 Excel / CSV 名单导入、多名单管理、分组筛选、按权重抽取与抽取记录导出。

![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![PySide6](https://img.shields.io/badge/PySide6-6.5%2B-green)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey)

## 功能

- **名单管理**：多份名单并存，可新建、重命名、删除；标题可自定义
- **表格导入**：支持 `.xlsx` / `.xls` / `.csv`，自动识别姓名列、分组列、权重列；识别不准时可手动指定导入列
- **横排识别**：一人一列的表格式（如排班表、座位表）也能自动转成竖排名单
- **导入方式**：覆盖当前名单或追加合并
- **行内编辑**：直接双击表格修改姓名、分组、权重；支持排除某人、勾选批量删除
- **抽取设置**：一次抽 N 人、不放回 / 放回、抽中后移出抽取池、按权重加权抽取
- **分组筛选**：点标签选择参与抽取的分组，可全选 / 清空 / 重置抽取池
- **抽取记录**：记录每轮结果，可导出 CSV
- **关键词打分**：分组列和姓名列的识别关键词可在界面里维护，适配不同表头写法
- **数据持久化**：全部数据存在 `%APPDATA%\随机抽人\data.json`，关闭重开自动恢复

## 运行

```bash
pip install -r requirements.txt
python main.py
```

要求 Python 3.9 及以上，依赖 `PySide6`、`openpyxl`。

## 打包

```bash
pip install pyinstaller
pyinstaller 随机抽人.spec
```

产物在 `dist/随机抽人/`，分发时需连同 `_internal` 目录整体拷贝。

- 单文件版：`pyinstaller -F -w -n 随机抽人 main.py`，启动时会解压到临时目录
- 目录版（推荐）：启动更快，体积分散在 `_internal`

## 数据存放

| 系统 | 路径 |
| --- | --- |
| Windows | `%APPDATA%\随机抽人\data.json` |
| macOS | `~/Library/Application Support/随机抽人/data.json` |
| Linux | `$XDG_DATA_HOME/随机抽人/data.json`（默认 `~/.local/share`） |

程序不会在 exe 同级目录写入文件；旧版本遗留的 `data.json` 会在首次启动时自动迁移。

## 项目结构

```
main.py            # 全部界面与逻辑（单文件实现）
requirements.txt   # 依赖
随机抽人.spec       # PyInstaller 打包配置
```

`main.py` 主要分四块：数据读写与迁移、Excel/CSV 表格解析与列识别、导入与关键词设置对话框、主窗口与抽取逻辑。

## 说明

- 目前在 Windows x64 上打包验证；代码本身跨平台，macOS / Linux 需在对应系统上重新打包
- 仓库不包含打包产物和本地虚拟环境，请按上文自行构建

## 许可证

[MIT](LICENSE) © 2026 hgx-wlw