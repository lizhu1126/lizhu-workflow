#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import subprocess
from pathlib import Path
from collections import defaultdict
import re
import sys

# 按实际情况改成你自己的 baidupcs-go 路径
BAIDU_CMD = "/opt/homebrew/bin/baidupcs-go"

# 需要忽略的临时 / 系统文件
IGNORE_SUFFIXES = {
    ".tmp", ".swp", ".DS_Store",
    ".crdownload", ".download", ".part",
    ".baiduyun.uploading.cfg",
}
IGNORE_PREFIXES = {
    "~$",   # Office 临时文件
    "._",   # macOS 资源分叉
}


def should_ignore_rel(rel_path: str) -> bool:
    """
    判断某个相对路径是否忽略
    rel_path 形如 '0.科研投稿/出版版本/xxx.pdf'
    """
    name = Path(rel_path).name
    for suf in IGNORE_SUFFIXES:
        if name.endswith(suf):
            return True
    for pre in IGNORE_PREFIXES:
        if name.startswith(pre):
            return True
    return False


def list_local_files(local_root: Path):
    """递归列出本地所有【参与比较】的文件的相对路径（相对于 local_root）"""
    files = []
    for p in local_root.rglob("*"):
        if p.is_file():
            rel = p.relative_to(local_root).as_posix()
            if should_ignore_rel(rel):
                continue
            files.append(rel)
    return files


def list_remote_paths_with_tree(remote_root: str):
    """
    使用 `baidupcs-go tree <remote_root>` 递归列出百度网盘 remote_root 下所有
    路径（文件 + 目录），返回相对于 remote_root 的路径列表。

    解析规则基于标准 tree 风格：

        ├── dirA
        │   ├── file1
        │   └── file2
        └── file3

    我们用缩进长度推断层级，用 '├── ' / '└── ' 后面的名字作为节点名。
    """
    # 规范 remote_root：前面有 /，后面没有 /
    remote_root_norm = "/" + remote_root.strip("/")

    try:
        proc = subprocess.run(
            [BAIDU_CMD, "tree", remote_root_norm],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as e:
        print("运行 baidupcs-go tree 失败：", e.stderr or e, file=sys.stderr)
        sys.exit(1)

    remote_paths = []
    levels = []  # 用来记录每一层的名字

    for raw in proc.stdout.splitlines():
        line = raw.rstrip("\n")
        if not line.strip():
            continue

        # 匹配形如 "├── 文件名" 或 "└── 文件名"
        m = re.search(r"[├└]──\s+(.*)$", line)
        if not m:
            # 不是节点行（比如可能有标题之类），直接跳过
            continue

        name = m.group(1)  # 当前这一层的名字（文件或目录）

        # 找到 '├' 或 '└' 的位置，前面的都是缩进
        idx = line.index('├') if '├' in line else line.index('└')
        indent = line[:idx]
        # tree 一般每一层缩进 4 个字符（"│   " 或 "    "），用长度/4 估算层级
        depth = len(indent) // 4

        # 更新层级栈
        if len(levels) <= depth:
            levels.extend([None] * (depth + 1 - len(levels)))
        levels[depth] = name
        levels = levels[:depth + 1]

        # 还原出相对 remote_root 的路径
        rel_path = "/".join(levels)

        if should_ignore_rel(rel_path):
            continue

        remote_paths.append(rel_path)

    return remote_paths


def compare_local_remote(local_root: Path, remote_root: str):
    """对比本地和网盘，输出本地有但网盘没有的文件（按目录分组）"""
    if not local_root.is_dir():
        print(f"本地目录不存在: {local_root}")
        return

    remote_root_norm = "/" + remote_root.strip("/")

    print(f"本地目录：{local_root}")
    print(f"网盘目录：{remote_root_norm}")
    print("\n开始扫描...\n")

    # 本地文件集合
    local_files = list_local_files(local_root)
    print(f"本地文件数（已排除临时/系统文件）：{len(local_files)}")

    # 网盘路径集合（用 tree 解析得到相对路径）
    remote_paths = list_remote_paths_with_tree(remote_root_norm)
    print(f"网盘路径数（已排除临时/系统文件）：{len(remote_paths)}")

    local_set = set(local_files)
    remote_set = set(remote_paths)

    only_local = sorted(local_set - remote_set)

    # ===== 统计包含缺失文件的文件夹 =====
    missing_by_folder = defaultdict(list)
    for rel in only_local:
        folder = Path(rel).parent.as_posix() or "."
        missing_by_folder[folder].append(rel)

    folders = sorted(missing_by_folder.keys())

    print(f"\n存在本地有但网盘没有文件的文件夹数量：{len(folders)}\n")
    for d in folders:
        print(d if d != "." else "(根目录)")

    print("\n" + "=" * 60 + "\n")

    print(f"本地有但网盘没有的文件数量：{len(only_local)}\n")
    for folder in folders:
        print(f"===== 文件夹: {folder if folder != '.' else '(根目录)'} =====")
        for rel in sorted(missing_by_folder[folder]):
            print(f"  - {rel}")
        print()


def main():
    parser = argparse.ArgumentParser(
        description="比较本地目录和百度网盘目录，找出本地有但网盘没有的文件（基于 baidupcs-go tree）"
    )
    parser.add_argument(
        "--local",
        required=True,
        help="本地根目录，例如 '/Users/lizhu/Documents/03.科研相关'",
    )
    parser.add_argument(
        "--remote",
        required=True,
        help="百度网盘根目录，例如 '/03.科研相关' 或 '03.科研相关'",
    )
    args = parser.parse_args()

    local_root = Path(args.local).expanduser().resolve()
    remote_root = args.remote

    compare_local_remote(local_root, remote_root)


if __name__ == "__main__":
    main()
