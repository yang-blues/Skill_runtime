"""Frontmatter 解析，序列化，文件读写，原子替换"""
from pathlib import Path
from typing import Any
import os
import tempfile
import yaml


class MarkdownCodecError(Exception):
    """Markdown序列化和反序列化异常"""

class MarkdownCodec:
    """负责Markdown Frontmatter的读写"""
    FRONTMATTER_DELIMITER = '---'

    @classmethod
    def encode(
            cls,
            metadata: dict[str,Any],
            body: str = "",
    ) -> str:
        """将元数据和Markdown正文编码成完整文件内容"""

        if not isinstance(metadata, dict):
            raise MarkdownCodecError("metadata必须是字典")

        #将metadata字典转换成格式规整，中文正常显示，保持原有字段顺序的YAML字符串。
        yaml_content = yaml.safe_dump(
            metadata,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        )#会自动在每一项后面加"/n"

        return (
            f"{cls.FRONTMATTER_DELIMITER}\n"
            f"{yaml_content}"
            f"{cls.FRONTMATTER_DELIMITER}\n\n"
            f"{body.rstrip()}\n"  #默认删除末尾的空白字符
        )
    @classmethod
    def decode(cls, content: str) -> tuple[dict[str,Any], str]:
        """解析Markdown文件，返回metadata和body"""
        if not isinstance(content, str):
            raise MarkdownCodecError("文件内容必须是字符串")
        lines = content.splitlines()#用于按换行符把字符串拆成一行一行的列表

        if not lines or lines[0] != cls.FRONTMATTER_DELIMITER:
            raise MarkdownCodecError("缺少 YAML Frontmatter起始标记")

        end_index = None
        for index in range(1, len(lines)):
            if lines[index].strip() == cls.FRONTMATTER_DELIMITER:
                end_index = index
                break

        if end_index is None:
            raise MarkdownCodecError("缺少YAML Frontmatter结束标记")

        yaml_content = "\n".join(lines[1:end_index])#列表切分前开后闭，用/n连接

        try:
            metadata = yaml.safe_load(yaml_content)
        except yaml.YAMLError as exc:
            raise MarkdownCodecError(
                f"YAML Frontmatter解析失败：{exc}"
            ) from exc
        if not isinstance(metadata, dict):
            raise MarkdownCodecError("Frontmatter 必须是YAML字典")
        body = "\n".join(lines[end_index+1:]).strip()
        return metadata, body

    @classmethod
    def read(cls,path:Path) -> tuple[dict[str,Any], str]:
        """

        Args:
            path:需要解析的MarkDown的路径
        Return
            tuple[dict[str,Any], str]
            Frontmatter解析的数据对象  正文
        """
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise MarkdownCodecError(
                f"读取文件失败：{path}"
            ) from exc

        return cls.decode(content)

    @classmethod
    def write(
        cls,
        path: Path,
        metadata: dict[str, Any],
        body: str = "",
    ) -> None:
        """使用临时文件和原子替换写入 Markdown。
        先使用临时文件写入->临时文件重命名为正式文件->如果写入失败删除临时文件"""
        #1.创建父目录
        path.parent.mkdir(parents=True, exist_ok=True)
        #2.编码Markdown内容
        content = cls.encode(metadata, body)
        #3.初始化临时文件路径
        temp_path = None

        try:
            # 临时文件与目标文件处于同一目录，
            # 保证 os.replace 在同一文件系统内执行。
            with tempfile.NamedTemporaryFile(
                mode="w",              #写入方式
                encoding="utf-8",      #编码方式
                newline="\n",          #强制使用\n换行
                dir=path.parent,       #临时文件创建目标文件所在目录
                prefix=f".{path.stem}_", #临时文件前缀
                suffix=".tmp",           #临时文件后缀
                delete=False,
            ) as temp_file:
                temp_file.write(content)        #把完整 Markdown 内容写入临时文件
                temp_file.flush()               #把 Python 缓冲区中的数据刷新到操作系统。
                os.fsync(temp_file.fileno())    #强制把操作系统缓冲区中的数据写入物理磁盘
                temp_path = Path(temp_file.name)#记录临时文件路径
            #原子替换目标文件
            os.replace(temp_path, path)

        except OSError as exc:
            raise MarkdownCodecError(
                f"写入文件失败: {path}"
            ) from exc
        #清理临时文件
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()