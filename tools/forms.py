"""Regenerate the blank Word and Markdown forms. Run from the repository root."""
from pathlib import Path
import sys
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT,WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH,WD_TAB_ALIGNMENT
from docx.shared import Pt,Mm,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[1]
SKILL=ROOT/"skills/draft-cn-patent"
sys.path.insert(0,str(SKILL/"scripts"))
from form import MARKER

PAGES=[
("01","专利技术交底书","先写清改进发生在哪里",
 "填写白色区域，保留左栏编号。选填项可留空，写不下可换行。未知事实写“待核实”，不要把推算写成实测。申请人资料和证件信息另行保管。",
 [
 ("A01","技术名称","用一句短语说明对象和动作",15),
 ("A02","申请方向","发明、实用新型或未定",14),
 ("A03","领域与用途","谁在什么场景使用它",21),
 ("A04","已有做法","改进前怎样工作？可附文献",26),
 ("A05","问题与成因","在什么条件下会失败？为什么",27),
 ("A06","关键改进","改了哪里？为什么有效",34),
 ("A07","希望保护的关系","写明必需和优选的配合",27),
 ("A08","公开情况（选填）","列明论文、演示或申请日期",20)
 ]),
("02","技术方案","按真实工作顺序写",
 "方法写出每步由谁执行、输入来自哪里、输出交给谁。产品写清部件的位置、连接和配合。只填适用的部分，方法和系统均有改进时分别写明。",
 [
 ("B01","输入与初始状态","来源、单位、初值和启动条件",24),
 ("B02","操作或装配过程","可用 S1、S2 分步。每步写动作、条件、结果和下一步",53),
 ("B03","分支与异常（选填）","等于阈值时怎样处理？何时复位、停止或重试",32),
 ("B04","组成和连接（选填）","部件名称、位置、接口、信号或力的方向",38),
 ("B05","实现细节（选填）","写明必要的工艺条件、模型结构与训练过程或硬件约束",35),
 ("B06","可替换方案（选填）","哪些能互换或需一起变动",24)
 ]),
("03","实施方式与验证","让同行能复现一次",
 "选一个真实可实施的工况，从输入一直写到结果。涉及算法时给出运算和判断规则，涉及装置时写明动作前后的配合变化。可直接粘贴 Word 公式或数据表。",
 [
 ("C01","完整实施例","实际配置、执行顺序、中间量、输出及其用途",46),
 ("C02","公式与符号（选填）","每个变量的含义、下标、单位和取值限制",32),
 ("C03","参数范围（选填）","区分必需值、示例及范围依据",26),
 ("C04","效果与原因","逐个说明哪个技术措施怎样解决问题",28),
 ("C05","验证依据（选填）","注明实测、仿真或推算。列出基线、条件、单位及原始记录",34),
 ("C06","仍待核实（选填）","缺失参数、矛盾或未定方案",23),
 ("C07","附件索引（选填）","原文件名、页码和对应内容",15)
 ]),
("04","附图记录","每幅图复制一页",
 "把黑白线图作为嵌入型图片放在 D02，图名写在 D01。没有原图时可在 D03 写明如何连线。无图的发明可留空，实用新型请提供能说明产品构造的图。",
 [
 ("D01","图号和图名","例如“图1 设备连接示意图”",16),
 ("D02","插图位置","粘贴 PNG 或 JPEG，建议宽度不超过 11 厘米。保留可编辑原件",85),
 ("D03","图意与连线","逐条写清起点、终点、箭头含义以及分支条件",35),
 ("D04","对应步骤或视图","对应哪个步骤？视角或剖切方向是什么",22),
 ("D05","标号对照（选填）","标号、名称和作用。同一部件跨图用同一标号",26),
 ("D06","摘要附图建议","选出一幅代表图并说明理由",21)
 ])]

NAVY="18334B";TEAL="146761";MUTED="496475";INK="192E3C"

def el(parent,key,**props):
    tag=OxmlElement("w:"+key)
    for a,b in props.items():
        tag.set(qn("w:"+a),str(b))
    parent.append(tag)
    return tag


def font(r,size,color=INK,bold=False):
    r.font.name="Calibri"
    r.font.size=Pt(size)
    r.font.color.rgb=RGBColor.from_string(color)
    r.font.bold=bold
    props=r._element.get_or_add_rPr()
    props.rFonts.set(qn("w:eastAsia"),"微软雅黑")
    for key in ("asciiTheme","hAnsiTheme","eastAsiaTheme","cstheme"):
        props.rFonts.attrib.pop(qn("w:"+key),None)
    return r


def par(p,sz=16,pre=0,post=0):
    f=p.paragraph_format
    f.line_spacing=Pt(sz)
    f.space_before=Pt(pre)
    f.space_after=Pt(post)
    f.widow_control=False
    return p


def layout(d,demo):
    core=d.core_properties
    core.author=core.last_modified_by=core.comments=core.keywords=""
    core.title="技术交底书填写示范" if demo else "专利技术交底书"
    for style in ("Normal","Title","Heading 1","Heading 2","KitGuide","KitNote"):
        if style not in d.styles:
            d.styles.add_style(style,WD_STYLE_TYPE.PARAGRAPH)
        st=d.styles[style]
        font(st,10.5)
        for e in st.element.xpath("./w:pPr/w:pBdr"):
            e.getparent().remove(e)
    sec=d.sections[0]
    sec.page_width=Mm(210);sec.page_height=Mm(297)
    sec.top_margin=Mm(21);sec.bottom_margin=Mm(18)
    sec.left_margin=sec.right_margin=Mm(20)
    sec.header_distance=Mm(10);sec.footer_distance=Mm(8)
    p=par(sec.header.paragraphs[0],15)
    p.style="Normal"
    p.paragraph_format.tab_stops.add_tab_stop(Mm(170),WD_TAB_ALIGNMENT.RIGHT)
    font(p.add_run("技术交底    /    发明与实用新型"),9,TEAL,True)
    font(p.add_run("\t"+("虚构示例    请勿递交" if demo else "撰写者填写    V3.0")),9,MUTED)
    el(el(p._p.get_or_add_pPr(),"pBdr"),"bottom",val="single",sz="8",space=3,color="9CB8B7")
    p=par(sec.footer.paragraphs[0],15)
    p.style="Normal"
    p.paragraph_format.tab_stops.add_tab_stop(Mm(170),WD_TAB_ALIGNMENT.RIGHT)
    font(p.add_run("技术资料请在授权范围内使用。填写后请保存在私有目录。"),8.5,MUTED)
    font(p.add_run("\t第 "),9,TEAL)
    el(p._p,"fldSimple",instr="PAGE")
    font(p.add_run(" 页"),9,TEAL)


def section(doc,page,values,seq,extra=""):
    num,title,action,note,rows=page
    p=par(doc.add_paragraph(style="Heading 1"),31,0,3)
    p.paragraph_format.page_break_before=seq>0
    p.paragraph_format.tab_stops.add_tab_stop(Mm(169),WD_TAB_ALIGNMENT.RIGHT)
    font(p.add_run(num+"  "),13,TEAL,True)
    font(p.add_run(title+extra),19,NAVY,True)
    font(p.add_run("\t"+action),10.5,TEAL,True)
    p=par(doc.add_paragraph(style="KitGuide"),16,0,10)
    font(p.add_run(note),10,MUTED)
    table=doc.add_table(rows=len(rows),cols=2)
    table.alignment=WD_TABLE_ALIGNMENT.CENTER
    table.autofit=False
    props=table._tbl.tblPr
    b=el(props,"tblBorders")
    for k in ("top","bottom","left","right","insideH","insideV"):
        el(b,k,val="single",sz=5,color="B6CCCF")
    pad=el(props,"tblCellMar")
    for k,v in [("top",68),("bottom",68),("left",126),("right",126)]:
        el(pad,k,w=v,type="dxa")
    el(props,"tblCaption",val=MARKER+"-"+num)
    widths=[54,116]
    for c,mm in zip(table.columns,widths):
        c.width=Mm(mm)
    for row,(key,name,hint,height) in zip(table.rows,rows):
        row.height=Mm(height)
        for c,w in zip(row.cells,widths):
            c.width=Mm(w)
            c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
        a,b=row.cells
        el(a._tc.get_or_add_tcPr(),"shd",fill="EDF4F4")
        p=par(a.paragraphs[0],15)
        font(p.add_run(key+"  "),9,TEAL,True)
        font(p.add_run(name),10,NAVY,True)
        font(par(a.add_paragraph(),12,2).add_run(hint),8.5,MUTED)
        p=par(b.paragraphs[0],16)
        if key=="D02":
            p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.line_spacing=1.0
        val=values.get(key)
        if isinstance(val,Path):
            p.add_run().add_picture(str(val),width=Mm(108))
        elif val:
            p.paragraph_format.line_spacing=1.21
            font(p.add_run(val),10,INK)
        else:
            text="【插入图片】" if key=="D02" else "【选填】" if "选填" in name else "【填写】"
            font(p.add_run(text),10,"657F8B")


def make(path,values=None,figs=None):
    d=Document()
    layout(d,bool(values))
    for n,page in enumerate(PAGES[:3]):
        section(d,page,values or {},n)
    for j,fig in enumerate(figs or [{}],1):
        section(d,PAGES[3],fig,3+j,("    图"+str(j)) if figs else "")
    d.save(path)


def markdown():
    lines=["<!-- "+MARKER+" -->","# 专利技术交底书","","> 保留编号，在冒号后填写，可换行。复制第四部分记录多幅图。图片原件请另附。"]
    for num,title,action,note,rows in PAGES:
        lines+=["","## "+num+"  "+title,"","> "+note]
        for k,name,h,_ in rows:
            lines+=["","> "+name+"    "+h,"",k+"："]
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    make(ROOT/"templates/专利技术交底书.docx")
    (SKILL/"assets/intake.md").write_text(markdown(),encoding="utf8",newline="\n")
