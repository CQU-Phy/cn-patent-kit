"""Evidence, dependencies, quantitative boundaries and unresolved decisions. No legal scoring."""
import ast
from decimal import Decimal, localcontext, ROUND_HALF_UP
from difflib import SequenceMatcher
import re

from checks import array, ensure, fields, label
from intake import locate
from source import compact


def number(expr):
    """Decimal arithmetic limited to constants and four binary operations."""
    ensure(len(expr)<160 and re.fullmatch(r"[\d. ()+*/-]+",expr),"算式限十进制数字、括号和四则运算")
    tree=ast.parse(expr.strip(),mode="eval")
    ensure(len(list(ast.walk(tree)))<90,"算式过长，请分解核算")
    def walk(x):
        if isinstance(x,ast.Constant) and type(x.value) in (int,float):
            return Decimal(ast.get_source_segment(expr.strip(),x))
        if isinstance(x,ast.UnaryOp) and isinstance(x.op,(ast.UAdd,ast.USub)):
            return (-1 if isinstance(x.op,ast.USub) else 1)*walk(x.operand)
        ensure(isinstance(x,ast.BinOp),"非法算式")
        a,b=walk(x.left),walk(x.right)
        if isinstance(x.op,ast.Add): return a+b
        if isinstance(x.op,ast.Sub): return a-b
        if isinstance(x.op,ast.Mult): return a*b
        if isinstance(x.op,ast.Div) and b: return a/b
        raise ValueError("仅允许加减乘除，分母不能为零")
    with localcontext() as ctx:
        ctx.prec=36
        return walk(tree.body)


def usable(s,where,n=6):
    label(s,where)
    ensure(len(compact(s))>=n and not re.fullmatch(r"(已核对|已确认|无问题|待补充|符合要求|见原文)[。！ ]*",s),
           where+" 请具体说明依据和技术作用")
    return compact(s)


def test_claims(c,ex,warnings):
    inherited,steps,previous=[],[],[]
    for i,claim in enumerate(c["claims"],1):
        name=f"权利要求{i}"
        usable(claim["reason"],name+"的保留理由")
        parents=claim.get("parents",[])
        common=set.intersection(*(inherited[p-1] for p in parents)) if parents else set()
        needs=claim.get("requires",[])
        ensure(isinstance(needs,list) and all(isinstance(k,str) for k in needs),name+" 的 requires 必须是特征代号数组")
        needed=set(needs)
        if parents and not needed:
            warnings.append(name+" 未列需要继承的前提，逐条核对引用路径。")
        ensure(needed<=common,f"{name} 并非在所有引用路径都能继承 {sorted(needed-common)}")
        original=([claim["preamble"]] if claim.get("preamble") else [])+claim["body"]
        text=compact("".join(original))
        ensure(text not in previous,name+"与前项重复")
        previous.append(text)
        chart=array(claim["chart"],name+"对照表")
        spans=[]
        for row in chart:
            ensure(isinstance(row,list) and len(row)==3,name+" 每条依据写成 [代号,权项片段,实施段片段]")
            key,quoted,proof=row
            feat=c["features"][key]
            part=usable(quoted,name+"限定",4)
            detail=usable(proof,name+"实施依据",4)
            ensure(any(part in compact(s) for s in original),f"{name} 中找不到 {key} 对应的完整短句 {quoted}")
            ensure(any(detail in compact(ex[j-1]) for j in feat["support"]),
                   f"{name} 特征 {key} 引用的实施段缺少短句 {proof}")
            ensure(len(compact(feat["quote"]))>=6, f"{key} 交底原文应包含关系，不能只摘名词")
            if len(part)>60 and len(detail)<8:
                warnings.append(f"{name} 特征 {key} 的实施依据太短，检查是否把多个限定压在一个名词上。")
            spans.append(part)
        # A paragraph with operative content must have a traceable phrase.
        for s in original:
            if len(compact(s))<10 or re.fullmatch(r".{0,32}(步骤|部件|模块|组成|过程|操作|部分|单元|工序)[:：]",compact(s)):
                continue
            ensure(any(p in compact(s) for p in spans),f"{name} 存在没有对照的技术段落 {s[:28]}")
            for clause in re.split("；",s):
                if len(compact(clause))>=25 and not any(p in compact(clause) for p in spans):
                    warnings.append(f"{name} 分句需复核组合依据 “{clause[:22]}”。")
        if parents and not set(claim["features"])-common:
            warnings.append(name+"未登记区别于所继承内容的新特征，请核查附加限定。")
        inherited.append(common|set(claim["features"]))
        shared=set.intersection(*(steps[p-1] for p in parents)) if parents else set()
        ids=re.findall(r"(?:^|[；：])\s*([ＳS]\d+(?:\.\d+)*)[，、：. ]","；".join(original))
        ensure(len(set(ids))==len(ids),name+"步骤号重复")
        available=shared|set(ids)
        refs=set(re.findall(r"步骤\s*([ＳS]\d+(?:\.\d+)*)",text))
        ensure(refs<=available,f"{name} 没有可引用步骤 {refs-available}")
        steps.append(available)
        if not parents and re.search(r"\d+(?:\.\d+)?\s*(?:×\d|毫米|毫秒|℃|mm|MHz|GHz|%|％)",text):
            warnings.append(name+"含具体数值，核对删除该数值后技术问题是否仍然解决。")


def audit(c,src,ex,warnings):
    r=c["review"]
    fields(r,"problem mechanism scope decisions calculations drawing_roles variations marks","review")
    ensure(c.get("source_sha256")==src["sha256"],"需要匹配本版材料的 source_sha256")
    for key in ("problem","mechanism","scope"):
        usable(r[key],key,10)
    decisions=r["decisions"]
    ensure(isinstance(decisions,dict),"decisions 应为对象")
    omitted=set(src["topics"])-set(decisions)
    ensure(not omitted,"以下问题还没有处置记录 "+", ".join(sorted(omitted)))
    for k,row in decisions.items():
        ensure(isinstance(row,list) and len(row)==3 and row[0] in ("据实","限缩","待核","不适用"),
               f"{k} 应记录 [状态,事实或问题,对本文的影响及处理]")
        usable(row[1],k)
        usable(row[2],k)
    slots=r.get("drawing_roles",[])
    ensure(len(slots)==len(c.get("figures",[])) and len(set(slots))==len(slots),"逐图说明不同的技术用途，无图时留空")
    for j,s in enumerate(slots,1):
        usable(s,f"图{j}的作用")
    if src["illustrations"] and "drawings" in decisions:
        ids=set(re.findall(r"(?:D\d+\.)?I\d+"," ".join(decisions["drawings"][1:])))
        lost={d["id"] for d in src["illustrations"]}-ids
        if lost:
            warnings.append("请回看原图 "+", ".join(sorted(lost))+" 的技术标记及是否被采用。")
    for mark,entry in r.get("marks",{}).items():
        ensure(re.fullmatch(r"[0-9]+[a-zA-Z]?",mark), "标号应为数字或数字附字母")
        ensure(isinstance(entry,list) and len(entry)==2, "附图标记须含名称和图号列表")
        noun,seq=entry
        label(noun,mark+"的部件名称")
        ensure(any(re.search(re.escape(compact(noun))+r"[（(]?"+mark+r"(?![0-9a-zA-Z])",compact(x)) or
                   mark+"、"+compact(noun) in compact(x) for x in ex),f"实施段没有明示 {noun}{mark}")
        for j in array(seq,"标号对应图号"):
            ensure(type(j) is int and 1<=j<=len(c.get("figures",[])),mark+" 对应图号无效")
            fig=c["figures"][j-1]
            if fig.get("kind")=="plate":
                words=" ".join(str(a[3] if a[0]=="text" else a[5]) for a in fig["items"] if a[0] in ("text","box"))
                ensure(re.search(r"(?<![0-9a-zA-Z])"+mark+r"(?![0-9a-zA-Z])",words),f"图{j}中未找到标号 {mark}")
            else:
                warnings.append(f"原图或自动布局的图{j}中人工核对标记 {mark} {noun}。")
    if r.get("marks"):
        for j,fig in enumerate(c.get("figures",[]),1):
            if fig.get("kind")!="plate":continue
            numbers={str(x[3]) for x in fig["items"] if x[0]=="text" and re.fullmatch(r"[0-9]+[a-zA-Z]?",str(x[3]))}
            known={mark for mark,(_,seq) in r["marks"].items() if j in seq}
            if numbers-known:warnings.append(f"图{j}中未登记的数字标记 {sorted(numbers-known)}，区分标号和量值。")
    for k,v in c["features"].items():
        longrow=len(locate(src,v["at"]))>900
        if longrow and v["at"] in src["blocks"]:
            warnings.append(k+" 使用长段索引，可选用段内编号缩小复核范围。")
    test_claims(c,ex,warnings)
    contents="\n".join([c["abstract"],*c["field"],*c["background"],*c["solution"],*c["effects"],
                        *ex,*[s for q in c["claims"] for s in q["body"]]])
    for e in r.get("calculations",[]):
        ensure(isinstance(e,list) and len(e)==4,"核算项应为 [项目,算式,数值字符串,统计边界]")
        what,expr,result,bound=e
        usable(bound,what)
        ensure(isinstance(result,str) and re.fullmatch(r"-?\d+(\.\d+)?",result),what+" 核算数值应为十进制字符串")
        expected=Decimal(result)
        value=number(expr)
        correct=(value.quantize(expected,rounding=ROUND_HALF_UP)==expected if "." in result else value==expected)
        ensure(correct,what+" 的结果与算式不符")
        ensure(re.search(r"(?<![\d.])"+re.escape(result)+r"(?![\d.])",contents),what+" 的数值未见于正文")
    # Flag claims of success. An absent source cannot be cured by a review note.
    full=compact("".join(src["blocks"].values()))
    units=r"毫米|厘米|千克|毫秒|微秒|纳秒|分钟|小时|摄氏度|质量份|重量份|体积份|mm|cm|nm|μm|kg|mg|MHz|GHz|kHz|Hz|℃|°C|MPa|kPa|mL|ms|dB|[%％]"
    physical=r"(?<![0-9.])([0-9]+(?:\.[0-9]+)?(?:[～~至–-][0-9]+(?:\.[0-9]+)?)?)(?:"+units+r")(?![a-zA-Z])"
    for value in sorted({m.group(0) for m in re.finditer(physical,compact(contents))}):
        if value not in full:
            warnings.append("数值或区间 "+value+" 未直接见于原文，核实单位及推导，不可由单点自行外推。")
    for s in re.split(r"[。！\n]",contents):
        if re.search(r"(?:经|通过)?(?:实验|实测|试验|仿真|测试)(?:数据|结果)?(?:显示|表明|证明|达到|证实|可知)",s):
            evidence_sentences=[part for part in re.split(r"[。！；\n]",full) if re.search(r"测试|实验|试验|仿真|实测",part)
                                and not re.search(r"(?:无|没有|未|待|拟|缺少|尚需|计划)(?:再|开展|做|进行|提供|经|对比|任何|给出|相关|实际|通过|做过|经过)*(?:测试|试验|实验|实测|仿真)|(?:测试|试验|实验|实测|仿真)(?:数据|结果|记录)?(?:未|缺失|待)",part)]
            ensure(evidence_sentences,
                   "原材料未提供相应验证，不可写成已测试结论")
            warnings.append("逐字对照证据，确认指标、对象、环境和数值同源。")
    if re.search(r"\\(?:bigg?[lr]?|Bigg?[lr]?|left|right)\b|[\[\(][^$\n]{0,40}[\[\(][^$\n]{0,25}[\)\]][^$\n]{0,40}[\)\]]",contents):
        warnings.append("存在多层或变高定界符。放大核对 Word 与预览中的左右括号、上下标和嵌套范围。")
    for s in c["solution"]:
        if len(compact(s))>55 and any(SequenceMatcher(None,compact(s),compact(t)).ratio()>.93 for t in ex if len(t)>45):
            warnings.append("实施例与发明内容高度重复，补充实际动作和输入输出 "+s[:15])
    if re.search(r"(?<![\d.])\d+(\.\d+)?\s*倍",contents) and not r.get("calculations"):
        warnings.append("存在倍数，分别列出分子、分母、单位和验证方式。")
    for p in [m.group(0) for m in re.finditer(r"(?<!\d)\d{17}[\dXx](?!\d)|(?<!\d)1[3-9]\d{9}(?!\d)",contents)]:
        warnings.append("技术正文有疑似个人编号或长数字，检查是否必要。")
    if "variations" in r:
        for sentence in r["variations"]:
            usable(sentence,"边界复核")
    return r


def open_items(c):
    return [a+" "+b for status,a,b in c.get("review",{}).get("decisions",{}).values()
            if status=="待核"] + c.get("questions",[])


def review_text(c):
    if not c.get("review"):
        return "\n\n仅完成旧版结构排版，未执行逐项对照。\n"
    def escape(s):
        return str(s).replace("|","／").replace("\n"," ").replace("<","〈").replace(">","〉")
    r=c["review"]
    lines=["","## 保护方案与边界","",r["problem"],"",r["mechanism"],"",r["scope"],"",
           "## 原文、权项限定与实施依据","","|权项|限定片段|交底位置|原文摘录|实施段|实施摘录|",
           "|---|---|---|---|---|---|"]
    for n,q in enumerate(c["claims"],1):
        for key,claim,detail in q["chart"]:
            f=c["features"][key]
            lines.append("|"+"|".join(escape(s) for s in [n,claim,f["at"],f["quote"],",".join(map(str,f["support"])),detail])+"|")
    if r.get("marks"):
        lines.extend(["","## 附图标记",""])
        lines.extend(f"- {tag}　{a}　见图"+ "、".join(map(str,ids)) for tag,(a,ids) in r["marks"].items())
    lines.extend(["","## 各项保留理由",""])
    lines.extend(f"- 第{i}项　{q['reason']}" for i,q in enumerate(c["claims"],1))
    lines.extend(["","## 技术分歧与核算",""])
    lines.extend(f"- {k}　{status}。{a} {b}" for k,(status,a,b) in r["decisions"].items())
    lines.extend(f"- {a}　{b} = {d}。{e}" for a,b,d,e in r.get("calculations",[]))
    lines.extend(f"- {s}" for s in r.get("variations",[]))
    return "\n".join(lines)+"\n"
