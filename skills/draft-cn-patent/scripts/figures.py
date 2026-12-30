"""Create local, monochrome technical diagrams. Input is data, never executable DOT or arbitrary SVG."""
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET

from checks import array, ensure, fields, label
from source import run

FONT = "Microsoft YaHei" if sys.platform == "win32" else ("PingFang SC" if sys.platform == "darwin" else "Noto Sans CJK SC")
COMMON = "caption features width_mm break_before"


def raster(file,width):
    """Only accept SVG produced by the trusted local drawing routines."""
    png=file.with_suffix(".png")
    try:
        import resvg_py
        png.write_bytes(resvg_py.svg_to_bytes(svg_string=file.read_text(encoding="utf8"),
                        width=width,background="white",font_family=FONT))
    except ImportError:
        ensure(shutil.which("inkscape"),"制图需要 resvg-py 或 Inkscape。")
        run(["inkscape",file,"--export-filename="+str(png),"--export-width="+str(width)])


def text(x):
    label(x, "图中文字")
    ensure(len(x) <= 120 and not re.search(r"[\\$<>\r]|待确认|待补充|TODO|TBD|【填写|【替换|请粘贴|请填写", x),
           "请缩短图中文字，使用纯文本，比较符用 ≤、≥ 等")
    return x


def q(x):
    return json.dumps(x, ensure_ascii=False)


def edit_graph(path, layout, nodes, edges):
    # Derive independently movable nodes and connected arrows from Graphviz positions.
    model = ET.Element("mxfile", host="app.diagrams.net")
    g = ET.SubElement(ET.SubElement(model, "diagram", name="附图"),"mxGraphModel",
                      grid="1", page="0", math="0")
    root = ET.SubElement(g,"root")
    ET.SubElement(root,"mxCell",id="0")
    ET.SubElement(root,"mxCell",id="1",parent="0")
    h = float(layout["bb"].split(",")[3])
    def point(x,y):
        return str(round(24+x*1.5,2)),str(round(24+(h-y)*1.5,2))
    for obj in layout["objects"]:
        k = obj["name"]
        val,shape = nodes[k]
        style = {"diamond":"rhombus","box":"rectangle","ellipse":"ellipse"}[shape]
        elem = ET.SubElement(root,"mxCell",id="n"+k,parent="1",value=val,vertex="1",
                             style=style+";html=0;whiteSpace=wrap;fontSize=21;rounded=0;strokeWidth=1.6;fillColor=#ffffff;strokeColor=#000000;fontColor=#000000;")
        x,y = map(float,obj["pos"].split(","))
        w,t = 72*float(obj["width"]),72*float(obj["height"])
        a,b = point(x-w/2,y+t/2)
        ET.SubElement(elem,"mxGeometry",{"as":"geometry","x":a,"y":b,"width":str(round(1.5*w,2)),"height":str(round(1.5*t,2))})
    for i,(a,b,txt) in enumerate(edges):
        elem = ET.SubElement(root,"mxCell",id="e"+str(i),parent="1",edge="1",source="n"+a,target="n"+b,value=txt,
                             style="edgeStyle=orthogonalEdgeStyle;rounded=0;endArrow=block;endFill=1;fontSize=18;strokeWidth=1.5;strokeColor=#000000;fontColor=#000000;labelBackgroundColor=#ffffff;")
        ET.SubElement(elem,"mxGeometry",{"as":"geometry","relative":"1"})
    ET.ElementTree(model).write(path,encoding="utf-8",xml_declaration=True)


def graph(f, base):
    fields(f, COMMON+" kind direction nodes edges", "结构图")
    ensure(shutil.which("dot"), "流程图和结构图需要 Graphviz dot")
    direction = f.get("direction","TB")
    ensure(direction in ("TB","LR"),"direction 只能是 TB 或 LR")
    nodes, edges = {}, []
    for node in array(f["nodes"],"nodes"):
        ensure(isinstance(node,list) and len(node) in (2,3), "节点格式为 [代号,文字,形状]")
        k, val = node[:2]
        shape = node[2] if len(node)==3 else "box"
        ensure(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,25}", k) and k not in nodes, "节点代号不合法或重复")
        ensure(shape in ("diamond","box","ellipse"), "请使用 box、diamond 或 ellipse")
        nodes[k] = (text(val),shape)
    ensure(1 < len(nodes) <= 45 and len(f["edges"]) <= 80, "请按技术主题拆分复杂附图，或用合适的原图")
    for edge in array(f["edges"],"edges"):
        ensure(isinstance(edge,list) and len(edge) in (2,3), "连线须为 [起点,终点,可选边标签]")
        a,b = edge[:2]
        ensure(a in nodes and b in nodes, "连线有未定义的端点")
        edges.append((a,b,text(edge[2]) if len(edge)>2 else ""))
    for k,(_,shape) in nodes.items():
        ensure(any(k in (a,b) for a,b,_ in edges), f"存在孤立节点 {k}")
        if shape=="diamond":
            exits=[txt for a,b,txt in edges if a==k]
            ensure(len(set(exits))>=2 and all(exits),f"判定节点 {k} 应标明至少两个不同出口")
    parts=["digraph G {",f'graph [bgcolor="white",pad="0.07",rankdir={direction},nodesep="0.4",ranksep="0.40",splines=polyline,outputorder=edgesfirst];',
           f'node [fontname={q(FONT)},fontsize=15,color=black,penwidth=1.15,height=0.52,margin="0.14,0.095"];',
           f'edge [fontname={q(FONT)},fontsize=13,arrowsize=0.78,penwidth=1.05];']
    for k,(val,shape) in nodes.items():
        parts.append(f'{q(k)} [shape={shape}, label={q(val)}];')
    for a,b,txt in edges:
        parts.append(f'{q(a)} -> {q(b)} [label={q(txt)}];')
    base.with_suffix(".dot").write_text("\n".join(parts+["}"]),encoding="utf-8")
    def dot(fmt, *args):
        out, err = run(["dot", *args, "-T"+fmt,base.with_suffix(".dot")])
        ensure("Error:" not in err and "too large" not in err and out,"请检查附图布局，过大时拆图")
        return out
    base.with_suffix(".svg").write_bytes(dot("svg"))
    base.with_suffix(".png").write_bytes(dot("png","-Gdpi=360"))
    layout = json.loads(dot("json"))
    edit_graph(base.with_suffix(".drawio"), layout, nodes, edges)
    return float(layout["bb"].split(",")[2])+10


def timing(f, base):
    fields(f, COMMON+" kind ticks tracks", "时序图")
    ticks = array(f["ticks"], "ticks")
    tracks = array(f["tracks"],"tracks")
    ensure(2<=len(ticks)<=12 and 1<=len(tracks)<=14, "时序图每幅建议 2 至 12 列、1 至 14 行")
    w,h,x0,dx = 156+86*len(ticks),58+58*len(tracks),142,86
    svg = ET.Element("svg",xmlns="http://www.w3.org/2000/svg",viewBox=f"0 0 {w} {h}",width=str(w),height=str(h))
    ET.SubElement(svg,"rect",width=str(w),height=str(h),fill="white")
    def put(x,y,s,n=5):
        ensure(len(text(s))<=n,"时序图标签过长，请简写并在实施例解释")
        ET.SubElement(svg,"text",{"x":str(x),"y":str(y),"font-size":"16","font-family":FONT,"text-anchor":"middle"}).text=s
    def line(x,y,u,v,dash=False):
        ET.SubElement(svg,"path",{"d":f"M {x} {y} L {u} {v}","fill":"none","stroke":"black",
                                  "stroke-width":"0.8" if dash else "1.8","stroke-dasharray":"4 5" if dash else "none"})
    for j,t in enumerate(ticks):
        put(x0+dx*(j+0.5),24,t)
    for j in range(len(ticks)+1):
        line(x0+j*dx,34,x0+j*dx,h-13,True)
    for i,row in enumerate(tracks):
        ensure(isinstance(row,list) and len(row)==len(ticks)+1, "每行需要名称和逐列值")
        y=66+i*58
        put(70,y+5,row[0],8)
        vals=row[1:]
        if all(v in ("0","1") for v in vals):
            prev=None
            for j,v in enumerate(vals):
                x=x0+j*dx
                yy=y+(14 if v=="0" else -14)
                line(x,yy,x+dx,yy)
                if prev is not None and prev!=yy:
                    line(x,prev,x,yy)
                prev=yy
        else:
            for j,v in enumerate(vals):
                x=x0+j*dx
                ET.SubElement(svg,"path",d=f"M{x} {y} l6 -17 h{dx-12} l6 17 -6 17 h{-dx+12} Z",stroke="black",fill="white")
                put(x+dx/2,y+5,v,4)
    file=base.with_suffix(".svg")
    ET.ElementTree(svg).write(file, encoding="utf-8", xml_declaration=True)
    raster(file,2300)
    return w


def render(f, n, folder, local, warnings):
    from PIL import Image
    base = folder / ("fig%02d"%n)
    png = base.with_suffix(".png")
    kind=f.get("kind","graph")
    if kind=="chain":
        fields(f,COMMON+" kind steps","顺序流程图")
        seq=array(f["steps"],"steps")
        ensure(2<=len(seq)<=8,"每张顺序图用 2 至 8 步，较长流程请拆图")
        flags=[]
        for j,step in enumerate(seq):
            y=16+108*j
            flags.append(["box",16,y,508,68,text(step),23])
            if j+1<len(seq):flags.append(["arrow",[[270,y+68],[270,y+108]],2])
        from plate import draw
        natural=draw({"kind":"plate","canvas":[540,len(seq)*108-8],"items":flags},base,FONT,COMMON)
    elif kind=="graph":
        natural=graph(f,base)
    elif kind=="plate":
        from plate import draw
        natural=draw(f,base,FONT,COMMON)
    elif kind=="schematic":
        natural=schematic(f,base)
    elif kind=="timing":
        natural=timing(f,base)
    elif kind=="png":
        fields(f,COMMON+" kind file","原图")
        p = (local / f["file"]).resolve()
        ensure(p.parent==local.resolve() and p.suffix.lower()==".png" and p.stat().st_size<40*1024*1024, "请使用与案件同目录的可信 PNG 副本")
        from PIL import ImageOps
        with Image.open(p) as src:
            ensure(src.format=="PNG" and src.width*src.height<50000000 and getattr(src,"n_frames",1)==1,"需要静态 PNG")
            im=ImageOps.exif_transpose(src).convert("RGBA")
            bg=Image.new("RGB",im.size,"white")
            bg.paste(im,mask=im.getchannel("A"))
            bg.save(png,"PNG")
        natural=None
        warnings.append(f"图{n} 导入原图，人工确认来源、标记、图内数字、隐私及元数据。")
    else:
        raise ValueError("kind 支持 chain、graph、plate、schematic、timing、png")
    with Image.open(png) as im:
        w,h = im.size
        ensure(im.format=="PNG" and w*h<50000000 and min(w,h)>20, "无效 PNG 或尺寸异常")
        im.verify()
    if kind=="png":
        from PIL import ImageStat
        with Image.open(png) as im:
            ensure(ImageStat.Stat(im.convert("L")).stddev[0]>1,"图像接近空白，请核对来源")
    mm = min(float(f.get("width_mm",min(153,max(78,(natural or 410)*0.37)))), 160, 204*w/h)
    ensure(mm>=32,"附图过高或过窄，请拆分")
    if natural and (18 if kind=="schematic" else 15)*mm*72/(25.4*natural) < 8.5:
        warnings.append(f"图{n} 缩放后文字偏小，请精简或拆分并查看成品。")
    if w*25.4/mm < 220:
        warnings.append(f"图{n} 在 Word 中有效分辨率偏低，建议换用清晰原图。")
    return png, mm


def schematic(f,base):
    """Orthogonal paths with prescribed ports. Emit native connectors and editable SVG geometry."""
    fields(f,COMMON+" kind canvas boxes routes","定点框图")
    w,h=f["canvas"]
    ensure(all(isinstance(t,int) and 80<=t<=3000 for t in (w,h)),"画布边长须为 80 至 3000")
    svg=ET.Element("svg",xmlns="http://www.w3.org/2000/svg",viewBox=f"0 0 {w} {h}",width=str(w),height=str(h))
    ET.SubElement(svg,"rect",width=str(w),height=str(h),fill="white")
    mk=ET.SubElement(ET.SubElement(svg,"defs"),"marker",id="tip",markerWidth="8",markerHeight="8",refX="7",refY="4",orient="auto")
    ET.SubElement(mk,"path",d="M0 1 L7 4 L0 7 Z",fill="black")
    mx=ET.Element("mxfile",host="app.diagrams.net")
    root=ET.SubElement(ET.SubElement(ET.SubElement(mx,"diagram",name="附图"),"mxGraphModel",page="0"),"root")
    ET.SubElement(root,"mxCell",id="0")
    ET.SubElement(root,"mxCell",id="1",parent="0")
    def put(s,x,y,sz):
        ensure(0<=x<=w and 0<=y<=h,"文字坐标越界")
        for j,part in enumerate(text(s).split("\n")):
            cy=y+(j-s.count("\n")/2)*sz*1.3
            ET.SubElement(svg,"text",{"x":str(x),"y":str(cy+sz*.35),"font-size":str(sz),
                          "text-anchor":"middle","font-family":FONT}).text=part
    def geom(cell,x,y,bw,bh):
        ET.SubElement(cell,"mxGeometry",{"as":"geometry","x":str(x),"y":str(y),"width":str(bw),"height":str(bh)})
    boxes={}
    for key,s,x,y,bw,bh in array(f["boxes"],"boxes"):
        ensure(key not in boxes and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]*",key),"框代号须唯一")
        ensure(0<x<x+bw<w and 0<y<y+bh<h,"框越界")
        ensure(all(x>=xx+ww or x+bw<=xx or y>=yy+hh or y+bh<=yy for xx,yy,ww,hh in boxes.values()),"框发生重叠")
        boxes[key]=(x,y,bw,bh)
        ET.SubElement(svg,"rect",x=str(x),y=str(y),width=str(bw),height=str(bh),stroke="black",fill="white",**{"stroke-width":"2"})
        put(s,x+bw/2,y+bh/2,20)
        cell=ET.SubElement(root,"mxCell",id="n"+key,parent="1",vertex="1",value=s,
                    style="rounded=0;whiteSpace=wrap;html=0;fontSize=20;strokeWidth=2;fillColor=#ffffff;strokeColor=#000000;fontColor=#000000;")
        geom(cell,x,y,bw,bh)
    def port(key,pt):
        x,y,bw,bh=boxes[key]
        a,b=(pt[0]-x)/bw,(pt[1]-y)/bh
        ensure(0<=a<=1 and 0<=b<=1 and (a in (0,1) or b in (0,1)),f"端点 {pt} 未落在 {key} 的边界")
        return a,b
    for i,route in enumerate(array(f["routes"],"routes")):
        ensure(len(route) in (3,4),"连线需要起止框、点列和可选标签")
        a,b,pts=route[:3]
        ensure(a in boxes and b in boxes and len(pts)>=2,"端点框或点列错误")
        ex,ey=port(a,pts[0])
        tx,ty=port(b,pts[-1])
        for (x,y),(u,v) in zip(pts,pts[1:]):
            ensure(0<=u<=w and 0<=v<=h and (x==u) != (y==v),"连线须为画布内非零正交线")
            for xx,yy,ww,hh in boxes.values():
                ensure(max(x,u)<=xx or min(x,u)>=xx+ww or max(y,v)<=yy or min(y,v)>=yy+hh, "连线穿过模块")
        ET.SubElement(svg,"polyline",points=" ".join(f"{x},{y}" for x,y in pts),fill="none",
                      stroke="black",**{"stroke-width":"2","marker-end":"url(#tip)"})
        cell=ET.SubElement(root,"mxCell",id=f"e{i}",parent="1",edge="1",source="n"+a,target="n"+b,
                          style=f"noEdgeStyle=1;rounded=0;strokeWidth=2;strokeColor=#000000;endArrow=block;exitX={ex};exitY={ey};entryX={tx};entryY={ty};")
        geo=ET.SubElement(cell,"mxGeometry",{"as":"geometry","relative":"1"})
        if len(pts)>2:
            arr=ET.SubElement(geo,"Array",{"as":"points"})
            for x,y in pts[1:-1]:
                ET.SubElement(arr,"mxPoint",x=str(x),y=str(y))
        if len(route)==4:
            s,x,y=route[3]
            put(s,x,y,18)
            cell=ET.SubElement(root,"mxCell",id=f"l{i}",parent="1",vertex="1",value=s,
                               style="text;html=0;whiteSpace=nowrap;align=center;verticalAlign=middle;fontSize=18;fontColor=#000000;")
            bw=max(len(t) for t in s.split("\n"))*18
            geom(cell,x-bw/2,y-12,bw,24)
    ET.ElementTree(mx).write(base.with_suffix(".drawio"),encoding="utf-8",xml_declaration=True)
    file=base.with_suffix(".svg")
    ET.ElementTree(svg).write(file,encoding="utf-8",xml_declaration=True)
    raster(file,2300)
    return w
