"""品牌资料：加载、保存与轻量检索。

品牌资料放在 data/brand_kit/ 下，三个纯文本文件：
- brand_voice.md   品牌语气手册（Markdown，按标题分节）
- product_info.md  产品事实（Markdown，按标题分节）
- banned_words.txt 品牌禁用词，一行一个，# 开头为注释

检索不依赖向量库：按标题把资料切成小节，用关键词重合度挑选与当前 Brief
最相关的小节注入提示词。资料很少时等于全部注入，资料多了也能控制长度。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent / "data" / "brand_kit"
VOICE_FILE = "brand_voice.md"
PRODUCT_FILE = "product_info.md"
BANNED_FILE = "banned_words.txt"

_HEADING = re.compile(r"^#{1,4}\s+(.+?)\s*$", re.M)
_QUOTED = re.compile(r"[“\"「『]([^”\"」』]{1,16})[”\"」』]")
_ASCII_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+_-]{1,}")


def split_sections(text: str) -> list[dict]:
    """按 Markdown 标题把文本切成小节；没有标题时整篇作为一节。"""
    matches = list(_HEADING.finditer(text))
    sections: list[dict] = []
    if not matches:
        body = text.strip()
        return [{"title": "", "text": body}] if body else []
    head = text[: matches[0].start()].strip()
    if head:
        sections.append({"title": "", "text": head})
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections.append({"title": match.group(1).strip(), "text": text[match.end():end].strip()})
    return [section for section in sections if section["text"]]


def _terms(text: str) -> set[str]:
    """中文取相邻两字，英文和数字取整词，用于粗粒度的重合度打分。"""
    result = set(_ASCII_WORD.findall(text.lower()))
    cjk = re.findall(r"[\u4e00-\u9fff]+", text)
    for run in cjk:
        for index in range(len(run) - 1):
            result.add(run[index:index + 2])
        if len(run) == 1:
            result.add(run)
    return result


def banned_from_voice(voice: str) -> list[str]:
    """从语气手册里“禁止 / 不得 / 不要”那几行提取引号内的词。"""
    terms: list[str] = []
    for line in voice.splitlines():
        if not re.search(r"禁止|不得|不要|不能", line):
            continue
        for quoted in _QUOTED.findall(line):
            if quoted not in terms:
                terms.append(quoted)
    return terms


def parse_banned_file(text: str) -> list[str]:
    terms: list[str] = []
    for line in text.splitlines():
        term = line.split("#", 1)[0].strip()
        if term and term not in terms:
            terms.append(term)
    return terms


@dataclass
class BrandKit:
    voice: str
    product: str
    banned: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, root: Path = DEFAULT_ROOT) -> "BrandKit":
        root = Path(root)

        def read(name: str) -> str:
            path = root / name
            return path.read_text(encoding="utf-8-sig") if path.exists() else ""

        return cls(
            voice=read(VOICE_FILE),
            product=read(PRODUCT_FILE),
            banned=parse_banned_file(read(BANNED_FILE)),
        )

    def save(self, root: Path = DEFAULT_ROOT) -> None:
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        (root / VOICE_FILE).write_text(self.voice, encoding="utf-8", newline="\n")
        (root / PRODUCT_FILE).write_text(self.product, encoding="utf-8", newline="\n")
        header = "# 品牌禁用词：一行一个，# 开头为注释。写在这里的词出现在稿件里会被标为问题。\n"
        (root / BANNED_FILE).write_text(header + "\n".join(self.banned) + ("\n" if self.banned else ""), encoding="utf-8", newline="\n")

    @property
    def sections(self) -> list[dict]:
        tagged = []
        for source, text in (("brand_voice", self.voice), ("product_info", self.product)):
            for section in split_sections(text):
                tagged.append({**section, "source": source})
        return tagged

    def banned_terms(self) -> list[str]:
        """禁用词 = banned_words.txt + 语气手册里引号标注的禁用表达。"""
        terms = list(self.banned)
        for term in banned_from_voice(self.voice):
            if term not in terms:
                terms.append(term)
        return terms

    def retrieve(self, query: str, top_k: int = 6) -> list[dict]:
        """按与 query 的关键词重合度排序，返回最相关的 top_k 个小节（保持原顺序优先）。"""
        sections = self.sections
        if len(sections) <= top_k:
            return sections
        query_terms = _terms(query)
        scored = []
        for order, section in enumerate(sections):
            overlap = len(query_terms & _terms(section["title"] + "\n" + section["text"]))
            scored.append((-overlap, order, section))
        return [section for _, _, section in sorted(scored)[:top_k]]

    def summary(self) -> dict:
        return {
            "voice_chars": len(self.voice),
            "product_chars": len(self.product),
            "sections": len(self.sections),
            "banned": self.banned_terms(),
        }
