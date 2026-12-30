"""Load the pinned public CNIPA DTD and its OASIS table dependency. No dossier data leaves this machine."""
import hashlib
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
from lxml import etree as ET
from checks import ensure

URL = "https://resources.cponline.cnipa.gov.cn/resources/zlywbl_user/2024/01/17/14/zip/13b3a2216758ffa70ab2b249c9a46995.zip"
SUM = "feaccdfbd6c927593b2d3367439cc425f383e5303e99258ebeebfd54fe2696fd"
PIN = {
    "cn-application-body-20080416.dtd": "0ebab47a286aae46fdb6a9783ce9fd2a2dbaa6dd9fc7e857fab461918b9985d6",
    "soextblx.dtd": "68caa8ae83b2b5a7e78ef36c0678f075bf268fed52b875557f44340b3da44330",
}
CACHE = Path.home()/".cache"/"draft-cn-patent"/"20240120"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(archive=None):
    if archive:
        data=Path(archive).read_bytes()
    else:
        with urlopen(URL,timeout=25) as r:
            data=r.read(8*1024*1024)
    ensure(sha(data)==SUM,"标准包版本或校验值不符。请核对官方 20240120 全量包。")
    with ZipFile(BytesIO(data)) as z:
        for name,expect in PIN.items():
            raw=z.read(next(n for n in z.namelist() if n.endswith("/DTD/"+name)))
            ensure(sha(raw)==expect,"DTD 摘要不符")
            if name.startswith("cn-"):
                for code in range(100001,100005):
                    suffix=f"/XSD/{code}/1.0/{code}.dtd"
                    ensure(z.read(next(n for n in z.namelist() if n.endswith(suffix)))==raw,
                           f"{code} DTD 不同，须人工核对")
            CACHE.mkdir(exist_ok=True,parents=True)
            (CACHE/name).write_bytes(raw)
    load()
    return {"standard":"20240120","codes":[100001,100002,100003,100004],"status":"已校验并缓存两份 DTD"}


def load():
    paths=[CACHE/n for n in PIN]
    if not all(p.is_file() for p in paths):
        return None
    for p in paths:
        ensure(sha(p.read_bytes())==PIN[p.name], "本地 DTD 有变化，请重新运行 standard")
    # Resolve the sole external table entity to verified bytes even under non-ASCII home paths.
    primary=paths[0].read_bytes()
    ensure(primary.count(b"%calstblx;")==1,"无法定位表格定义")
    dtd=ET.DTD(BytesIO(primary.replace(b"%calstblx;",paths[1].read_bytes())))
    ensure({"table","entry","cn-application-body"} <= {e.name for e in dtd.iterelements()}, "DTD 解析不完整")
    return dtd
