"""Separate inventor-facing review. Intentionally exclude raw source quotes and any contact details."""
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
from docx.shared import Pt,Mm,RGBColor
from docx.oxml.ns import qn
from wordout import font,fmt,add
from review import open_items

NAVY="203A51"
TEAL="146056"


def write_brief(c,path):
    d=Document()
    d.core_properties.author=d.core_properties.last_modified_by=d.core_properties.comments=""
    d.core_properties.title="发明人核对单"
    sec=d.sections[0]
    sec.page_width=Mm(210)
    sec.page_height=Mm(297)
    sec.top_margin=Mm(22);sec.bottom_margin=Mm(20)
    sec.left_margin=Mm(22);sec.right_margin=Mm(22)
    sec.header_distance=Mm(11);sec.footer_distance=Mm(10)
    def put(p,s,size=11,b=False,color="1B252E"):
        r=font(p.add_run(s),size,b,"黑体" if b else "宋体")
        r.font.color.rgb=RGBColor.from_string(color)
    hp=fmt(sec.header.paragraphs[0],Align.LEFT,False,1.0)
    put(hp,c.get("kind","发明")+"专利　　内部核对",10,True,NAVY)
    add(add(hp._p.get_or_add_pPr(),"pBdr"),"bottom",val="single",sz=7,color=NAVY,space=4)
    fp=fmt(sec.footer.paragraphs[0],Align.RIGHT,False,1)
    put(fp,"供发明人及代理师复核　　",9,False,NAVY)
    add(fp._p,"fldSimple",instr="PAGE")
    def para(text,kind="body",br=False):
        title=kind=="title";small=kind=="note";heading=kind=="head"
        p=fmt(d.add_paragraph(),Align.LEFT,False,Pt(27 if title else 20 if not small else 16),9 if heading else 0,4,title or heading)
        if br:p.paragraph_format.page_break_before=True
        if title and not br and len(d.paragraphs)>1:
            p.paragraph_format.space_before=Pt(10)
        put(p,text,16 if title else 12 if heading else 9.5 if small else 11,title or heading,
            NAVY if title else TEAL if heading else "495E6E" if small else "1B252E")
    r=c["review"]
    para("发明人核对单","title")
    para(c["title"],"head")
    para("保护重点","head")
    para(r["mechanism"])
    para(r["scope"])
    ask=open_items(c)
    if ask:
        para("请优先核实的事项","head")
        for i,message in enumerate(ask,1):
            para(f"{i}.  "+message)
    if r.get("variations"):
        para("实施边界","head")
        for note in r["variations"]:para(note)
    if r.get("calculations"):
        para("数值与统计口径","head")
        for name,expr,out,limit in r["calculations"]:
            para(name+"　"+expr.replace("*"," × ").replace("/"," ÷ ")+" = "+out+"。"+limit)
    if c.get("synthetic"):
        para("虚构教学材料，仅供核对示例，请勿递交。","note")
    else:
        para("本单仅供内部复核。请在官方系统核对申请人、全体发明人及申请事项。","note")
    if c.get("figures"):
        para(f"摘要附图建议选图{c['abstract_figure']}，请对照原图确认。","note")
    para("权利要求及附图核对" if c.get("figures") else "权利要求核对","title",bool(ask or r.get("variations") or r.get("calculations") or len(c["claims"])>7))
    para(r["problem"])
    def table(rows,sizes):
        t=d.add_table(rows=len(rows),cols=len(sizes))
        t.autofit=False
        for col,mm in zip(t.columns,sizes):col.width=Mm(mm)
        border=add(t._tbl.tblPr,"tblBorders")
        for k in ("bottom","insideH"):
            add(border,k,val="single",sz=5,color="AFBDC6")
        for i,row in enumerate(t.rows):
            pr=row._tr.get_or_add_trPr()
            add(pr,"cantSplit")
            if not i:add(pr,"tblHeader")
            for j,cell in enumerate(row.cells):
                cell.width=Mm(sizes[j])
                if not i:add(cell._tc.get_or_add_tcPr(),"shd",fill="E9EFF2")
                p=fmt(cell.paragraphs[0],Align.LEFT,False,Pt(16),4,4)
                put(p,str(rows[i][j]),10.5,not i,NAVY if not i else "17232B")
    rows=[["权项","引用","保留理由及附加限定"]]
    for i,q in enumerate(c["claims"],1):
        parents=q.get("parents",[])
        rows.append([i,"或".join(map(str,parents)) if parents else "独立",q["reason"]])
    table(rows,[15,22,128])
    if r.get("drawing_roles"):
        para("看图时的核对重点","head")
        for n,s in enumerate(r["drawing_roles"],1):
            para("图"+str(n)+("（摘要附图）" if c["abstract_figure"]==n else "")+"　"+s)
    d.save(path)
