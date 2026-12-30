"""Offline checks with fictional materials. No access to user files or online services."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
import json
import tempfile
from copy import deepcopy
from checks import check
from source import collection, index
from review import number, open_items

BASE=Path(__file__).resolve().parent.parent/"assets"

def run():
    c=json.loads((BASE/"example.json").read_text(encoding="utf-8"))
    source=BASE/"disclosure.txt"
    data=index(source)
    good=[]
    rejected=[]
    def ok(description,case,src=data):
        notes=check(deepcopy(case),src)[-1]
        good.append(description)
        return notes
    def fail(description,part,func):
        try:
            func()
        except ValueError as e:
            if part not in str(e):raise AssertionError(description+" 错误原因不对 "+str(e))
            rejected.append(description)
            return
        raise AssertionError("未拦截 "+description)
    def bad(description,needle,path,value):
        case=deepcopy(c)
        target=case
        for key in path[:-1]:
            target=target[key]
        target[path[-1]]=value
        fail(description,needle,lambda:check(case,data))
    ok("无图工艺",c)
    bad("材料版本不符","交底文件发生变化",["source_sha256"],"0"*64)
    bad("摘录不存在","原文锚点",["features","upper","quote"],"先在纸板下表面开孔")
    bad("实施段号错位","的术语未见",["features","extend","support"],[2])
    bad("权项片段被改写","完整短句",["claims",0,"chart",0,1],"改用基底纸层")
    bad("实施依据不对应","实施段缺少",["claims",0,"chart",0,2],"没有公开的贴合操作")
    bad("缺权项依据","有效的 chart",["claims",0,"chart"],[])
    bad("新增实质段无对照","没有对照",["claims",0,"body"],["以导向装置在纸板两面开出安装槽；",*c["claims"][0]["body"]])
    bad("错误引用在后项","不重复的在前权项",["claims",1,"parents"],[3])
    bad("跨主题误引","主题名称不一致",["claims",1,"subject"],"挂架")
    bad("引用未定义步骤","没有可引用步骤",["claims",1,"body"],["在步骤S99中，"+c["claims"][1]["body"][0]])
    bad("遗漏工艺疑点处置","处置记录",["review","decisions"],{})
    bad("正文残留占位语","待填信息",["effects"],["性能待确认。"])
    bad("无对应图号","正文引用不存在",["effects"],["如图6所示。"])
    bad("无来源实测","不可写成已测试",["effects"],["实验结果表明效率提高三倍。"])
    bad("算式结果错误","与算式不符",["review","calculations"],[["长度","6*3","17","按单件长度进行计算。"]])
    bad("空白标号指向","实施段没有明示",["review","marks"],{"5":["盖板",[1]]})
    bad("摘要过长","超过 300",["abstract"],"甲"*301)
    fail("分母为零","分母不能为零",lambda:number("2/0"))
    q=deepcopy(c["claims"][1])
    q["parents"]=[1,2]
    q["requires"]=["hold"]
    q["body"]=["进一步地，"+q["body"][0]]
    bad("择一引用仅部分前提成立","并非在所有引用路径",["claims"],c["claims"]+[q])
    q["requires"]=["edge"]
    v=deepcopy(c);v["claims"].append(q)
    ok("多项引用共有前提",v)
    more=deepcopy(q);more["parents"]=[1,3]
    bad("多项从属再引多项从属","不能直接",["claims"],v["claims"]+[more])
    x=deepcopy(c)
    x["review"]["decisions"]["extra"]=["待核","上下膜材料有何区别？","不添加没有依据的材料。"]
    ok("单列未决问题",x)
    assert len(open_items(x))==1
    x["effects"]=["压合宽度为5至12毫米。"]
    notes=ok("复核无出处参数区间",x)
    assert any("5至12毫米" in t for t in notes),notes
    x=deepcopy(c)
    x["examples"].append("令 $z=\\left[f(x)\\right]$。")
    assert any("定界符" in t for t in ok("关注嵌套括号",x))
    with tempfile.TemporaryDirectory() as tmp:
        a,b=[Path(tmp)/s for s in ("A.txt","B.txt")]
        lines=source.read_text(encoding="utf-8").splitlines()
        a.write_text("\n".join(lines[:-1]),encoding="utf-8")
        b.write_text(lines[-1],encoding="utf-8")
        bundle=collection(a,[b])
        x=deepcopy(c);x["source_sha256"]=bundle["sha256"]
        for f in x["features"].values():f["at"]="D2.B1" if f["at"]=="B4" else "D1."+f["at"]
        ok("多文件追溯",x,bundle)
        fail("附件替换","交底文件发生变化",lambda:check(x,collection(b,[a])))
    print(json.dumps({"ok":good,"blocked":rejected,"count":len(good)+len(rejected)},ensure_ascii=False,indent=2))

if __name__=="__main__":
    run()
