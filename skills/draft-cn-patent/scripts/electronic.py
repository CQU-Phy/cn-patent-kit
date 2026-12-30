"""Construct and re-open four CNIPA national application body books, excluding request forms."""
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
from lxml import etree as ET
from PIL import Image
from checks import ensure
from books import NAMES, HEADS, sections
import standard

DTD="/dtdandxsl/cn-application-body-20080416.dtd"
TAGS=dict(zip(NAMES,("cn-claims","description","cn-drawings","cn-abstract")))
HEADER=('<?xml version="1.0" encoding="UTF-8"?>\r\n'
        '<!DOCTYPE cn-application-body SYSTEM "'+DTD+'">\r\n'
        '<?xml-stylesheet type="text/xsl" href="/dtdandxsl/showxml.xsl"?>\r\n')
add=ET.SubElement


def formula_image(tex):
    import warnings
    from matplotlib import mathtext, rc_context
    from matplotlib.font_manager import FontProperties
    dest=BytesIO()
    with warnings.catch_warnings(), rc_context({"text.usetex":False,"mathtext.fontset":"stix"}):
        warnings.simplefilter("error",UserWarning)
        mathtext.math_to_image("$"+tex+"$",dest,prop=FontProperties(size=12),dpi=480,format="png")
    im=Image.open(dest)
    w=im.width*25.4/480
    ensure(w<=158 and im.height<3600,"公式过大，请按语义拆分后再排版")
    return im,w


def jpeg(im):
    im=im.convert("RGBA")
    bg=Image.new("RGB",im.size,"white")
    bg.paste(im,mask=im.getchannel("A"))
    buf=BytesIO()
    bg.save(buf,"JPEG",quality=97,subsampling=0,dpi=(300,300))
    return buf.getvalue()


def create(c,claims,pics):
    files={}
    def book(code):
        root=ET.Element("cn-application-body",lang="zh",country="CN")
        return add(root,TAGS[code])
    def save(code,node):
        xml=HEADER+ET.tostring(node.getparent(),encoding="unicode")+"\r\n"
        files[f"{code}/{code}.xml"]=xml.encode("utf-8-sig")
    def img(code,parent,im,mm):
        j=1+sum(k.startswith(code+"/") and k.endswith(".jpg") for k in files)
        filename=f"{code}{j}.jpg"
        files[f"{code}/{filename}"]=jpeg(im)
        prefix={"100001":"icf","100002":"idf","100003":"if"}[code]
        add(parent,"img",id=prefix+f"{j:04}",file=filename,wi=str(max(1,round(mm))),
            he=str(max(1,round(mm*im.height/im.width))),top="0",left="0",
            **{"img-content":"drawing","img-format":"jpg","inline":"yes","orientation":"portrait"})
    def rich(code,node,s):
        last=None
        for i,part in enumerate(s.split("$")):
            if i%2:
                try:
                    im,w=formula_image(part)
                except Exception as e:
                    raise ValueError("公式无法无损排入 XML，请检查数学表达式或使用官方转换工具。"+str(e)) from e
                # Inline equations are attached images. No raw TeX is copied into application text.
                img(code,node,im,w)
                last=node[-1]
            elif last is None:
                node.text=part
            else:
                last.tail=part

    code="100001"
    cs=book(code)
    for i,q in enumerate(claims,1):
        cl=add(cs,"claim",id=f"c{i:04}",num=str(i))
        for j,s in enumerate(q):
            rich(code,add(cl,"claim-text"),s.removeprefix(f"{i}、") if not j else s)
    save(code,cs)
    code="100002"
    desc=book(code)
    add(desc,"invention-title").text=c["title"]
    n=nt=0
    def para():
        nonlocal n
        n+=1
        return add(sec,"p",id=f"p{n:04}",num=f"{n:04}",Italic="0")
    for i,(head,seq) in enumerate(sections(c),1):
        sec=add(desc,HEADS[head])
        add(sec,"heading",id=f"h{i:04}",level="2").text=head
        for v in seq:
            if isinstance(v,str):
                rich(code,para(),v)
            elif "equation" in v:
                rich(code,para(),"$"+v["equation"]+"$"+(f"（{v['number']}）" if v.get("number") else ""))
            else:
                nt+=1
                rich(code,para(),v["caption"])
                t=add(para(),"tables",num=f"{nt:04}",id=f"tab{nt:04}")
                table=add(t,"table",frame="all",colsep="1",rowsep="1")
                group=add(table,"tgroup",cols=str(len(v["table"][0])))
                body=add(group,"tbody")
                for row in v["table"]:
                    tr=add(body,"row")
                    for cell in row:
                        rich(code,add(tr,"entry"),cell)
    save(code,desc)
    if pics:
        code="100003"
        drawings=book(code)
        for i,(path,mm) in enumerate(pics,1):
            f=add(drawings,"figure",id=f"f{i:04}",num=f"{i:04}",**{"figure-labels":f"图{i}"})
            with Image.open(path) as im:
                img(code,f,im,mm)
        save(code,drawings)
    code="100004"
    ab=book(code)
    add(ab,"p",id="p0001",num="0001",Italic="0").text=c["abstract"]
    save(code,ab)
    return files


def package(path,files):
    with ZipFile(path,"x",compression=ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.writestr(ZipInfo(name,(2026,1,1,0,0,0)),files[name],compress_type=ZIP_DEFLATED)


def compare_word(code,node,folder,files):
    """Read back the actual saved DOCX, not the in-memory data used to create it."""
    from docx import Document
    from docx.oxml.ns import qn
    doc=Document(Path(folder)/(code+"_"+NAMES[code]+".docx"))
    rows=[]
    for p in doc.element.body.iter(qn("w:p")):
        parts=[]
        for x in p.iter():
            if x.tag==qn("w:t"):
                parts.append(x.text or "")
            elif x.tag in (qn("m:oMath"),qn("w:drawing")):
                parts.append("\ufffc")
        if parts:
            rows.append("".join(parts))
    def plain(p):
        return (p.text or "")+"".join(("\ufffc" if x.tag=="img" else plain(x))+(x.tail or "") for x in p)
    compare=[]
    if code=="100001":
        for i,q in enumerate(node,1):
            for j,chunk in enumerate(q):
                compare.append((f"{i}、" if j==0 else "")+plain(chunk))
    elif code=="100002":
        for v in node.iter():
            if v.tag in ("invention-title","heading") or (v.tag=="p" and v.find("tables") is None):
                compare.append(plain(v))
            elif v.tag=="entry":
                compare.append(plain(v))
        ensure(len(doc.tables)==len(node.findall(".//tables")),"表格数量和 Word 不一致")
        for table,x in zip(doc.tables,node.findall(".//tables")):
            ensure([len(row.cells) for row in table.rows]==[len(row) for row in x.iter("row")],"表格行列与 Word 不一致")
    elif code=="100003":
        ids=doc.element.body.xpath(".//a:blip/@r:embed")
        ensure(len(ids)==len(node)==len(doc.inline_shapes),"附图数量与 Word 不一致")
        for i,(figure,rid,shape) in enumerate(zip(node,ids,doc.inline_shapes),1):
            compare.extend(["\ufffc",f"图 {i}"])
            img=figure.find("img")
            ensure(img is not None,"附图缺少图片")
            key=code+"/"+img.get("file","")
            ensure(key in files,"图像缺失 "+key)
            ensure(abs(shape.width.mm-int(img.get("wi")))<=0.51 and
                   abs(shape.height.mm-int(img.get("he")))<=0.51,f"图{i} 尺寸与 Word 不一致")
            with Image.open(BytesIO(doc.part.related_parts[rid].blob)) as original:
                ensure(original.width*original.height<50000000,"Word 图像过大")
                ensure(jpeg(original)==files[key],f"图{i} 与 Word 分册的图像不一致，请在同一环境重新导出并核对")
    else:
        compare=[plain(v) for v in node]
    ensure(rows==compare,code+" Word 和 XML 存在段落、文字或对象位置差异")


def verify(path,expected=None,word=None):
    dtd=standard.load()
    notes=[]
    if dtd is None:
        notes.append("尚未缓存官方 DTD。运行 standard 后再 verify。")
    with ZipFile(path) as z:
        names=z.namelist()
        ensure(len(names)<=6000 and sum(i.file_size for i in z.infolist())<=320*1024**2,"压缩包过大")
        ensure(len(set(names))==len(names) and z.testzip() is None,"压缩包重复条目或损坏")
        ensure(all(re.fullmatch(r"10000[1-4]/[0-9]+\.(?:xml|jpg)",p) for p in names),"文件路径不符合本工具的目录约定")
        files={p:z.read(p) for p in names}
    codes=sorted({n.split("/")[0] for n in names})
    ensure({"100001","100002","100004"}<=set(codes),"缺少必需的正文文件")
    used=set()
    result={}
    for code in codes:
        name=f"{code}/{code}.xml"
        ensure(name in files,"目录缺少同名 XML")
        raw=files[name]
        ensure(raw.startswith(HEADER.encode("utf-8-sig")) and raw.count(b"<!DOCTYPE")==1 and b"<!ENTITY" not in raw,"XML 声明与本工具输出不一致")
        root=ET.fromstring(raw,parser=ET.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
        ensure(root.tag=="cn-application-body" and root.get("lang")=="zh" and root.get("country")=="CN"
               and len(root)==1 and root[0].tag==TAGS[code],"正文类别或国家语言错误")
        if dtd is not None:
            valid=dtd.validate(root)
            for entry in dtd.error_log:
                if entry.type_name=="DTD_CONTENT_NOT_DETERMINIST" and "cn-drawings" in entry.message:
                    notes.append("官方 DTD 的 cn-drawings 内容模型存在歧义提示。已另核连续图号和单图单文件。")
                else:
                    raise ValueError(f"{code} DTD 校验错误 {entry.message}")
            ensure(valid,"DTD 校验失败 "+code)
        node=root[0]
        if word:
            compare_word(code,node,word,files)
        used.add(name)
        ids={"100001":"claim","100002":".//p","100003":"figure","100004":"p"}
        entries=node.findall(ids[code])
        result[NAMES[code]]=len(entries)
        ensure(entries and all(a.get("num")== (str(i) if code=="100001" else f"{i:04}") for i,a in enumerate(entries,1)), code+" 内容为空或编号不连续")
        if code=="100003":
            ensure(len(entries)==len(node) and all(len(f)==1 and f[0].tag=="img" and f.get("figure-labels")==f"图{i}" for i,f in enumerate(entries,1)),"附图与图号不一致")
        if code=="100002":
            heads=[h.text for h in node.findall(".//heading")]
            ensure(node.findtext("invention-title") and heads[:2]==["技术领域","背景技术"] and heads[-1:]==["具体实施方式"]
                   and ("附图说明" in heads)==("100003" in codes),"说明书标题或附图说明不一致")
        if code=="100004":
            ensure(len(entries)==1 and 1<=len("".join(node.itertext()))<=300,"摘要长度或段数异常")
        for item in node.iter("img"):
            p=code+"/"+item.attrib["file"]
            ensure(p in files and p.endswith(".jpg") and p not in used,"图像缺失或复用错误 "+p)
            with Image.open(BytesIO(files[p])) as im:
                ensure(im.format=="JPEG" and im.width*im.height<50000000,"图像损坏或过大")
                im.load()
            ensure(0<int(item.get("wi"))<=160 and 0<int(item.get("he"))<=230,"图像尺寸异常")
            used.add(p)
    ensure(used==set(files),"含未引用文件")
    if expected is not None:
        ensure(expected==files,"压缩包回读与生成结果不一致")
    return {"books":result,"word_match":bool(word),"DTD":dtd is not None,"notes":list(dict.fromkeys(notes)),"sha256":standard.sha(Path(path).read_bytes())}
