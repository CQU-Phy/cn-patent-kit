"""Separate author-entered text from the guidance in the supplied disclosure form."""
import re
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
from intake import mask

MARKER="CN-PATENT-KIT-V3"


def clean(s):
    return re.sub("【(?:填写|选填|插入图片|填写图意|填写或粘贴)】","",s).strip()


def parse(path):
    if path.suffix.lower() in (".md",".txt",".markdown"):
        lines=path.read_text(encoding="utf-8-sig").splitlines()
        if not lines or MARKER not in lines[0]:
            return None
        pairs=[]
        code="补充"
        pending=[]
        for line in lines[1:]:
            if not line.strip() or line.lstrip().startswith(("#",">","<!--")):
                continue
            m=re.fullmatch(r"\s*([A-Z]\d{2})\s*[：:]\s*(.*)",line)
            if m:
                if pending:
                    pairs.append((code,"\n".join(pending),[]))
                code,s=m.groups()
                pending=[]
            else:
                s=line.strip()
            if clean(s):
                pending.append(clean(s))
        if pending:
            pairs.append((code,"\n".join(pending),[]))
        return pairs
    if path.suffix.lower()!=".docx":
        return None
    from docx import Document
    from docx.oxml.ns import qn
    doc=Document(path)
    if not any(x.get(qn("w:val"),"").startswith(MARKER) for x in doc.element.body.iter(qn("w:tblCaption"))) and not any(
        x.get(qn("w:val"))=="KitGuide" for x in doc.element.body.iter(qn("w:pStyle"))):
        return None
    def flat(node):
        return "\n".join("".join((x.text or "") if x.tag in (qn("w:t"),qn("m:t")) else
               (" " if x.tag in (qn("w:tab"),qn("w:br")) else "") for x in p.iter()).strip()
               for p in node.iter(qn("w:p"))).strip()
    def images(node):
        result=[]
        for elem in node.iter():
            if elem.tag not in (qn("a:blip"),"{urn:schemas-microsoft-com:vml}imagedata"):
                continue
            rid=elem.get(qn("r:embed")) or elem.get(qn("r:id"))
            if rid in doc.part.rels and not doc.part.rels[rid].is_external:
                part=doc.part.rels[rid].target_part
                if part.content_type.startswith("image/"):
                    result.append(str(part.partname).lstrip("/"))
        return result
    pairs=[]
    for item in doc.element.body:
        if item.tag==qn("w:tbl"):
            for row in item.findall(qn("w:tr")):
                cells=row.findall(qn("w:tc"))
                if len(cells)<1:
                    continue
                m=re.match(r"^([A-Z]\d{2})\b",flat(cells[0]))
                if m and len(cells)>1:
                    code=m.group(1)
                    s=clean(" ｜ ".join(flat(c) for c in cells[1:]))
                else:
                    code="补充"
                    s=clean(flat(row))
                media=images(row)
                if s or media:
                    pairs.append((code,s,media))
        elif item.tag in (qn("w:p"),qn("w:sdt")):
            if any(n.get(qn("w:val")) in ("KitGuide","Title","Heading1","Heading2","KitNote") for n in item.iter(qn("w:pStyle"))):
                continue
            s=clean(flat(item))
            media=images(item)
            if s or media:
                pairs.append(("补充",s,media))
    return pairs


def form_data(pairs):
    from intake import inspect_source
    fields,blocks,images,segments={},{},[],{}
    for n,(code,txt,media) in enumerate(pairs,1):
        key=f"B{n}"
        fields.setdefault(code,[]).append(key)
        blocks[key]=mask(txt) if txt else "〔附图〕"
        if "\n" in txt:
            segments.update({f"{key}.{i}":mask(t) for i,t in enumerate(txt.splitlines(),1) if t.strip()})
        for member in media:
            images.append({"id":"I"+str(len(images)+1),"near":key,"field":code,"part":member})
    topics=inspect_source(Path("form.txt"),blocks)["topics"]
    if images:
        topics["drawings"]="对照所有原图检查标记、引线、流向与裁切。"
    return dict(blocks=blocks,form=fields,template_empty=not any(s for _,s,_ in pairs),
                segments=segments,illustrations=images,topics=topics)


def extract(src,paths,target):
    """Use generated identifiers, never ZIP entry names as destination paths."""
    from PIL import Image,ImageOps
    if not src["illustrations"]:
        return
    target.mkdir(parents=True,exist_ok=False)
    for d in src["illustrations"]:
        doc=paths[int(d["id"].split(".")[0][1:])-1] if "." in d["id"] else paths[0]
        try:
            with ZipFile(doc) as z:
                raw=z.read(d["part"])
            with Image.open(BytesIO(raw),formats=["JPEG","PNG","TIFF","BMP","GIF"]) as a:
                if a.width*a.height>48_000_000 or getattr(a,"n_frames",1)!=1:
                    raise ValueError("过大或多帧图件")
                im=ImageOps.exif_transpose(a).convert("RGBA")
                bg=Image.new("RGB",im.size,"white")
                bg.paste(im,mask=im.getchannel("A"))
                name=d["id"]+".png"
                bg.save(target/name)
                d["image"]=target.name+"/"+name
                d["size"]=list(im.size)
        except (OSError,KeyError,ValueError,Image.DecompressionBombError):
            src["warnings"].append(d["id"]+" 未转成 PNG，请按原页目读矢量图、公式或特殊图像。")
