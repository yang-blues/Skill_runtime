"""负责从Markdown正文解析链接，并完成格式校验"""
import re
from uuid import UUID

from runtime.memory.models.wiki_page import WikiLinkType, WikiLink


class WikiLinkParserError(Exception):
    """WiKi Link解析异常"""

class WikiLinkParser:
    """解析Markdown正文中的Wiki Link"""
    #正则表达式匹配完整的Wiki Link,例如：
    #[[note:uuid|label]]
    #[[wiki:uuid]]

    LINK_PATTERN = re.compile(r"\[\[(.*?)\]\]")

    TYPE_MAPPING = {
        "note": WikiLinkType.MEMORY_NOTE,
        "experience": WikiLinkType.EXPERIENCE,
        "wiki": WikiLinkType.WIKI_PAGE,
    }

    @classmethod
    def parse(cls, content: str) -> list[WikiLink]:
        """
        解析 Markdown 正文中的 Wiki Link。

        忽略：
        1. Markdown 围栏代码块
        2. Markdown 行内代码

        Returns:
            按正文出现顺序排列的 WikiLink 列表。
        """
        #1.校验content是不是字符串
        if not isinstance(content, str):
            raise WikiLinkParserError("content 必须是字符串")
        #2.移除MarkDown围栏代码块
        content = cls._remove_fenced_code_blocks(content)
        #3.移除MarkDown行内代码块
        content = cls._remove_inline_code(content)
        #4.先创建一个空的链接列表
        links: list[WikiLink] = []
        #5.开始遍历解析content里面的链接列表
        for match in cls.LINK_PATTERN.finditer(content):
            #5.1对正则匹配的结果去除空格
            raw_link = match.group(1).strip()
            #5.2将解析出来的字符串转换成WikiLink形式之后存到列表里面
            links.append(cls._parse_single_link(raw_link))

        # 不在解析器里静默去重。
        # 重复引用交给 WikiPage 模型进行统一校验。
        return links

    @classmethod
    def _parse_single_link(cls, raw_link: str) -> WikiLink:
        """解析单个 Wiki Link。"""

        parts = raw_link.split("|", maxsplit=1)
        reference = parts[0].strip()

        label = None
        if len(parts) == 2:
            label = parts[1].strip()
            if not label:
                raise WikiLinkParserError(
                    f"Wiki Link 的 label 不能为空: [[{raw_link}]]"
                )

        if ":" not in reference:
            raise WikiLinkParserError(
                f"Wiki Link 缺少类型声明: [[{raw_link}]]"
            )

        link_type, raw_id = reference.split(":", maxsplit=1)

        link_type = link_type.strip()
        raw_id = raw_id.strip()

        if link_type not in cls.TYPE_MAPPING:
            raise WikiLinkParserError(
                f"不支持的 Wiki Link 类型: {link_type}"
            )

        if not raw_id:
            raise WikiLinkParserError(
                f"Wiki Link 缺少目标 UUID: [[{raw_link}]]"
            )

        try:
            target_id = UUID(raw_id)
        except (ValueError, AttributeError):
            raise WikiLinkParserError(
                f"非法的 Wiki Link UUID: {raw_id}"
            ) from None

        return WikiLink(
            target_type=cls.TYPE_MAPPING[link_type],
            target_id=target_id,
            label=label,
        )

    @staticmethod
    def _remove_fenced_code_blocks(content: str) -> str:
        """
        移除 Markdown 围栏代码块。

        支持：
        ```python
        ...
        ```

        ~~~python
        ...
        ~~~

        结束标记必须与开始标记使用相同字符，
        且长度不能小于开始标记。
        """
        result = []
        fence_char = None
        fence_length = 0

        for line in content.splitlines(keepends=True):
            if fence_char is None:
                match = re.match(r"^[ \t]*(`{3,}|~{3,})", line)

                if match:
                    fence = match.group(1)
                    fence_char = fence[0]
                    fence_length = len(fence)
                    result.append("\n" if line.endswith("\n") else "")
                    continue

                result.append(line)
                continue

            # 当前处于代码块内部
            closing_pattern = (
                rf"^[ \t]*{re.escape(fence_char)}"
                rf"{{{fence_length},}}[ \t]*\r?\n?$"
            )

            if re.match(closing_pattern, line):
                fence_char = None
                fence_length = 0

            result.append("\n" if line.endswith("\n") else "")

        return "".join(result)

    @staticmethod
    def _remove_inline_code(content: str) -> str:
        """
        移除 Markdown 行内代码。

        支持单反引号、双反引号等代码跨度。
        """
        return re.sub(
            r"(`+).*?\1",
            lambda match: " " * len(match.group(0)),
            content,
            flags=re.DOTALL,
        )