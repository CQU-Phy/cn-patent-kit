#!/usr/bin/env python3
"""Index a disclosure or compile an agent-authored Chinese invention case into Word files and XML."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode=True
from source import compact, convert, dump, collection
from checks import check, ensure
from review import review_text,open_items


def verify_pages(path, headings, count):
    from pypdf import PdfReader
    pdf=PdfReader(path)
    actual=[]
    numbers=[]
    counters={}
    for i,p in enumerate(pdf.pages,1):
        t=compact(p.extract_text() or "")
        images=p["/Resources"].get_object().get("/XObject",{})
        images=images.get_object() if hasattr(images,"get_object") else images
        stream=p.get_contents().get_data() if p.get_contents() is not None else b""
        painted=bool(images) and bool(re.search(rb"/[\w.-]+\s+Do\b",stream))
        head=next((x for x in ("说明书摘要","摘要附图","权利要求书","说明书附图","说明书") if t.startswith(x)),None)
        if head is None and headings[0]=="" and not any(actual):
            head=""
        ensure(head is not None, f"第{i}页没有识别出页眉，请检查版面或字体")
        if not actual or head!=actual[-1]:
            actual.append(head)
        if head in ("权利要求书","说明书","说明书附图"):
            counters[head]=counters.get(head,0)+1
            rawlines=[compact(z) for z in p.extract_text().splitlines() if compact(z)]
            expect=str(counters[head])
            ensure(expect in (rawlines[1:2]+rawlines[-1:]), f"第{i}页分节页码应为 {expect}，请核对页码域")
        rest=t[len(head):]
        ensure(re.sub(r"\d+$","",rest) or painted, f"第{i}页疑似空白")
        if head in ("摘要附图","说明书附图"):
            ensure(painted, f"第{i}页未见附图，图题可能跨页")
        if head=="说明书附图":
            raw=p.extract_text() or ""
            numbers.extend(int(x) for x in re.findall(r"图[ \t]*(\d+)",raw))
    ensure(headings==actual,f"PDF 分节顺序异常 {actual}")
    ensure(numbers==list(range(1,count+1)),f"成品附图编号异常 {numbers}")
    return len(pdf.pages)


def coverage(doc, pdf):
    """Flag deficits of ordinary text glyphs, allowing extra PDF glyphs from OMML."""
    from collections import Counter
    import unicodedata
    from docx import Document
    from pypdf import PdfReader
    def counts(s):
        return Counter(compact(unicodedata.normalize("NFKC",s)))
    required=counts("".join(Document(doc).element.body.xpath(".//w:t/text()")))
    preview=[]
    for p in PdfReader(pdf).pages:
        lines=[compact(s) for s in (p.extract_text() or "").splitlines() if compact(s)]
        if lines and lines[0] in ("说明书","说明书摘要","说明书附图","权利要求书","摘要附图"):
            h=lines.pop(0)
            if h in ("说明书","权利要求书","说明书附图"):
                if lines and lines[0].isdecimal():
                    lines.pop(0)
                elif lines and lines[-1].isdecimal():
                    lines.pop()
        preview.extend(lines)
    return required-counts("".join(preview))


def preview_doc(doc,heads,n,working,warnings):
    """Try small line-width changes, never change the technical text to fit a renderer."""
    from docx import Document
    from docx.shared import Pt
    tried=[]
    for k,delta in enumerate((0,1.35,2.4,3.6)):
        if k==0:
            candidate=doc
        else:
            target=working/("layout"+str(k))
            target.mkdir()
            candidate=target/doc.name
            revised=Document(doc)
            for p in revised.paragraphs:
                if p.paragraph_format.first_line_indent and p.text:
                    p.paragraph_format.right_indent=Pt(delta)
            revised.save(candidate)
        pdf=render_pdf(candidate,candidate.parent,"pdf")
        try:
            pages=verify_pages(pdf,heads,n)
        except ValueError:
            if k==0:
                raise
            continue
        missing=coverage(candidate,pdf)
        tried.append((sum(missing.values()),k,missing,candidate,pdf,pages,delta))
        if not missing or any(x.isalnum() for x in missing):
            break
    _,k,missing,candidate,pdf,pages,delta=min(tried)
    if k:
        shutil.copyfile(candidate,doc)
        shutil.copyfile(pdf,doc.with_suffix(".pdf"))
    if missing:
        warnings.append("预览文字相对 Word 可能缺失 "+str(dict(missing.most_common(10)))+"，逐页核实，勿将有问题的 PDF 交付。")
    return pages,delta


def report(c,src,used,links,warnings,pages,eqs,heads):
    def item(s):
        return str(s).replace("|","／").replace("\n"," ").replace("<","〈").replace(">","〉")
    def nums(seq):
        return "、".join(map(str,seq)) or "—"
    lines=["# "+item(c["title"])+"　撰写核对记录","",
           "本文档供内部复核，勿并入申请正文。程序检查引用和文字锚点，技术充分性、保护范围及授权条件仍需人工判断。","",
           f"摘要共 {len(c['abstract'])} 个字符。共 {len(c['claims'])} 项权利要求，{len(c.get('figures',[]))} 幅附图，{eqs} 个原生公式。",
           "文档依次包含"+"、".join(x for x in heads)+"。",
           f"本地排版预览共 {pages} 页，已检查分节顺序、页码、空页及图号。" if pages else "未核验 PDF 版面，须另行渲染检查。",
           "交底文件 SHA-256 为 "+src["sha256"],"",
           "## 逐项依据","",
           "实施段从具体实施方式下的第一个内容块起计，实施例小标题与表格各算一个块。引文按交底原文抽取，须回看上下文。","",
           "|特征|术语|交底位置|交底摘录|权项|实施段|图号|","|---|---|---|---|---|---|---|"]
    for k,v in c["features"].items():
        lines.append("|"+"|".join(map(item,[k,v["term"],v["at"],v["quote"],nums(used[k]),nums(v["support"]),nums(links[k])]))+"|")
    if src.get("form"):
        lines+=["","## 交底书栏目与块号",""]
        lines.extend("- "+a+"　"+nums(v) for a,v in src["form"].items())
    if src.get("sources"):
        lines.extend(["","## 技术来源版本",""])
        lines.extend("- "+tag+"　"+item(info["file"])+"　"+info["sha256"] for tag,info in src["sources"].items())
    lines.extend(["","## 权项依赖",""])
    for i,q in enumerate(c["claims"],1):
        s="择一引用" if len(q.get("parents",[]))>1 else "引用"
        s=s+"第"+nums(q["parents"])+"项" if q.get("parents") else "独立项，"+q["subject"]
        lines.append(f"- 第{i}项　{s}。直接登记的特征为{nums(q['features'])}。")
    if c.get("figures"):
        lines.extend(["","## 图件",""])
        for j,f in enumerate(c["figures"],1):
            lines.append(f"- 图{j}　{item(f['caption'])}"+("（同时用作摘要附图）" if j==c["abstract_figure"] else ""))
    lines.extend(["","## 需要人工核对",""])
    if c.get("synthetic"):
        lines.append("- 虚构示例，仅供检验流程，不主张具有新颖性或创造性。")
    for x in c.get("questions",[])+warnings:
        lines.append("- "+item(x))
    lines.extend(["- 逐项核对独立项必要特征、从属项新增限定及其前提。检查原文是否支持每个组合和概括范围。",
                  "- 回看图中箭头、分支、标记和公式上下标，按实际尺寸及摘要缩小尺寸检查可读性。",
                  "- 核对发明人、申请人、披露时间及申报要求。请求书由申请人在官方系统填报。未执行申报。"])
    return "\n".join(lines)+"\n"



def preview_available():
    return bool(shutil.which("soffice") or shutil.which("libreoffice") or has_word())


def has_word():
    if sys.platform!="win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,r"Word.Application\CLSID"):
            return bool(shutil.which("powershell.exe"))
    except OSError:
        return False


def render_pdf(doc,dest,fmt):
    if shutil.which("soffice") or shutil.which("libreoffice"):
        return convert(doc,dest,fmt)
    ensure(fmt=="pdf" and has_word(),"需要可用的 LibreOffice 或 Windows 本机 Word")
    from source import run
    pdf=dest/(doc.stem+".pdf")
    run(["powershell.exe","-NoProfile","-NonInteractive","-WindowStyle","Hidden","-File",
         Path(__file__).with_name("preview-word.ps1").resolve(),doc.resolve(),pdf.resolve()],seconds=120)
    ensure(pdf.exists(),"Word 没有生成预览")
    return pdf


def intake(source,also,out):
    from form import extract
    ensure(not out.exists(),"索引已存在，请用新的版本名")
    src=collection(source,also)
    out.parent.mkdir(exist_ok=True,parents=True)
    extract(src,[source,*also],out.with_suffix(".media"))
    dump(src,out)
    return {k:src[k] for k in ("sha256","warnings","topics","illustrations","form") if k in src}|{"blocks":len(src["blocks"])}


def check_material(c,src):
    ensure("review" in c,"请先完成 review 和权项依据表")
    return check(c,src)


def checklist(c,state,result,issues,pages=None):
    name=c.get("kind","发明")
    txt=["# "+c["title"],"",f"**{state}**","",
         f"申请类型为{name}专利。权利要求共 {len(c['claims'])} 项，摘要共 {len(c['abstract'])} 个字符。",""]
    if c.get("synthetic"):
        txt+=["本案为虚构操作示例。请勿递交。",""]
    if not pages:
        txt+=["本次未完成合订稿的版面检查，请打开 Word 逐页核对。",""]
    if issues:
        txt+=["## 尚待核实",""]+["- "+item for item in issues]+[""]
    if result:
        txt+=["## 正文压缩包","",
              "已回读压缩包，逐段核对 Word 分册和 XML 的普通文字、表格结构、附图及公式位置。公式内容仍需逐个核对。"+("已按官方 20240120 全量包中的 DTD 核验。" if result["DTD"] else "官方 DTD 尚未核验。"),
              "压缩包 SHA-256 为 "+result["sha256"],""]+["- "+x for x in result["notes"]]+[""]
    if c.get("synthetic"):
        txt+=["## 练习核对","","- [ ] 在本地比对技术交底、权项依据和实施例。",
              "- [ ] 打开合订稿复核编号和术语，并在图件中核对连线与标号。",
              "- [ ] 只用虚构内容测试。真实案件需新建私有目录，从本案交底重新生成。"]
        return "\n".join(txt)+"\n"
    txt+=["## 申请人操作","",
          "- [ ] 先核实技术公开充分性、权项保护范围和已有公开情况。确认没有未处理的技术分歧。",
          "- [ ] 登录[专利业务办理系统](https://cponline.cnipa.gov.cn/)，选国家申请及正确的申请类型，在新申请办理页导入正文，查看系统校验消息。",
          "- [ ] 在请求书中逐字核对名称，填报申请人全称、地址、邮编、证明信息和全体发明人的姓名、国籍、身份证件信息。按实际情况选择联系人、代理和送达信息。"]
    if c.get("figures"):
        txt.append(f"- [ ] 说明书附图共 {len(c['figures'])} 幅。在请求书中指定图{c['abstract_figure']}作为摘要附图，核对预览。")
    else:
        txt.append("- [ ] 本案无图，请确认文字足以公开技术方案。")
    txt+=["- [ ] 按实际情况确认优先权、分案、同日申请、委托、证明材料及其他手续。"]
    if name=="发明":
        txt+=["- [ ] 确认是否请求提前公布、何时提出实质审查请求。"]
    txt+=["- [ ] 对照合订稿逐页核对系统生成的内容，尤其是编号、数学符号、图像清晰度和表格换行。系统报错时先修正，必要时用官方 WORD 转 XML 编辑器对分册重新转换。",
          "- [ ] 由有权人员确认后签署、提交，保存实际文件与回执并办理后续手续。不要上传内部核对材料、整套工作目录或本清单。","",
          "本工具没有登录、签署或提交。以上为填报提醒，具体项目以当期系统要求及本案情况为准。"]
    return "\n".join(txt)+"\n"


def compile_case(path,source,dest,preview=True,also=()):
    from figures import render
    from wordout import build_doc
    from brief import write_brief
    from books import NAMES
    import electronic
    c=json.loads(path.read_text(encoding="utf-8-sig"))
    src=collection(source,also)
    claims,uses,links,warnings=check_material(c,src)
    ensure(not dest.exists(),"输出目录已存在，请使用新版本目录")
    issues=open_items(c)
    issues.extend(t for t in warnings if any(k in t for k in ("未直接","疑似个人","未登记的数字标记","存在没有对照","请回看原图")))
    dest.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        out=Path(td)/"result"
        internal=out/"内部核对"
        figs=internal/"图源"
        split=out/"Word分册"
        figs.mkdir(parents=True)
        split.mkdir()
        pics=[render(f,n,figs,path.parent,warnings) for n,f in enumerate(c.get("figures",[]),1)]
        issues.extend(w for w in warnings if "有效分辨率偏低" in w)
        doc=out/"申请正文合订稿.docx"
        heads,eqs=build_doc(c,claims,pics,doc)
        for code,title in NAMES.items():
            if code!="100003" or pics:
                build_doc(c,claims,pics,split/(code+"_"+title+".docx"),only=code)
        brief=internal/"发明人核对单.docx"
        write_brief(c,brief)
        pages=None
        if preview and preview_available():
            try:
                pages,_=preview_doc(doc,heads,len(pics),Path(td),warnings)
                bpdf=render_pdf(brief,internal,"pdf")
                if coverage(brief,bpdf):
                    warnings.append("核对单预览可能有字符差异，请看原件。")
            except Exception as e:
                warnings.append(f"预览未完成，请打开 Word 逐页复核。{e}")
        if not pages:
            warnings.append("Word 版面尚未由程序核验。")
        if any("预览文字相对" in w for w in warnings):
            issues.append("预览可能丢字，需核对后重新生成。")
        result=None
        zipname=None
        if not issues:
            try:
                files=electronic.create(c,claims,pics)
                testfile=Path(td)/"check.zip"
                electronic.package(testfile,files)
                result=electronic.verify(testfile,files,split)
                zipname=("教学示例_勿提交" if c.get("synthetic") else ("申请正文_XML" if result["DTD"] else "待校验_XML"))+".zip"
                testfile.rename(out/zipname)
            except (ValueError,ImportError) as e:
                issues.append("XML 生成或复核失败，改用官方编辑器处理 Word 分册。"+str(e))
        state=("仅供复核，未生成 XML" if issues else "虚构教学示例，禁止提交" if c.get("synthetic")
               else "正文已生成，待官方系统校验和签署" if result["DTD"] else "尚未按官方 DTD 校验")
        (out/"先读我_申请核对.md").write_text(checklist(c,state,result,issues,pages),encoding="utf8")
        (internal/"逐项依据.md").write_text(report(c,src,uses,links,warnings,pages,eqs,heads)+review_text(c),encoding="utf8")
        ensure(collection(source,also)["sha256"]==src["sha256"],"生成期间交底原件发生变化")
        out.rename(dest)
    return {"status":state,"output":str(dest),"claims":len(claims),"figures":len(pics),
            "equations":eqs,"pages":pages,"warnings":warnings,"unresolved":issues,"archive":zipname,"verification":result}


def main():
    p=argparse.ArgumentParser(description="中国发明及实用新型申请正文工具")
    subs=p.add_subparsers(dest="cmd",required=True)
    a=subs.add_parser("read",help="按原件建立索引并提取 Word 图片")
    a.add_argument("source",type=Path)
    a.add_argument("-o","--out",required=True,type=Path)
    for name in ("audit","build"):
        a=subs.add_parser(name,help="核对引用和出处" if name=="audit" else "生成 Word、正文 XML 和核对材料")
        a.add_argument("case",type=Path)
        a.add_argument("--source",required=True,type=Path)
    a.add_argument("-o","--out",type=Path,required=True)
    a.add_argument("--no-pdf",action="store_true")
    for name in ("read","audit","build"):
        subs.choices[name].add_argument("--also",action="append",type=Path,default=[])
    subs.add_parser("doctor",help="查看依赖")
    subs.add_parser("standard",help="获取并校验公开 DTD").add_argument("--file",type=Path)
    v=subs.add_parser("verify",help="再次检查本工具生成的正文 ZIP")
    v.add_argument("archive",type=Path)
    v.add_argument("--word",type=Path,help="同时逐段比对本工具生成的 Word 分册目录")
    a=p.parse_args()
    if a.cmd=="doctor":
        from importlib.util import find_spec
        res={x:bool(find_spec(x)) for x in ("docx","lxml","PIL","pypdf","resvg_py","matplotlib","pypandoc")}
        res.update({x:bool(shutil.which(x)) for x in ("dot","pandoc","soffice","libreoffice","inkscape")})
        res["Word"]=has_word()
        if res["lxml"]:
            import standard
            res["DTD"]=standard.load() is not None
    elif a.cmd=="read":
        res=intake(a.source,a.also,a.out)
    elif a.cmd=="audit":
        c=json.loads(a.case.read_text(encoding="utf-8-sig"))
        claims,_,_,warnings=check_material(c,collection(a.source,a.also))
        res={"claims":len(claims),"features":len(c["features"]),"warnings":warnings,"open":open_items(c)}
    elif a.cmd=="standard":
        import standard
        res=standard.prepare(a.file)
    elif a.cmd=="verify":
        from electronic import verify
        res=verify(a.archive,word=a.word)
    else:
        res=compile_case(a.case,a.source,a.out,not a.no_pdf,a.also)
    print(json.dumps(res,ensure_ascii=False,indent=2))
    if a.cmd=="build" and not res["archive"]:
        sys.exit(3)
    if (a.cmd=="build" and not res["verification"]["DTD"]) or (a.cmd=="verify" and not res["DTD"]):
        sys.exit(4)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print(f"{type(exc).__name__}　{exc}",file=sys.stderr)
        sys.exit(2)

