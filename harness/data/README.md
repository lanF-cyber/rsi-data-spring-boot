# CoSQL 原始数据库

本目录的 `cosql-original.zip` 取自 CoSQL 1.0 发布包的 `cosql_dataset/database`。为复算本次作业，选取了 11 个 SQLite 文件并重新打包；库内数据保持发布时的字节内容。每个原件的 SHA-256 在 [manifest.json](manifest.json)。

数据来源为 Tao Yu 等人的 *CoSQL: A Conversational Text-to-SQL Challenge Towards Cross-Domain Natural Language Interfaces to Databases*（EMNLP-IJCNLP 2019）。该子集及重打包数据沿用发布方的 **CC BY-SA 4.0** 许可。[数据集与许可说明](https://yale-lily.github.io/cosql) · [正式论文](https://aclanthology.org/D19-1204/) · [许可文本](https://creativecommons.org/licenses/by-sa/4.0/)

`python -B harness/datasets.py` 从后端仓库根目录解压并校验原件，默认位置为 `.rsi/database/`。指定 `--database-root` 时直接校验给定目录。
