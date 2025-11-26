#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import subprocess
from pathlib import Path
import re
import sys

# 按实际情况改成你自己的 baidupcs-go 路径
BAIDU_CMD = "/opt/homebrew/bin/baidupcs-go"

# 需要忽略的文件规则（本地和网盘都跳过）
IGNORE_NAMES = {
    ".DS_Store",                     # macOS 目录元数据
}
IGNORE_SUFFIXES = {
    ".baiduyun.uploading.cfg",       # 百度网盘客户端的上传临时文件
}
# Office 正在编辑时会产生 ~ 开头的临时文件，例如 ~$xxx.docx
# macOS 也会产生以 ._ 开头的隐藏文件，这里一并忽略


def should_ignore(rel_path: str) -> bool:
    """
    判断某个相对路径是否需要在比较时忽略
    rel_path 形如 '03.科研相关/0.科研投稿/出版版本/xxx.pdf'
    """
    name = Path(rel_path).name

    # 精确名字忽略
    if name in IGNORE_NAMES:
        return True

    # 前缀规则
    if name.startswith("~$"):    # Office 临时文件
        return True
    if name.startswith("._"):    # macOS 资源分叉文件
        return True

    # 后缀规则
    for suf in IGNORE_SUFFIXES:
        if name.endswith(suf):
            return True

    return False


def list_local_files(local_root: Path):
    """递归列出本地所有【参与比较】的文件的相对路径（相对于 local_root）"""
    files = []
    for p in local_root.rglob("*"):
        if p.is_file():
            rel = p.relative_to(local_root).as_posix()
            if should_ignore(rel):
                continue
            files.append(rel)
    return files


def list_remote_files(remote_root: str):
    """
    递归列出百度网盘 remote_root 下所有【参与比较】的路径，并按相对路径返回。
    依赖: baidupcs-go ls -l -R 的输出格式。
    """
    try:
        proc = subprocess.run(
            [BAIDU_CMD, "ls", "-l", "-R", remote_root],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as e:
        print("运行 baidupcs-go ls 失败：", e.stderr or e)
        sys.exit(1)

    remote_files = []

    # ★ 修复点：允许路径中包含空格，直接从第一个 / 一直到行尾
    path_pattern = re.compile(r"(/.+)$")

    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue

        # 跳过说明行（不同版本可能略有差异，可按需扩展）
        if line.startswith("目录:") or line.startswith("总大小"):
            continue

        m = path_pattern.search(line)
        if not m:
            continue

        full_path = m.group(1)  # 例如 /03.科研相关/0.科研投稿/出版版本/xxx.pdf

        # 计算相对 remote_root 的路径
        if remote_root == "/":
            rel = full_path.lstrip("/")
        else:
            prefix = remote_root.rstrip("/") + "/"
            if full_path.startswith(prefix):
                rel = full_path[len(prefix):]
            else:
                # 不在指定根目录下的，忽略
                continue

        if should_ignore(rel):
            continue

        remote_files.append(rel)

    return remote_files


def main():
    parser = argparse.ArgumentParser(
        description="比较本地目录和百度网盘目录，找出本地有但网盘没有的文件（会忽略系统/临时文件）"
    )
    parser.add_argument(
        "--local",
        required=True,
        help="本地根目录，例如 '/Users/lizhu/Documents/03.科研相关'",
    )
    parser.add_argument(
        "--remote",
        required=True,
        help="百度网盘根目录，例如 '/03.科研相关'",
    )
    args = parser.parse_args()

    local_root = Path(args.local).expanduser().resolve()
    remote_root = args.remote

    if not local_root.exists():
        print(f"本地目录不存在：{local_root}")
        sys.exit(1)

    print(f"本地目录：{local_root}")
    print(f"网盘目录：{remote_root}")
    print("\n开始扫描...\n")

    # 本地文件
    local_files = list_local_files(local_root)
    print(f"本地文件数（已排除临时/系统文件）：{len(local_files)}")

    # 网盘“文件”
    remote_files = list_remote_files(remote_root)
    print(f"网盘路径数（已排除临时/系统文件）：{len(remote_files)}")

    local_set = set(local_files)
    remote_set = set(remote_files)

    only_local = sorted(local_set - remote_set)

    # ===== 统计包含缺失文件的文件夹 =====
    missing_dirs = sorted({Path(p).parent.as_posix() for p in only_local})

    print(f"\n存在本地有但网盘没有文件的文件夹数量：{len(missing_dirs)}\n")
    for d in missing_dirs:
        if d == ".":
            print("(根目录)")
        else:
            print(d)

    # ===== 分隔线，方便视觉分区 =====
    print("\n" + "=" * 60 + "\n")

    # ===== 具体文件列表 =====
    print(f"本地有但网盘没有的文件数量：{len(only_local)}\n")
    for rel in only_local:
        print(rel)


if __name__ == "__main__":
    main()