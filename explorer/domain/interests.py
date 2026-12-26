"""Explainable interest matching. No tokens in this vocabulary are hard filters on the catalog."""

from __future__ import annotations

import re

from pydantic import Field

from .model import Record, Section, normalized
from .reviews import Focus

# (what a student might say, evidence in titles/codes or course descriptions)
TOPICS = {
    "哲学": (
        "哲学 逻辑 思辨 哲思 哲人 伦理 思辩",
        "哲学 哲思 思辨 思辩 阳明 朱子 诸子 宗教 逻辑 伦理 美学 西方精神 PHIL",
    ),
    "美术": (
        "美术 绘画 画画 艺术 美学 视觉 造型 水彩 油画 画展 看画 读画",
        "美术 绘画 美学 造型 油画 水彩 国画 中国画 雕塑 素描 摄影 版画 篆刻 书法 陶艺 陶瓷 视觉艺术 艺术史 艺术理论 造型艺术 文物鉴赏",
    ),
    "演讲沟通": (
        "utjs 演讲 表达 沟通 辩论 演说 口才 说话",
        "utjs 演讲 沟通 演说 表达 口语 辩论 修辞",
    ),
    "语言": (
        "语言 外语 小语种 口语 翻译 语种",
        "日语 英语 俄语 德语 法语 西班牙语 意大利语 梵语 阿拉伯语 韩语 朝鲜语 拉丁语 语言 翻译 跨文化 语音",
    ),
    "文学": (
        "文学 小说 写作 诗 古文 阅读 名著",
        "文学 诗歌 名著 诗词 小说 诗人 散文 修辞 写作 戏剧 文艺 文选 经典导读 古典诗 古代汉语 红楼梦",
    ),
    "工程实践": (
        "工程 动手 实践 实操 实做 创客 制作 手作 造东西 做东西 实物 做点东西 机器人",
        "机器人 PCB 打印 实训 设计与制造 无人机 航拍 ROS 硬件 创客 创意设计 协作机器人 电路 工程实践 工程训练 轮式 智能制造 机械加工 造车 控制实践 实物制作 造型制作 项目制 实验探索 原型 程序开发与实践 GPU设计 Simulink 具身智能 脑机接口器件",
    ),
    "音乐": (
        "音乐 乐器 唱歌 声乐 演奏",
        "乐理 音乐 演奏 歌唱 合唱 钢琴 民歌 作曲 声乐 写歌 非洲鼓",
    ),
    "历史": ("历史 人文 考古 文明史", "历史 文化史 考古 文明 古代 近代 博物馆 历史学"),
    "电影": ("电影 影视 看片", "电影 影视 导演 影像艺术 纪录片"),
    "心理": ("心理 情绪 人际关系 心灵", "心理 情绪 认知 人际 创造力"),
    "数理": ("数理 数学 物理", "数学 数理 物理 力学 量子 代数 拓扑 统计 概率"),
    "生命科学": ("生物 生命科学 医学", "生物 生命 医学 微生物 药物 药学 基因 细菌 健康 遗传"),
    "计算机": (
        "计算机 编程 人工智能 代码 软件",
        "人工智能 编程 计算机 算法 数据科学 GPU 程序开发 软件 机器学习 数据库 具身智能",
    ),
    "商业经济": (
        "商科 商业 经济 金融 管理 投资",
        "管理学 经济学 经营 商业 投资 金融 证券 公司治理 消费者",
    ),
    "运动": ("体育 运动 健身 舞蹈", "体育 篮球 排球 游泳 健身 瑜伽 户外 运动 舞蹈"),
}
PRACTICAL = re.compile(
    "动手|制作|实践|制造|实训|实验|实战|实操|工坊|原型|调试|搭建|设计与|组装|操作|项目|航拍"
)
NEGATIVE = re.compile(r"不想|不要|不喜欢|排除|避开|不考虑|不感兴趣|讨厌")
FILLER = re.compile(
    r"想学点?|想要|想了解|想练习?|想上|希望|比较|偏爱|喜欢|对|感兴趣|相关|课程|入门|一点|一些|这学期|最好|类的|类课|的课|关于|有关"
)
METRIC = re.compile(
    "给分|水课|作业|点名|评分|考试|无所谓|讲得|讲课|老师|轻松|干货|学到|收获|教学|质量|真东西|有趣|有意思"
)


class Preferences(Record):
    text: str = Field(default="", max_length=1200)
    focus: Focus = "learning"
    include: list[str] = Field(default_factory=list, max_length=60)
    exclude: list[str] = Field(default_factory=list, max_length=60)
    expanded: list[str] = Field(default_factory=list, max_length=40)


def parse_interests(
    text: str, focus: Focus = "learning", expanded: list[str] | None = None
) -> Preferences:
    include = []
    exclude = []
    for part in re.split(r"[，。；、,;!！\n]|以及|还有|或者|但[是]?|和|与", text):
        part = part.strip()
        if not part:
            continue
        target = exclude if NEGATIVE.search(part) else include
        compact = FILLER.sub("", NEGATIVE.sub("", part)).strip(" 课和的我一门等")
        # Avoid excluding an entire discipline when someone rejects one subtopic.
        if target is exclude and compact and compact not in TOPICS:
            target.append(compact)
            continue
        if compact in ("微观经济", "宏观经济", "水彩", "油画", "机器人", "围棋", "书法"):
            target.append(compact)
            continue
        matched = False
        for topic, (synonyms, _) in TOPICS.items():
            if any(word.lower() in part.lower() for word in synonyms.split()):
                target.append(topic)
                matched = True
        if not matched and 2 <= len(compact) <= 25 and not METRIC.search(compact):
            target.append(compact)
    exclude = list(dict.fromkeys(exclude))[:60]
    return Preferences(
        text=text,
        focus=focus,
        include=[i for i in dict.fromkeys(include) if i not in exclude][:60],
        exclude=exclude,
        expanded=list(dict.fromkeys(expanded or []))[:40],
    )


def matches(section: Section, prefs: Preferences) -> list[str]:
    title = normalized(section.name + " " + section.code + " " + section.teacher)
    description = normalized(section.note)

    def hit(topic):
        if topic == "演讲沟通" and re.search(r"演讲|上台发言|口语训练|书面表达|辩论", description):
            return True
        if topic == "文学" and "歌曲写作" in title:
            return False
        words = TOPICS[topic][1].split() if topic in TOPICS else [topic]
        for token in words:
            term = normalized(token)
            if term and (term in title or (len(term) >= 3 and term in description)):
                return True
        return False

    if any(hit(tag) for tag in prefs.exclude):
        return []
    labels = [tag for tag in (*prefs.include, *prefs.expanded) if hit(tag)]
    return list(dict.fromkeys(labels))


def evidence(section: Section, tags: list[str]) -> str:
    if not tags:
        return ""
    if section.note:
        for sentence in re.split(r"[。；;\n]", section.note):
            s = sentence.strip()
            if 9 <= len(s) <= 125 and re.search(
                "培养|学习|动手|讲授|掌握|实训|讲解|设计|练习|实践|体验|探讨|讨论|阅读|创作", s
            ):
                return f"教务备注 · {s}"
    if "工程实践" in tags and not PRACTICAL.search(section.name + section.note):
        return "课名与工程兴趣相符，动手机会需要查看教学安排。"
    return "课名或开课说明匹配 " + "、".join(tags[:5])
