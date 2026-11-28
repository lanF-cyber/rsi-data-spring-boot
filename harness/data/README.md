# CoSQL 原始数据库

数据取自 CoSQL 1.0 发布包的 `cosql_dataset/database`。`cosql-original.zip` 包含编号案例及早期复算使用的 11 个 SQLite 文件，`study-original.zip` 补充专项实测涉及的另外 9 个文件。各文件按原件字节重打包，校验值分别见[基础库清单](manifest.json)与[专项补充库清单](study-manifest.json)。

数据来源为 Tao Yu 等人的 *CoSQL: A Conversational Text-to-SQL Challenge Towards Cross-Domain Natural Language Interfaces to Databases*（EMNLP-IJCNLP 2019）。该子集及重打包数据沿用发布方的 **CC BY-SA 4.0** 许可。[数据集与许可说明](https://yale-lily.github.io/cosql) · [正式论文](https://aclanthology.org/D19-1204/) · [许可文本](https://creativecommons.org/licenses/by-sa/4.0/)

`python -B harness/datasets.py --studies` 从后端仓库根目录解压并校验全部 20 个原件，默认位置为 `.rsi/database/`。指定 `--database-root` 时直接校验给定目录。
