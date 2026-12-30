"""Clean DOCX generation. Only the current case contributes text, media and equations."""
from copy import deepcopy
from io import BytesIO
import json
import re
import shutil
from zipfile import ZipFile

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align, WD_TAB_ALIGNMENT as Tab
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from lxml import etree

from checks import ensure
from source import run


def add(parent, tag, **attrs):
    e=OxmlElement("w:"+tag)
    for k,v in attrs.items():
        e.set(qn("w:"+k),str(v))
    parent.append(e)
    return e


def font(r, size=12, bold=False, face="宋体"):
    r.font.name="Times New Roman"
    r.font.size=Pt(size)
    r.font.bold=bold
    r.font.color.rgb=RGBColor(0,0,0)
    rp=r._element.get_or_add_rPr()
    rf=rp.rFonts
    for att in ("asciiTheme","hAnsiTheme","eastAsiaTheme","cstheme"):
        rf.attrib.pop(qn("w:"+att),None)
    rf.set(qn("w:eastAsia"),face)
    add(rp,"lang",val="en-US",eastAsia="zh-CN")
    return r


def fmt(p,align=Align.JUSTIFY, indent=True, line=1.5, before=0, after=0, keep=False):
    f=p.paragraph_format
    f.alignment=align
    f.first_line_indent=Pt(24 if indent else 0)
    f.line_spacing=line
    f.space_before=Pt(before)
    f.space_after=Pt(after)
    f.keep_with_next=keep
    f.widow_control=True
    f.keep_together=False
    add(p._p.get_or_add_pPr(),"snapToGrid",val=0)
    return p


def equations(strings):
    formulas=sorted(set(m for s in strings for m in re.findall(r"\$([^$\n]+)\$",s)))
    if not formulas:
        return {}
    pandoc=shutil.which("pandoc")
    if not pandoc:
        try:
            from pypandoc import get_pandoc_path
            pandoc=get_pandoc_path()
        except (ImportError,OSError) as e:
            raise ValueError("含原生公式需 Pandoc 或安装 requirements-math.txt。") from e
    # Hand a math-only JSON AST to Pandoc, never parse source Markdown or execute TeX.
    doc=json.loads(run([pandoc,"-f","markdown","-t","json"],data=b"")[0])
    for formula in formulas:
        ensure(len(formula)<2000 and not re.search(r"\\(?:input|include|write|read|newcommand|def\b|href|url|usepackage|catcode|special)",formula),
               "仅支持简洁的数学表达式")
        doc["blocks"].append({"t":"Para","c":[{"t":"Math","c":[{"t":"InlineMath"},formula]}]})
    out,err=run([pandoc,"-f","json","-t","docx","-o","-"],data=json.dumps(doc).encode())
    ensure(not err,"公式转换有警告，逐式简化后重试 "+err[:300])
    with ZipFile(BytesIO(out)) as z:
        root=etree.fromstring(z.read("word/document.xml"))
        nodes=list(root.iter(qn("m:oMath")))
    ensure(len(nodes)==len(formulas),"公式对象数不符，停止排版")
    return dict(zip(formulas,nodes))


def rich(p,s,math,size=12,bold=False):
    for i,x in enumerate(s.split("$")):
        if i%2:
            p._p.append(deepcopy(math[x]))
        elif x:
            font(p.add_run(x),size,bold)
    return p


def start(doc,heading,first=False):
    if first:
        sec=doc.sections[0]
    else:
        sec=doc.add_section(WD_SECTION.NEW_PAGE)
        p=doc.paragraphs[-1]
        fmt(p,Align.LEFT,False,Pt(1))
        p.paragraph_format.widow_control=False
    sec.page_width=Mm(210)
    sec.page_height=Mm(297)
    sec.top_margin=Mm(25)
    sec.left_margin=Mm(25)
    sec.right_margin=Mm(15)
    sec.bottom_margin=Mm(15)
    sec.header_distance=Mm(15)
    sec.footer_distance=Mm(9)
    sec.header.is_linked_to_previous=False
    sec.footer.is_linked_to_previous=False
    sp=sec._sectPr
    for x in sp.xpath("./w:pgNumType|./w:docGrid"):
        sp.remove(x)
    page=OxmlElement("w:pgNumType")
    page.set(qn("w:start"),"1")
    sp.insert_element_before(page,"w:cols","w:docGrid")
    h=sec.header.paragraphs[0]
    h.style="Normal"
    fmt(h,Align.CENTER,False,1.0)
    if heading:
        b=add(h._p.get_or_add_pPr(),"pBdr")
        add(b,"bottom",val="single",sz=8,space=2,color="000000")
        font(h.add_run(" ".join(heading)),14,False,"黑体")
    ft=sec.footer.paragraphs[0]
    ft.style="Normal"
    fmt(ft,Align.CENTER,False,1.0)
    if heading in ("说明书","说明书附图","权利要求书"):
        add(font(ft.add_run(),10)._r,"fldChar",fldCharType="begin")
        code=add(font(ft.add_run(),10)._r,"instrText")
        code.set(qn("xml:space"),"preserve")
        code.text=" PAGE "
        add(font(ft.add_run(),10)._r,"fldChar",fldCharType="separate")
        font(ft.add_run("1"),10)
        add(font(ft.add_run(),10)._r,"fldChar",fldCharType="end")


def grid(doc, rows, widths, math, form=False):
    t=doc.add_table(rows=len(rows),cols=len(widths))
    t.alignment=WD_TABLE_ALIGNMENT.CENTER
    t.autofit=False
    for c,mm in zip(t.columns,widths):
        c.width=Mm(mm)
    borders=add(t._tbl.tblPr,"tblBorders")
    for side in ("top","left","right","bottom","insideH","insideV"):
        add(borders,side,val="single",sz=6,color="000000")
    for i,(data,row) in enumerate(zip(rows,t.rows)):
        prop=row._tr.get_or_add_trPr()
        add(prop,"cantSplit")
        if form:
            row.height=Mm(14 if i not in (0,3,6) else 18)
        elif i==0:
            add(prop,"tblHeader")
        for j,(c,mm,txt) in enumerate(zip(row.cells,widths,data)):
            c.width=Mm(mm)
            c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p=fmt(c.paragraphs[0],Align.LEFT if form and j else Align.CENTER,False,1.12,4,4)
            if form:
                font(p.add_run(txt),11.5,j==0)
            else:
                rich(p,txt,math,10.5,i==0)
    return t


def build_doc(case, claims, drawings, path, only=None):
    from books import NAMES,books
    doc=Document()
    core=doc.core_properties
    core.title=case["title"]
    core.subject="虚构技术示例" if case.get("synthetic") else (NAMES.get(only) or "申请正文合订本")
    core.author=core.last_modified_by=core.comments=core.keywords=""
    for name in ("Normal","Heading 1","Heading 2"):
        st=doc.styles[name]
        font(st,12,name!="Normal")
        st.paragraph_format.space_after=Pt(0)
        st.paragraph_format.line_spacing=1.5
        for e in st.element.xpath("./w:pPr/w:pBdr"):
            e.getparent().remove(e)
    docs=books(case,claims)
    if only:
        docs={only:docs[only]}
    strings=[]
    for seq in docs.values():
        for op,v in seq:
            if op=="formula":strings.append("$"+v["equation"]+"$")
            elif op=="grid":strings.extend([x for row in v for x in row])
            elif op!="figure":strings.append(v)
    math=equations(strings)
    def display(x):
        p=fmt(doc.add_paragraph(),Align.LEFT,False,1.15,6,6)
        p.paragraph_format.keep_together=True
        p.paragraph_format.tab_stops.add_tab_stop(Mm(84),Tab.CENTER)
        p.paragraph_format.tab_stops.add_tab_stop(Mm(168),Tab.RIGHT)
        p.add_run().add_tab()
        p._p.append(deepcopy(math[x["equation"]]))
        if x.get("number"):
            font(p.add_run("\t（"+str(x["number"])+"）"),11)
        return p
    def body(s,keep=False):
        p=fmt(doc.add_paragraph(),keep=keep)
        return rich(p,s,math)
    def sub(s):
        p=fmt(doc.add_paragraph(style="Heading 1"),Align.LEFT,False,1.5,5,0,True)
        font(p.add_run(s),12,True)
    def picture(pic,caption=None,br=False):
        image,mm=pic
        p=fmt(doc.add_paragraph(),Align.CENTER,False,1.0,13,0,caption is not None)
        p.paragraph_format.page_break_before=br
        p.paragraph_format.keep_together=True
        p.add_run().add_picture(str(image),width=Mm(mm))
        if caption:
            font(fmt(doc.add_paragraph(),Align.CENTER,False,1.25,5,7).add_run(caption),12)
    headings=[]
    def sec(title):
        start(doc,title,not headings)
        headings.append(title)
    for code,items in docs.items():
        sec(NAMES[code])
        for i,(op,v) in enumerate(items):
            if op=="head":
                sub(v)
            elif op=="title":
                title=fmt(doc.add_paragraph(),Align.CENTER,False,1.4,4,10,True)
                font(title.add_run(v),14,True)
            elif op=="claim":
                keep=i+1<len(items) and items[i+1][0]=="body" and len(v)<110
                body(v,keep).paragraph_format.space_before=Pt(2)
            elif op=="caption":
                rich(fmt(doc.add_paragraph(),Align.CENTER,False,1.35,5,4,True),v,math,11)
            elif op=="grid":
                grid(doc,v,[166/len(v[0])]*len(v[0]),math)
            elif op=="formula":
                display(v)
            elif op=="figure":
                picture(drawings[v-1],"图 "+str(v),v>1 and case["figures"][v-1].get("break_before",False))
            elif re.fullmatch(r"实施例[一二三四五六七八九十0-9]+.{0,32}",v) and "。" not in v:
                font(fmt(doc.add_paragraph(style="Heading 2"),Align.LEFT,False,1.35,6,2,True).add_run(v),12,True)
            else:
                body(v,v.endswith("：") or v.endswith("有益效果。"))
        if code=="100004" and drawings and not only:
            sec("摘要附图")
            picture(drawings[case["abstract_figure"]-1])
    doc.save(path)
    fresh=Document(path)
    ensure(len(fresh.sections)==len(headings),"Word 分节丢失")
    expected=(len(drawings) if "100003" in docs else 0)+int(bool(drawings) and not only)
    ensure(len(fresh.inline_shapes)==expected,"Word 图像数量错误")
    ids=fresh.element.xpath(".//a:blip/@r:embed")
    if ids and not only:
        ensure(ids[0]==ids[case["abstract_figure"]],"摘要附图未复用相同图件")
    count=len(fresh.element.xpath(".//m:oMath"))
    ensure(count==sum(s.count("$")//2 for s in strings),"原生公式数量异常")
    with ZipFile(path) as z:
        ensure(z.testzip() is None, "Word 包损坏")
        ensure(not any("embeddings/" in k or "vbaProject" in k for k in z.namelist()), "不应包含外部嵌入对象")
        for member in z.namelist():
            if member.endswith(".rels"):
                rels=etree.fromstring(z.read(member))
                ensure(not any(x.get("TargetMode")=="External" for x in rels),"生成稿中发现外部资源链接")
    return headings,count
