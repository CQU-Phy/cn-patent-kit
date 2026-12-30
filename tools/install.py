"""Install this local skill without changing global Python packages or overwriting another install."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode=True
from package import NAME, skill_files, source_file

DEFAULT=Path(os.environ.get("CODEX_HOME") or (Path.home()/".codex"))/"skills"


def main():
    cli=argparse.ArgumentParser(description="安装专利技能、空白模板和独立 Python 环境")
    cli.add_argument("--skills-dir",type=Path,default=DEFAULT,help="技能父目录，默认使用 Codex 个人技能目录")
    cli.add_argument("--basic",action="store_true",help="不安装数学公式工具")
    cli.add_argument("--offline",action="store_true",help="使用已有独立环境和本地标准缓存，不联网")
    args=cli.parse_args()
    dest=args.skills_dir.expanduser().resolve()/NAME
    if dest.exists() or dest.is_symlink():
        raise SystemExit(f"已存在 {dest}，请先在技能目录外备份旧版。未覆盖文件。")
    if sys.version_info<(3,10):
        raise SystemExit("请使用 Python 3.10 或更高版本，推荐 3.12。")
    flags=(["--offline"] if args.offline else [])+(["--basic"] if args.basic else [])
    dest.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage=Path(temp)/NAME
        for rel,source in skill_files().items():
            target=stage/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source_file(source),target)
        subprocess.run([sys.executable,"-B","-X","utf8",str(stage/"scripts/setup_env.py"),*flags],check=True)
        stage.rename(dest)
    print(f"技能已安装到 {dest}\n打开新对话，上传交底书并输入 $draft-cn-patent。")


if __name__=="__main__":
    main()
