"""Black-line drawing primitives for arrangements, true grids, cross sections and signal paths."""
import math
import unicodedata
import xml.etree.ElementTree as ET
from checks import ensure,fields


def draw(f,base,font,common):
    fields(f,common+" kind canvas items","附图")
    w,h=f["canvas"]
    ensure(all(type(n) is int and 80<=n<=3000 for n in (w,h)),"画布边长范围为 80 到 3000")
    ensure(1<=len(f["items"])<=1200,"附图过于复杂，按关系分图")
    svg=ET.Element("svg",xmlns="http://www.w3.org/2000/svg",viewBox=f"0 0 {w} {h}",width=str(w),height=str(h))
    ET.SubElement(svg,"rect",width=str(w),height=str(h),fill="white")
    marker=ET.SubElement(ET.SubElement(svg,"defs"),"marker",id="tip",markerWidth="7",markerHeight="7",refX="6",refY="3.5",orient="auto")
    ET.SubElement(marker,"path",d="M0 1 L6 3.5 L0 6 Z",fill="black")
    mx=ET.Element("mxfile",host="app.diagrams.net")
    root=ET.SubElement(ET.SubElement(ET.SubElement(mx,"diagram",name="图"),"mxGraphModel",page="0"),"root")
    ET.SubElement(root,"mxCell",id="0")
    ET.SubElement(root,"mxCell",id="1",parent="0")
    letters,segments=[],[]
    def xy(x,y):
        ensure(0<=x<=w and 0<=y<=h,f"坐标 {x},{y} 在画布之外")
    def cell(s,edge=False,value=""):
        opts={"parent":"1","id":"i"+str(len(root)),("edge" if edge else "vertex"):"1","value":value,
              "style":s+";html=0;strokeColor=#000000;fontColor=#000000;"}
        return ET.SubElement(root,"mxCell",opts)
    def shape(tag,x,y,b,t,sw=2):
        xy(x,y);xy(x+b,y+t)
        ensure(b>0 and t>0,"形状大小无效")
        attrs={"stroke-width":str(sw),"stroke":"black","fill":"white"}
        if tag=="rect":
            ET.SubElement(svg,"rect",x=str(x),y=str(y),width=str(b),height=str(t),**attrs)
        else:
            ET.SubElement(svg,"ellipse",cx=str(x+b/2),cy=str(y+t/2),rx=str(b/2),ry=str(t/2),**attrs)
        item=cell(("rectangle" if tag=="rect" else "ellipse")+f";rounded=0;strokeWidth={sw};fillColor=#ffffff")
        ET.SubElement(item,"mxGeometry",{"as":"geometry","x":str(x),"y":str(y),"width":str(b),"height":str(t)})
    def path(points,style,sw):
        ensure(2<=len(points)<=100,"连线至少两个点")
        for x,y in points:xy(x,y)
        arrow=style in ("arrow","dasharrow")
        dash=style in ("dash","dasharrow")
        for a,b in zip(points,points[1:]):
            ensure(a!=b,"存在零长度线段")
            segments.append((a,b))
        if arrow:
            ensure(math.dist(*points[-2:])>=sw*6,"箭头末段太短")
        props={"stroke":"black","fill":"none","stroke-width":str(sw)}
        if arrow:props["marker-end"]="url(#tip)"
        if dash:props["stroke-dasharray"]="8 6"
        ET.SubElement(svg,"polyline",points=" ".join(f"{x},{y}" for x,y in points),**props)
        edge=cell(f"noEdgeStyle=1;rounded=0;strokeWidth={sw};dashed={int(dash)};endArrow="+("block" if arrow else "none"),True)
        geo=ET.SubElement(edge,"mxGeometry",{"as":"geometry","relative":"1"})
        for role,(x,y) in (("sourcePoint",points[0]),("targetPoint",points[-1])):
            ET.SubElement(geo,"mxPoint",{"as":role,"x":str(x),"y":str(y)})
        if len(points)>2:
            arr=ET.SubElement(geo,"Array",{"as":"points"})
            for x,y in points[1:-1]:ET.SubElement(arr,"mxPoint",x=str(x),y=str(y))
    def write(x,y,s,size=20):
        from figures import text
        text(s)
        ensure(isinstance(s,str) and s.strip() and len(s)<=100 and 10<=size<=80,"文字过长或字号不合适")
        for j,t in enumerate(s.split("\n")):
            yy=y+(j-s.count("\n")/2)*size*1.22
            half=sum((1 if unicodedata.east_asian_width(ch) in "FW" else .59) for ch in t)*size*.5
            xy(x-half,yy-size/2);xy(x+half,yy+size/2)
            for a,b,l,r,z in letters:
                ensure(abs(x-a)>=half+l-2 or abs(yy-b)>=(size+r)*.45,f"图中文字重叠 {t} / {z}")
            letters.append((x,yy,half,size,t))
            ET.SubElement(svg,"text",{"x":str(x),"y":str(yy+size*.345),"text-anchor":"middle","font-size":str(size),"font-family":font}).text=t
            item=cell(f"text;whiteSpace=nowrap;align=center;verticalAlign=middle;strokeWidth=0;fillColor=none;fontSize={size}",value=t)
            item.set("style",item.get("style")+"strokeColor=none;")
            ET.SubElement(item,"mxGeometry",{"as":"geometry","x":str(x-half),"y":str(yy-size*.61),
                                         "width":str(2*half),"height":str(size*1.22)})
    for elem in f["items"]:
        op,*a=elem
        if op in ("rect","ellipse"):
            shape(op,*a)
        elif op=="box":
            x,y,b,t,s,*more=a
            ensure(len(more)<=1,"box 仅支持一个可选字号")
            size=more[0] if more else 20
            ensure((1+s.count("\n"))*size*1.17<t,"文字超出框高 "+s)
            shape("rect",x,y,b,t)
            write(x+b/2,y+t/2,s,size)
            ensure(all(half+3<=b/2 for _,_,half,_,_ in letters[-1-s.count("\n"):]),"文字超出框宽 "+s)
        elif op=="text":
            write(*a)
        elif op in ("line","arrow","dash","dasharrow"):
            path(a[0],op,a[1] if len(a)==2 else 2)
        elif op=="grid":
            x,y,b,t,nx,ny,*other=a
            ensure(all(type(v) is int and 1<=v<=80 for v in (nx,ny)),"格数不合法")
            shape("rect",x,y,b,t)
            sw=other[0] if other else 1
            for i in range(1,nx):path([(x+b*i/nx,y),(x+b*i/nx,y+t)],"line",sw)
            for j in range(1,ny):path([(x,y+t*j/ny),(x+b,y+t*j/ny)],"line",sw)
        else:raise ValueError("无此制图指令 "+str(op))
    for (x,y),(u,v) in segments:
        for a,b,r,sz,s in letters:
            if x==u or y==v:
                ensure(max(x,u)<=a-r+2 or min(x,u)>=a+r-2 or max(y,v)<=b-.43*sz or min(y,v)>=b+.43*sz,
                       f"线段 {(x,y),(u,v)} 穿过文字 {s}")
    ET.ElementTree(mx).write(base.with_suffix(".drawio"),encoding="utf-8",xml_declaration=True)
    file=base.with_suffix(".svg")
    ET.ElementTree(svg).write(file,encoding="utf-8",xml_declaration=True)
    from figures import raster
    raster(file,min(2600,round(7800*w/h)))
    return w*15/min([row[3] for row in letters] or [20])
