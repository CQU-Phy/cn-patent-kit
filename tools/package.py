"""Build only explicitly listed release files. Run from a clean, reviewed checkout."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
NAME="draft-cn-patent"
VERSION="3.0.0"
SKILL_ROOT="skills/"+NAME+"/"

TEMPLATES=("templates/专利技术交底书.docx","templates/专利插图模板.pptx")
WRITER=("LICENSE","docs/使用指南.md","templates/请求书信息核对表.md",*TEMPLATES,
        "examples/虚构示例_已填交底书.docx","examples/示例成稿.pdf")
SKILL=(
    "LICENSE","SKILL.md","agents/openai.yaml","requirements.txt","requirements-math.txt",
    "assets/disclosure.txt","assets/example.json","assets/icon.svg","assets/intake.md",
    "references/drafting.md","references/drawings.md","references/filing.md",
    "references/format.md","references/practice.md",
    "scripts/books.py","scripts/brief.py","scripts/checks.py","scripts/electronic.py",
    "scripts/figures.py","scripts/form.py","scripts/intake.py","scripts/patent.py",
    "scripts/plate.py","scripts/preview-word.ps1","scripts/review.py","scripts/selftest.py",
    "scripts/setup_env.py","scripts/source.py","scripts/standard.py","scripts/wordout.py"
)
REPOSITORY=(
    *WRITER,"README.md",".gitignore",".gitattributes","docs/开发与测试.md",
    "examples/conveyor.json","examples/cable-holder.json","examples/cable-holder.txt",
    "tests/test_release.py","tools/forms.py","tools/install.py","tools/package.py",
    *(SKILL_ROOT+f for f in SKILL)
)


def source_file(rel):
    p=ROOT/rel
    if not p.is_file() or p.is_symlink() or p.resolve()!=p or p.stat().st_size==0:
        raise ValueError(f"发行文件缺失、为空或经过链接 {rel}")
    return p


def skill_files():
    files={f:SKILL_ROOT+f for f in SKILL}
    files.update({"assets/"+f:f for f in TEMPLATES})
    return files


def bundles():
    return {
        "cn-patent-kit":{f:f for f in REPOSITORY},
        NAME:skill_files(),
        "writer-templates":{**{f:f for f in WRITER if not f.startswith("docs/")},
                            "填写说明.md": "docs/使用指南.md",
                            "templates/专利技术交底书.md":SKILL_ROOT+"assets/intake.md"}
    }


def archive(path,folder,files):
    expected={}
    with ZipFile(path,"x") as z:
        for rel,source in sorted(files.items()):
            raw=source_file(source).read_bytes()
            name=folder+"/"+rel
            item=ZipInfo(name,(2026,1,1,0,0,0))
            item.create_system=3
            item.external_attr=0o100644 << 16
            item.compress_type=ZIP_DEFLATED
            if rel=="填写说明.md":
                raw=raw.replace(b"](../",b"](")
            z.writestr(item,raw)
            expected[name]=hashlib.sha256(raw).digest()
    with ZipFile(path) as z:
        if z.testzip() is not None or len(z.namelist())!=len(expected) or set(z.namelist())!=set(expected):
            raise ValueError(f"压缩包损坏或清单不符 {path.name}")
        for name,digest in expected.items():
            if hashlib.sha256(z.read(name)).digest()!=digest:
                raise ValueError(f"内容不符 {name}")
    print(f"{path.name}    {len(expected)} 个文件    SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()}")


def main():
    ap=argparse.ArgumentParser(description="从固定清单制作仓库、技能和撰写者三个 ZIP，拒绝覆盖")
    ap.add_argument("--out",type=Path,default=ROOT/"dist",help="发行目录")
    args=ap.parse_args()
    for rel in REPOSITORY:
        source_file(rel)
    out=args.out.expanduser().resolve()
    out.mkdir(parents=True,exist_ok=True)
    packages={tag:out/f"{tag}-v{VERSION}.zip" for tag in bundles()}
    for p in packages.values():
        if p.exists():
            raise SystemExit(f"文件已经存在，请用新的输出目录 {p}")
    for name,files in bundles().items():
        archive(packages[name],name,files)


if __name__=="__main__":
    main()
