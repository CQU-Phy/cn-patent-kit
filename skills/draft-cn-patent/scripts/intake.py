"""Index nonempty paragraphs inside table rows and flag issues for a human reader."""
import re
from pathlib import Path

# These are reading prompts. The cues never choose claim types or invent answers.
TOPICS = {
    "gaps": (r"\b(?:TODO|TBD)\b|待(?:核实|确认|补充)|尚未确定|图文矛盾",
             "未确认的信息是否影响必要关系？据原件消除歧义或在内部核对单列明。"),
    "structure": (r"安装|装配|铰接|滑槽|限位|转轴|连杆|壳体|导轨|卡接|固定连接|抵接",
                  "装配基准、相对位置、约束方向以及动作前后的配合关系能否从文字或图中分别确定？"),
    "order": (r"更新|清零|触发|复位|写回|锁存|同时发生|切换|解除复位|解除锁存|累加|反馈|优先级",
              "何时读旧值，何时形成新值，首轮、并发和终止条件如何处理？"),
    "shape": (r"维度|(?:数据|信号|采样|输入|输出|多)通道|通道数|索引|向量|矩阵|分区|分组|区域划分|采样点|序列长度|离散变换",
              "索引、方向、长度、分组边界和输入输出维度能否逐一对应？"),
    "decision": (r"阈值|判决|判定|归一化|打分|评分|置信度|概率|权重|优先级|排序|映射函数",
                 "决定输出的运算、比较边界、参与对象和参数来源是否给出？"),
    "model": (r"训练|神经网络|注意力|机器学习|可学习|深度学习|推理模型",
              "保护主题涉及训练、网络结构还是具体应用？必要的输入、输出、连接及训练条件交代到哪一步？"),
    "recipe": (r"份数|重量份|(?<!分)配比|质量分数|体积分数|干燥|固化|成型|压制|涂布|熔融|保温|升温|热压|覆膜|淬火|浇注|退火|烧结",
               "配比的计量基准、组分关系、工艺先后和必要条件是否清楚？单点能否支持目标区间？"),
    "data": (r"准确率|性能提升|试验|实验结果|测试结果|实测|仿真|对照|倍|[%％]|显著|大幅",
             "哪些效果由结构直接产生，哪些只是推算，哪些有实测或对照的原始依据？"),
    "variants": (r"优选|可选|替换|替代|另一种方式|或者|分别采用|也可",
                 "哪些选择是可互换的实施方式，哪些有依赖关系或不能共同出现？")
}


def mask(s):
    s=re.sub(r"((?:手机|电话|联系方式|联系电话|联系号码)[号码]*[：: ｜\t]*)1[3-9][0-9]{9}(?![0-9])",r"\1〔电话已隐去〕",s)
    return re.sub(r"(?<![0-9])\d{17}[\dXx](?![0-9])","〔证件号已隐去〕",s)


def inspect_source(path,blocks):
    snippets, drawings={},[]
    if path.suffix.lower()==".docx":
        from docx import Document
        from docx.oxml.ns import qn
        doc=Document(path)
        part=doc.part
        body=doc.element.body
        n=0
        for item in body:
            nodes=(item.findall(qn("w:tr")) if item.tag==qn("w:tbl") else
                   [item] if item.tag in (qn("w:p"),qn("w:sdt")) else [])
            for node in nodes:
                ps=[]
                for p in node.iter(qn("w:p")):
                    s="".join(x.text or "" for x in p.iter() if x.tag in (qn("w:t"),qn("m:t"))).strip()
                    if s:
                        ps.append(mask(s))
                # Mirror source.docx_blocks precisely, even where a cell has no text.
                has_text=bool(ps) or bool(list(node.iter(qn("w:object")))) or len(node.findall(qn("w:tc")))>1
                if has_text:
                    n+=1
                base="B"+str(n)
                if len(ps)>1:
                    for j,para in enumerate(ps,1):
                        if re.sub(r"\s+","",para) in re.sub(r"\s+","",blocks.get(base,"")):
                            snippets[f"{base}.{j}"]=para
                for child in node.iter():
                    if child.tag not in (qn("a:blip"),"{urn:schemas-microsoft-com:vml}imagedata"):
                        continue
                    rid=child.get(qn("r:embed")) or child.get(qn("r:id"))
                    if rid and rid in part.rels and not part.rels[rid].is_external:
                        res=part.rels[rid].target_part
                        if res.content_type.startswith("image/"):
                            drawings.append({"id":"I"+str(len(drawings)+1),"near":base if n else "开头",
                                             "part":str(res.partname).lstrip("/")})
    for pos,t in blocks.items():
        if len(t)>450 and not any(a.startswith(pos+".") for a in snippets):
            for j,part in enumerate(re.split(r"(?<=[。！？])\s*|\n+",t),1):
                if part.strip():
                    snippets[f"{pos}.{j}"]=part.strip()
    corpus="\n".join(blocks.values())
    topics={k:prompt for k,(pattern,prompt) in TOPICS.items() if re.search(pattern,corpus)}
    if drawings:
        topics["drawings"]="已逐幅查看原始图件吗？哪些连接、顺序或标记只有附图给出，哪些与正文不一致？"
    return {"segments":snippets,"illustrations":drawings,"topics":topics}


def locate(src,key):
    return src["blocks"].get(key,src.get("segments",{}).get(key,""))
