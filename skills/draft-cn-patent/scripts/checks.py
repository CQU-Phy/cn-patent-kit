"""Syntactic checks and source anchors. No assessment of patentability."""
from collections import defaultdict
import re

from source import compact
from intake import locate


def ensure(ok, hint):
    if not ok:
        raise ValueError(hint)


def label(x, where):
    ensure(isinstance(x, str) and x.strip() and not re.search(r"[\x00-\x08\x0b-\x1f]", x),
           where + " 需要非空文字")
    return x


def array(xs, where):
    ensure(isinstance(xs, list) and xs, where + " 需要非空数组")
    return xs


def paragraphs(xs, where):
    return [label(x, where) for x in array(xs, where)]


def fields(obj, keys, where):
    ensure(isinstance(obj, dict), where + " 应是对象")
    extra = set(obj) - set(keys.split())
    ensure(not extra, f"{where} 存在未支持字段 {sorted(extra)}，请勿丢弃技术信息")


def evidence(feat, src, context):
    loc = label(feat["at"], context + ".at")
    quote = compact(label(feat["quote"], context + ".quote"))
    ensure(bool(locate(src,loc)), f"{context} 交底索引 {loc} 不存在")
    ensure(len(quote) >= 4 and quote in compact(locate(src,loc)),
           f"{context} 的原文锚点在 {loc} 中找不到或太短，应为连续原文")


def check(case, src):
    fields(case, "kind title abstract abstract_figure field background solution effects examples "
                 "features claims figures questions synthetic source_sha256 review", "案件")
    warnings = src["warnings"].copy()
    ensure(case.get("kind","发明") in ("发明","实用新型"), "仅支持中国发明或实用新型新申请正文")
    ensure("review" in case, "必须提供 review 与权项依据")
    if src.get("template_empty"):
        raise ValueError("交底书为空，请先填写技术事实")
    if case.get("source_sha256"):
        ensure(case["source_sha256"] == src["sha256"], "交底文件发生变化，请重新核对后更新版本。")
    title = label(case["title"], "title")
    abstract = label(case["abstract"], "abstract")
    ensure("\n" not in title + abstract and "$" not in title + abstract, "标题和摘要请用单段纯文本")
    if any(tok in "".join(src["blocks"].values()) for tok in ("虚构教学材料","虚构交底，","虚构案例，仅","虚构的工艺交底，仅演示")):
        ensure(case.get("synthetic"),"虚构教学交底必须设置 synthetic 为 true")
    ensure(len(abstract) <= 300, f"摘要按保守口径计 {len(abstract)} 字符，超过 300")
    if title.removeprefix("一种") not in abstract:
        warnings.append("核对摘要与发明名称的对应关系。")
    if len(title) > 25:
        warnings.append("名称较长，核对是否有可简化部分及适用要求。")
    ensure(isinstance(case.get("synthetic",False),bool), "synthetic 应为布尔值")
    if case.get("questions") != [] and "questions" in case:
        paragraphs(case["questions"], "questions")
    data = []
    for key in ("field", "background", "solution", "effects"):
        data.extend(paragraphs(case[key], key))
    examples = array(case["examples"], "examples")
    extexts = []
    for i, item in enumerate(examples,1):
        if isinstance(item, str):
            extexts.append(label(item, f"实施段 {i}"))
        else:
            if "equation" in item:
                fields(item,"equation number","公式")
                expr=label(item["equation"],"独行公式")
                ensure("$" not in expr and "\n" not in expr, "独行公式中不需要美元符号或换行")
                extexts.append(expr)
                continue
            fields(item, "table caption", f"实施表 {i}")
            cap = label(item["caption"], "表题")
            rows = array(item["table"], "表格")
            ensure(len(rows) >= 2 and 1 < len(rows[0]) <= 8, "表格需表头和内容，2 至 8 列")
            for row in rows:
                ensure(len(paragraphs(row,"单元格")) == len(rows[0]), "表格列数不一致")
            extexts.append(cap + " " + " ".join(x for row in rows for x in row))
    data.extend(extexts)
    features = case["features"]
    ensure(isinstance(features, dict) and bool(features), "请提供权项到交底和实施例的依据")
    for k, v in features.items():
        ensure(re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,30}", k), "特征代号请用简短英文和数字")
        fields(v, "term at quote support", k)
        evidence(v, src, k)
        term = compact(label(v["term"], k))
        ensure(len(term) >= 2, k + " 锚词请用有辨识度的技术用语")
        for pos in array(v["support"], k + ".support"):
            ensure(type(pos) is int and 1 <= pos <= len(extexts), f"{k} 实施段号越界")
            ensure(term in compact(extexts[pos-1]), f"{k} 的术语未见于实施段 {pos}")
    claims, uses, subjects, parents = [], defaultdict(list), [], []
    for n, q in enumerate(array(case["claims"], "claims"), 1):
        fields(q, "subject parents body features chart reason requires preamble", f"第 {n} 项")
        pp = q.get("parents", [])
        ensure(isinstance(pp, list) and all(type(p) is int and 0 < p < n for p in pp)
               and sorted(set(pp)) == pp, f"第 {n} 项只能按升序引用不重复的在前权项")
        body = list(paragraphs(q["body"], f"第 {n} 项 body"))
        joined = "".join(body)
        ensure(joined.count("。")==1 and joined.endswith("。"), f"第 {n} 项应为一句，并以一个句号结束")
        ensure("权利要求" not in joined and "其特征在于" not in joined,
               f"第 {n} 项前序和引文由程序生成，正文不要再写")
        if pp:
            subject = subjects[pp[0]-1]
            ensure(all(subjects[i-1] == subject for i in pp) and q.get("subject", subject)==subject,
                   f"第 {n} 项引用的主题名称不一致")
            if len(pp) > 1:
                ensure(all(len(parents[p-1]) <= 1 for p in pp), "多项从属权利要求不能直接以另一多项从属为基础")
                refs = "、".join(map(str,pp[:-1])) + "或" + str(pp[-1]) + "中任一项"
            else:
                refs = str(pp[0])
            prefix = f"根据权利要求{refs}所述的{subject}"
        else:
            subject = label(q["subject"], "独立项 subject")
            ensure(not subject.startswith("一种") and not re.search("[，。：；、\n]",subject),
                   "subject 只写主题名称，不加“一种”或其他限定句")
            prefix = "一种" + subject
            if q.get("preamble"):
                prefix += "，" + label(q["preamble"],"共同技术特征")
                ensure("。" not in prefix and "其特征在于" not in prefix,"独立项前序不重复特征引导词")
            if subject not in "".join(case["solution"]) + "".join(extexts):
                warnings.append(f"核对第 {n} 项主题与说明书用语。")
        body[0] = f"{n}、{prefix}，其特征在于，" + body[0]
        if pp:
            ensure(not q.get("preamble"),"从属项不能重写独立项前序")
        if "review" in case:
            ensure(q.get("chart") and all(isinstance(row,list) and len(row)==3 for row in q["chart"]),f"第 {n} 项缺少有效的 chart 三列对照")
        if q.get("chart"):
            inferred=list(dict.fromkeys(row[0] for row in q["chart"]))
            ensure("features" not in q or q["features"]==inferred,"chart 与 features 不一致，按 chart 顺序登记")
            q["features"]=inferred
        for k in paragraphs(q["features"], f"第 {n} 项 features"):
            ensure(k in features, f"第 {n} 项引用未知特征 {k}")
            ensure(q.get("chart") or compact(features[k]["term"]) in compact("".join(body)),
                   f"第 {n} 项没有直接写入 {k} 的锚词。只登记本项明写的特征。")
            uses[k].append(n)
        parents.append(pp)
        subjects.append(subject)
        claims.append(body)
        data.extend(body)
    figs = case.get("figures", [])
    ensure(isinstance(figs,list), "figures 应是数组")
    if case.get("kind")=="实用新型":
        ensure(figs,"实用新型须有说明书附图")
        ensure(all(not re.search("(?:方法|工艺|算法|流程|用途|存储介质|程序产品)$",x) for x in subjects),
               "实用新型须以产品形状、构造或其结合为主题，请复核申请类型")
        ensure(any(f.get("kind") in ("plate","png","schematic","graph") for f in figs),"实用新型须有反映产品结构的图")
        ensure("本发明" not in "".join(data)+abstract,"实用新型正文混入发明用语")
    af = case.get("abstract_figure")
    ensure((not figs and af is None) or (type(af) is int and 1<=af<=len(figs)), "摘要附图必须从说明书附图中选择")
    links = defaultdict(list)
    for num, fig in enumerate(figs,1):
        desc = label(fig["caption"], "图名")
        ensure(not re.match(r"^图\s*[0-9]",desc) and not desc.endswith("。"), "图名不带图号、是字前缀或句末标点")
        data.append(desc)
        ensure(re.search(rf"图\s*{num}(?!\d)"," ".join(extexts)),f"实施方式没有明确说明图{num}")
        for k in paragraphs(fig["features"], "图特征"):
            ensure(k in features, f"图{num} 使用未知特征 {k}")
            links[k].append(num)
    for k in features:
        ensure(uses[k] or links[k], f"{k} 未用于任何权项或附图")
    whole = "\n".join([title, abstract] + data)
    for x in re.findall(r"图\s*(\d+)", whole):
        ensure(1<=int(x)<=len(figs), f"正文引用不存在的图{x}")
    for s in [title,abstract]+data:
        ensure(not re.search(r"[\r\n\t]|〔证件号已隐去〕|〔电话已隐去〕|【(?:请|替换|粘贴)|请输入|请填写|填写区|待撰写|交底书中|如权利要求\d+所述|(?<!\d)\d{17}[\dXx](?!\d)",s),"正文含控制字符、个人信息、模板指引或不当引用")
        ensure(not re.search(r"待(?:补充|确认|完善|填写)|暂定参数|TODO|XXX|TBD|占位符|【填|如图X|此处插入|待核实",s,re.I),
               "正文含待填信息，请将问题移至独立核对记录")
        ensure(not re.search(r"国内首创|世界领先|全球首创|百分之百保证|保证授权|填补空白",s), "删去宣传或无依据的保证")
        ensure(s.count("$")%2==0 and "$$" not in s, "公式使用单个美元符号成对包围")
    raw="".join(src["blocks"].values())
    if any(re.search(r"\b(?:TODO|TBD)\b|待(?:核实|确认|补充)|尚未确定|图文矛盾",s,re.I) for s in src["blocks"].values()):
        ensure("gaps" in case["review"].get("decisions",{}),"交底有待核提示，请在 review.decisions.gaps 中说明问题及其处置")
    source = compact(raw)
    for x in set(re.findall(r"\d+(?:\.\d+)?\s*(?:[%％]|×(?!\s*\d)|[GMk]Hz|[μmun]s|[MG]B/s|dB)", whole)):
        if compact(x) not in source:
            warnings.append(f"量值 {x} 未直接命中交底原文，核对推导或删去。")
    if re.search(r"实测|测试结果|实验结果|仿真结果|经验证",whole):
        warnings.append("逐项核实实测、仿真、解析推导及示例的性质和依据。")
    nums=[x["number"] for x in examples if isinstance(x,dict) and "number" in x]
    ensure(all(type(i) is int for i in nums) and nums==list(range(1,len(nums)+1)),"独行公式号须连续")
    if "review" in case:
        from review import audit
        audit(case,src,extexts,warnings)
    return claims, uses, links, warnings
