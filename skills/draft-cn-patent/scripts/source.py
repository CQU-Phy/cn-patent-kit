"""Local input indexing. No upload, active document links or embedded code execution."""
import hashlib
import os
import sys
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

LIMIT = 80 * 1024 * 1024


def run(args, *, data=None, seconds=90, cwd=None, env=None):
    c = subprocess.run([str(x) for x in args], input=data, capture_output=True,
                       timeout=seconds, cwd=cwd, env=env)
    err = c.stderr.decode("utf-8", "replace").strip()
    if c.returncode:
        raise ValueError(f"{Path(args[0]).name} 运行失败 {err[:500]}")
    return c.stdout, err


def convert(path, dest, fmt):
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        raise ValueError("需要 LibreOffice。请先把旧版 DOC 另存为 DOCX，或单独渲染预览。")
    with tempfile.TemporaryDirectory() as profile:
        env=os.environ.copy()
        if fmt=="pdf" and sys.platform.startswith("linux") and Path("/etc/fonts/fonts.conf").exists() and shutil.which("fc-list"):
            fonts=run(["fc-list",":lang=zh","family"])[0].decode("utf-8","replace")
            if "Noto Serif CJK SC" in fonts and "SimSun" not in fonts and "宋体" not in fonts:
                cfg=Path(profile)/"preview-fonts.conf"
                cfg.write_text('<fontconfig><include>/etc/fonts/fonts.conf</include><match target="pattern">'
                               '<test name="family" compare="eq"><string>宋体</string></test>'
                               '<edit name="family" mode="prepend" binding="strong"><string>Noto Serif CJK SC</string></edit>'
                               '</match></fontconfig>',encoding="utf-8")
                env["FONTCONFIG_FILE"]=str(cfg)
        run([office, "-env:UserInstallation=" + Path(profile).resolve().as_uri(),
             "--headless", "--nologo", "--norestore", "--convert-to", fmt,
             "--outdir", dest.resolve(), path.resolve()], seconds=150,env=env)
    result = dest / (path.stem + "." + fmt)
    if not result.is_file() or not result.stat().st_size:
        raise ValueError("文档转换失败，检查密码、文件类型及转换器。")
    return result


def docx_blocks(path, warnings):
    from docx import Document
    from docx.oxml.ns import qn
    with ZipFile(path) as z:
        if len(z.infolist()) > 6000 or sum(i.file_size for i in z.infolist()) > LIMIT * 4:
            raise ValueError("DOCX 解压量过大，分文件核对。")
        if any(n.lower().endswith("vbaproject.bin") for n in z.namelist()):
            raise ValueError("请使用移除宏后的普通 DOCX 副本。")
        for part,kind in (("word/comments.xml","批注"),("word/footnotes.xml","脚注"),("word/endnotes.xml","尾注")):
            if part in z.namelist() and re.search(rb"<(?:\w+:)?(?:t|drawing|pict|object|oMath)(?:\s|>)",z.read(part)):
                warnings.append(kind+"中可能有实质内容，请核对原件。")
    body = Document(path).element.body
    for tag, hint in (("w:object", "嵌入对象"), ("m:oMath", "数学公式"),
                      ("w:drawing", "绘图或图片"), ("w:pict", "旧式绘图"),
                      ("w:ins", "修订插入"), ("w:del", "修订删除"),
                      ("w:txbxContent", "文本框"), ("w:altChunk", "外部片段")):
        count = len(list(body.iter(qn(tag))))
        if count:
            warnings.append(f"{hint} {count} 处，线性抽取可能失真，请按原页核对。")
    def flat(e):
        tokens = []
        for node in e.iter():
            if node.tag in (qn("w:t"), qn("m:t")):
                tokens.append(node.text or "")
            elif node.tag in (qn("w:tab"), qn("w:br")):
                tokens.append(" ")
            elif node.tag == qn("w:object"):
                tokens.append("〔嵌入对象〕")
            elif node.tag == qn("w:p") and tokens:
                tokens.append(" ")
        return "".join(tokens).strip()
    for node in body:
        if node.tag == qn("w:tbl"):
            for row in node.findall(qn("w:tr")):
                yield " ｜ ".join(flat(c) for c in row.findall(qn("w:tc")))
        elif node.tag in (qn("w:p"), qn("w:sdt")):
            yield flat(node)


def index(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError("输入文件不存在或大于 80 MiB。请分案或拆分文件。")
    kind = path.suffix.lower()
    warnings, blocks = [], {}
    if kind in (".doc", ".docx"):
        with tempfile.TemporaryDirectory() as tmp:
            doc = path
            if kind == ".doc":
                warnings.append("DOC 经本地转换，原始图、公式、编号须目检。")
                doc = convert(path, Path(tmp), "docx")
            seq = [s.strip() for s in docx_blocks(doc, warnings) if s.strip()]
    elif kind == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(path)
        if r.is_encrypted:
            raise ValueError("请使用有权访问且已解密的 PDF。")
        for i, page in enumerate(r.pages, 1):
            text = (page.extract_text() or "").strip()
            if len(text) < 20 or "\ufffd" in text:
                warnings.append(f"第{i}页文本少或乱码，先目读或校对 OCR。")
            if text:
                blocks["P" + str(i)] = text
        warnings.append("PDF 以物理页编号，图、公式、跨栏及表格按原页核对。")
        seq = []
    elif kind in (".md", ".txt", ".markdown"):
        seq = [s.strip() for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    else:
        raise ValueError("支持 DOCX、DOC、可选文字的 PDF、UTF-8 Markdown 或 TXT。")
    for i, s in enumerate(seq, 1):
        blocks["B" + str(i)] = s
    from form import parse,form_data
    pairs=parse(path)
    if pairs is not None:
        fields=form_data(pairs)
        if fields["template_empty"]:
            raise ValueError("检测到空白交底书。请填写白色区域中的真实技术内容。")
        return {**fields,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"warnings":warnings}
    if not blocks:
        raise ValueError("没有可读文字。先核对原页或做 OCR，不能据空文本写权项。")
    from intake import mask, inspect_source
    blocks={k:mask(v) for k,v in blocks.items()}
    details=inspect_source(path,blocks)
    return {**details, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "warnings": warnings, "blocks": blocks}


def dump(obj, target):
    with Path(target).open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def compact(text):
    return re.sub(r"\s+", "", text)


def collection(main, also=()):
    """Preserve exact file, block and drawing locators for a multi-source disclosure."""
    if not also:
        return index(main)
    result={"segments":{},"illustrations":[],"topics":{},"warnings":[],"blocks":{},"sources":{}}
    stamps=[]
    for n,path in enumerate([main,*also],1):
        tag="D"+str(n)
        src=index(path)
        result["sources"][tag]={"file":Path(path).name,"sha256":src["sha256"]}
        stamps.append(src["sha256"])
        for group in ("segments","blocks"):
            result[group].update({tag+"."+k:v for k,v in src[group].items()})
        for img in src["illustrations"]:
            result["illustrations"].append({**img, "id":tag+"."+img["id"],"near":tag+"."+img["near"]})
        result["warnings"].extend(tag+" "+w for w in src["warnings"])
        result["topics"].update(src["topics"])
        if src.get("form"):
            result.setdefault("form",{}).update({tag+"."+k:[tag+"."+b for b in v] for k,v in src["form"].items()})
    result["sha256"]=hashlib.sha256(("v1\n"+"\n".join(stamps)).encode("ascii")).hexdigest()
    return result
