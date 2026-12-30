"""Prepare a private runtime for an installed or unpacked skill. No disclosure needed."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

SRC=Path(__file__).resolve().parents[1]
NAME="draft-cn-patent"
CACHE=Path.home()/".cache"/NAME
ENV=CACHE/"venv"
VP=ENV/("Scripts/python.exe" if os.name=="nt" else "bin/python")


def main():
    cli=argparse.ArgumentParser(description="准备本地专利技能的独立 Python 环境")
    cli.add_argument("--basic",action="store_true",help="不安装数学公式工具")
    cli.add_argument("--offline",action="store_true",help="不联网。使用已装的独立环境和本地标准缓存")
    args=cli.parse_args()
    if sys.version_info<(3,10):
        raise SystemExit("请使用 Python 3.10 或更高版本，推荐 3.12。")
    if not VP.is_file():
        if args.offline:
            raise SystemExit(f"未找到离线环境 {VP}")
        subprocess.run([sys.executable,"-m","venv",str(ENV)],check=True)
    def run(*args):
        subprocess.run([str(VP),"-X","utf8","-B",*map(str,args)],check=True,
                       env={k:v for k,v in os.environ.items() if k not in ("PYTHONHOME","PYTHONPATH")})
    if not args.offline:
        req=SRC/("requirements.txt" if args.basic else "requirements-math.txt")
        run("-m","pip","install","--disable-pip-version-check","-r",req)
    run("-m","pip","check")
    run("-c","import docx,lxml,PIL,pypdf,resvg_py"+("" if args.basic else ",matplotlib,pypandoc"))
    run(SRC/"scripts/selftest.py")
    if not args.offline:
        try:
            run(SRC/"scripts/patent.py","standard")
        except subprocess.CalledProcessError:
            print("公开标准包下载失败，已有校验缓存仍可使用。没有缓存时请按中文说明离线导入标准。")
    run(SRC/"scripts/patent.py","doctor")
    print(f"专用解释器为 {VP}。若 DTD 为 false，需要先导入官方数据标准才能完成本地结构校验。")


if __name__=="__main__":
    main()
