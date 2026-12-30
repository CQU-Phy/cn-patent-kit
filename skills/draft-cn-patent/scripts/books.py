"""One ordered set of paragraphs for both editable Word and electronic XML."""
from collections import OrderedDict

NAMES={"100001":"权利要求书","100002":"说明书","100003":"说明书附图","100004":"说明书摘要"}
HEADS={"技术领域":"technical-field","背景技术":"background-art","发明内容":"disclosure",
       "实用新型内容":"disclosure","附图说明":"description-of-drawings","具体实施方式":"mode-for-invention"}


def sections(c):
    utility=c.get("kind")=="实用新型"
    yield "技术领域",c["field"]
    yield "背景技术",c["background"]
    yield ("实用新型内容" if utility else "发明内容"), [
        *c["solution"],("本实用新型具有以下有益效果。" if utility else "本发明具有以下有益效果。"),*c["effects"]]
    if c.get("figures"):
        yield "附图说明",[f"图{i}为{f['caption']}。" for i,f in enumerate(c["figures"],1)]
    yield "具体实施方式",c["examples"]


def books(c,claims):
    b=OrderedDict()
    b["100004"]=[("body",c["abstract"])]
    b["100001"]=[("claim" if i==0 else "body",s) for q in claims for i,s in enumerate(q)]
    items=b["100002"]=[("title",c["title"])]
    for head,seq in sections(c):
        items.append(("head",head))
        for v in seq:
            if isinstance(v,str):
                items.append(("body",v))
            elif "table" in v:
                items.extend([("caption",v["caption"]),("grid",v["table"])])
            else:
                items.append(("formula",v))
    if c.get("figures"):
        b["100003"]=[("figure",j) for j in range(1,len(c["figures"])+1)]
    return b
