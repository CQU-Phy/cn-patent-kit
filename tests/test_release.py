"""Real round trips and negative controls. Only synthetic dossiers in temporary directories."""
import sys
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
from unittest.mock import patch
from zipfile import ZipFile
from docx import Document
from lxml import etree as ET
from PIL import Image

BASE=Path(__file__).resolve().parents[1]
S=BASE/"skills"/"draft-cn-patent"
sys.path.insert(0,str(S/"scripts"))
from patent import compile_case,intake
from checks import check
from source import index
from electronic import verify,package
from figures import render
import standard

EX=BASE/"examples"
M=EX/"conveyor.json"
DOC=EX/"虚构示例_已填交底书.docx"
U=EX/"cable-holder.json"
UT=EX/"cable-holder.txt"
NO=S/"assets/example.json"
TXT=S/"assets/disclosure.txt"


def data(f):
    return json.loads(f.read_text(encoding="utf8"))


class Tests(TestCase):
    def setUp(self):
        t=TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t=Path(t.name)
        self.out=self.t/"交付"
    def build(self,c=U,s=UT):
        return compile_case(c,s,self.out,preview=False)
    def test_template_empty(self):
        for f in (BASE/"templates/专利技术交底书.docx",S/"assets/intake.md"):
            with self.assertRaisesRegex(ValueError,"空白"):
                index(f)
    def test_markdown_continuation(self):
        f=self.t/"交底.md"
        template=(S/"assets/intake.md").read_text("utf8")
        f.write_text(template.replace("B02：","B02：读取速度。\n对照门限。").replace("D01：","D01：图1 连接图"),encoding="utf8")
        src=index(f)
        self.assertEqual(src["form"],{"B02":["B1"],"D01":["B2"]})
        self.assertEqual(src["segments"]["B1.2"],"对照门限。")
    def test_synthetic_guard(self):
        for f,p in ((NO,TXT),(M,DOC),(U,UT)):
            c=data(f); c.pop("synthetic",None)
            with self.assertRaisesRegex(ValueError,"虚构教学"):
                check(c,index(p))
    def test_swapped_diagrams(self):
        f=self.out/self.build(M,DOC)["archive"]
        with ZipFile(f) as z:
            files={p:z.read(p) for p in z.namelist()}
        k,l=sorted(p for p in files if p.startswith("100003/") and p.endswith(".jpg"))
        files[k],files[l]=files[l],files[k]
        p=self.t/"调换图件.zip";package(p,files)
        with self.assertRaisesRegex(ValueError,"图像不一致"):
            verify(p,word=self.out/"Word分册")
    def test_private_form_excluded(self):
        c=data(U);c["info"]={"申请人":"测试"}
        with self.assertRaisesRegex(ValueError,"未支持字段"):
            check(c,index(UT))
    def test_actual_fill(self):
        d=Document(BASE/"templates/专利技术交底书.docx")
        d.tables[0].cell(0,1).text="【填写】测试用装置"
        d.tables[1].cell(1,1).text="沿导轨移动滑块"
        f=self.t/"测试.docx";d.save(f)
        src=index(f)
        self.assertEqual(list(src["blocks"].values()),["测试用装置","沿导轨移动滑块"])
        self.assertEqual(src["form"],{"A01":["B1"],"B02":["B2"]})
    def test_form_media(self):
        out=self.t/"项目.json"
        intake(DOC,[],out)
        src=data(out)
        self.assertEqual(len(src["illustrations"]),2)
        self.assertEqual(src["form"]["D02"],[a["near"] for a in src["illustrations"]])
        for item in src["illustrations"]:
            with Image.open(self.t/item["image"]) as img:
                self.assertTrue(img.width>1000)
    def test_conveyor(self):
        r=self.build(M,DOC)
        self.assertEqual((r["figures"],r["equations"],r["claims"]),(2,4,6))
        self.assertTrue(r["archive"],r)
        self.assertTrue(r["verification"]["word_match"])
        self.assertTrue(r["verification"]["DTD"],"先运行 standard")
        with ZipFile(self.out/r["archive"]) as z:
            self.assertEqual(len(z.namelist()),10)
            text=z.read("100002/100002.xml")
            xml=ET.fromstring(text)
            self.assertEqual(len(xml.findall(".//entry")),30)
            self.assertEqual(len(xml.findall(".//img")),4)
            self.assertNotIn(b"\\frac",text)
            self.assertNotIn("虚构".encode(),text)
            self.assertTrue(all(n.split("/")[0] in {"100001","100002","100003","100004"} for n in z.namelist()))
        d=Document(self.out/"申请正文合订稿.docx")
        self.assertEqual(len(d.sections),5)
        self.assertEqual(len(d.element.xpath(".//m:oMath")),4)
    def test_utility(self):
        self.assertNotIn("shape",index(UT)["topics"])
        self.assertNotIn("order",index(UT)["topics"])
        out=self.build()
        self.assertTrue(out["verification"]["DTD"])
        self.assertEqual(out["figures"],1)
        self.assertNotIn("登录",(self.out/"先读我_申请核对.md").read_text("utf8"))
        with ZipFile(self.out/out["archive"]) as z:
            d=z.read("100002/100002.xml").decode("utf8")
            self.assertIn("实用新型内容",d)
            self.assertNotIn("本发明",d)
    def test_utility_missing_drawing(self):
        c=data(U);c["figures"]=[]
        with self.assertRaisesRegex(ValueError,"实用新型须有"):
            check(c,index(UT))
    def test_wrong_category(self):
        c=data(NO);c["kind"]="外观设计"
        with self.assertRaisesRegex(ValueError,"仅支持"):
            check(c,index(TXT))
    def test_no_diagrams(self):
        r=self.build(NO,TXT)
        self.assertEqual(len(r["verification"]["books"]),3)
        with ZipFile(self.out/r["archive"]) as z:
            self.assertFalse(any(n.startswith("100003") for n in z.namelist()))
        with self.assertRaisesRegex(ValueError,"已存在"):
            self.build(NO,TXT)
    def test_unresolved(self):
        c=data(U);c["questions"]=["卡槽位置需核对。"]
        f=self.t/"draft.json";f.write_text(json.dumps(c),encoding="utf8")
        result=self.build(f)
        self.assertIsNone(result["archive"])
        self.assertTrue((self.out/"内部核对/发明人核对单.docx").exists())
        self.assertFalse(list(self.out.glob("*.zip")))
        d=Document(self.out/"申请正文合订稿.docx")
        self.assertNotIn("卡槽位置需核对","".join(p.text for p in d.paragraphs))
    def test_reject_missing_or_extra(self):
        f=self.out/self.build()["archive"]
        with ZipFile(f) as z:
            files={p:z.read(p) for p in z.namelist()}
        for i,bad in enumerate([{k:v for k,v in files.items() if not k.endswith(".jpg")},
                                {**files,"../file.xml":b"not allowed"},
                                {**files,"100001/1.jpg":b"unreferenced"}]):
            p=self.t/f"bad{i}.zip";package(p,bad)
            with self.assertRaises(ValueError):
                verify(p)
    def test_word_drift(self):
        f=self.out/self.build()["archive"]
        split=self.out/"Word分册"
        p=split/"100004_说明书摘要.docx"
        d=Document(p);d.add_paragraph("额外段落");d.save(p)
        with self.assertRaisesRegex(ValueError,"文字或对象"):
            verify(f,word=split)
    def test_offline_without_dtd(self):
        with patch.object(standard,"CACHE",self.t/"missing"):
            r=self.build(NO,TXT)
            self.assertFalse(r["verification"]["DTD"])
    def test_changed_dtd(self):
        with patch.object(standard,"CACHE",self.t):
            for name in standard.PIN:
                (self.t/name).write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError,"DTD 有变化"):
                standard.load()
    def test_three_drawing_models(self):
        for n,f in enumerate([
            {"kind":"chain","steps":["采集","计算","执行"]},
            {"kind":"timing","ticks":["甲","乙"],"tracks":[["采样","0","1"],["状态","等待","处理"]]},
            {"kind":"schematic","canvas":[560,120],"boxes":[["a","输入",30,30,160,60],["b","输出",370,30,160,60]],
             "routes":[["a","b",[[190,60],[370,60]]]]}],1):
            path,_=render(f,n,self.t,self.t,[])
            with Image.open(path) as img:
                self.assertGreater(img.width,1000)
                self.assertLess(img.convert("L").getextrema()[0],60)
    def test_no_path_escape(self):
        sub=self.t/"sub";sub.mkdir()
        (self.t/"image.png").write_bytes(b"ignored")
        with self.assertRaisesRegex(ValueError,"同目录"):
            render({"kind":"png","file":"../image.png"},1,self.t,sub,[])


if __name__=="__main__":
    main(verbosity=2)
