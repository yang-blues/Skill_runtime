
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from runtime.memory.markdown_codec import MarkdownCodec
from runtime.memory.models.wiki_page import (
    WikiLinkType,
    WikiPage,
)
from runtime.memory.wiki_link_index import WikiLinkIndex
from runtime.memory.wiki_link_parser import (
    WikiLinkParser,
    WikiLinkParserError,
)


class WikiStoreError(Exception):
    """Wiki Store 基础异常。"""


class WikiDataError(WikiStoreError):
    """Wiki 数据损坏或不符合规范。"""


class WikiStore:
    """WikiPage 的 Markdown 持久化与引用索引管理。"""

    FILE_PREFIX = "wiki"

    def __init__(self, storage_dir: str | Path):
        """
        Args:
            storage_dir:
                记忆存储根目录。
                Wiki 文件存储在 storage_dir/wiki/。
        """

        self.storage_dir = Path(storage_dir)
        self.wiki_dir = self.storage_dir / "wiki"

        self.wiki_dir.mkdir(parents=True, exist_ok=True)

        self.index = WikiLinkIndex()
        self._index_dirty = False

        # 启动时构建反向索引
        self.rebuild_index()

    # --------------------------------------------------
    # Path
    # --------------------------------------------------

    @staticmethod
    def _normalize_uuid(value: UUID | str) -> UUID:
        """将输入统一转换为 UUID，避免任意字符串进入路径。"""

        try:
            return value if isinstance(value, UUID) else UUID(str(value))
        except (ValueError, TypeError, AttributeError):
            raise WikiStoreError(f"非法的 WikiPage ID: {value}") from None

    def _build_path(self, page_id: UUID | str) -> Path:
        page_id = self._normalize_uuid(page_id)

        return self.wiki_dir / f"{self.FILE_PREFIX}_{page_id}.md"

    def _validate_filename_id(self, path: Path) -> UUID:
        """检查文件名中的 UUID 是否合法。"""

        expected_prefix = f"{self.FILE_PREFIX}_"

        if not path.stem.startswith(expected_prefix):
            raise WikiDataError(f"非法的 Wiki 文件名: {path.name}")

        raw_id = path.stem[len(expected_prefix):]

        try:
            return UUID(raw_id)
        except ValueError:
            raise WikiDataError(
                f"Wiki 文件名包含非法 UUID: {path.name}"
            ) from None

    # --------------------------------------------------
    # Serialization 序列化
    # --------------------------------------------------

    def _read_page(self, path: Path) -> WikiPage:
        """
        读取 Markdown 文件并还原 WikiPage。

        links 不从 Frontmatter 读取，
        而是根据 Markdown 正文重新解析。
        """

        try:
            #1.进行路径校验并且拿到文件名对应的uuid
            filename_id = self._validate_filename_id(path)
            #2.解析MarkDown文件返回，返回元数据和content
            metadata, body = MarkdownCodec.read(path)
            #3.拿到元数据的id
            metadata_id = self._normalize_uuid(
                metadata.get("page_id")
            )
            #4.将元数据id和文件名id进行校验对比
            if filename_id != metadata_id:
                raise WikiDataError(
                    f"文件名 ID 与 Frontmatter ID 不一致: {path.name}"
                )
            #5.解析正文中的link
            links = WikiLinkParser.parse(body)
            #6.根据数据对象进行封装
            data = {
                **metadata,
                "page_id": metadata_id,
                "content": body,
                "links": links,
            }
            #7.将结果进行类型转换后返回
            return WikiPage.model_validate(data)

        except WikiStoreError:
            raise
        except (
            ValidationError,
            WikiLinkParserError,
            ValueError,
            TypeError,
            KeyError,
        ) as exc:
            raise WikiDataError(
                f"Wiki 文件解析失败: {path.name}: {exc}"
            ) from exc
        except Exception as exc:
            raise WikiDataError(
                f"读取 Wiki 文件失败: {path.name}: {exc}"
            ) from exc

    def _write_page(self, page: WikiPage) -> None:
        """
        将 WikiPage 保存为 Markdown。

        links 不写入 Frontmatter，
        正文 content 是链接关系的唯一来源。
        """

        metadata = page.model_dump(
            mode="json",
            exclude={"content", "links"},
        )

        try:
            MarkdownCodec.write(
                self._build_path(page.page_id),
                metadata,
                page.content,
            )
        except Exception as exc:
            raise WikiStoreError(
                f"保存 WikiPage 失败: {page.page_id}: {exc}"
            ) from exc

    # --------------------------------------------------
    # Index 索引
    # --------------------------------------------------

    def _ensure_index(self) -> None:
        """索引失效时重新构建。"""

        if self._index_dirty:
            self.rebuild_index()

    def rebuild_index(self) -> None:
        """
        从全部 Wiki Markdown 文件重建索引。

        使用临时索引构建，成功后再替换当前索引。
        如果某个文件损坏，不发布不完整的新索引。
        """

        new_index = WikiLinkIndex()

        try:
            #遍历路径下的所有wiki文件
            for path in sorted(self.wiki_dir.glob("wiki_*.md")):
                #读取Markdown文件并还原WikiPage。
                page = self._read_page(path)
                #根据Id和links构建索引库
                new_index.replace_page(
                    page.page_id,
                    page.links,
                )

        except Exception as exc:
            raise WikiStoreError(
                f"重建 Wiki 索引失败: {exc}"
            ) from exc

        self.index = new_index
        self._index_dirty = False

    # --------------------------------------------------
    # CRUD
    # --------------------------------------------------

    def save_page(self, page: WikiPage) -> WikiPage:
        """
        保存或更新 WikiPage。

        正文是链接关系的唯一来源。
        每次保存都会重新解析 content。
        """
        #以page.content正文为准重新提取链接，覆盖掉调用方可能传进来的旧/脏page.links,并重新跑一遍Pydantic校验，生成一份“清洗后可信”的WikiPage副本
        try:
            links = WikiLinkParser.parse(page.content)

            # 使用解析结果重新构造经过校验的模型。
            data = page.model_dump(mode="python")
            data["links"] = links

            normalized_page = WikiPage.model_validate(data)

        except (
            ValidationError,
            WikiLinkParserError,
            ValueError,
            TypeError,
        ) as exc:
            raise WikiStoreError(
                f"WikiPage 数据校验失败: {exc}"
            ) from exc

        self._ensure_index()

        # 先持久化权威数据
        self._write_page(normalized_page)

        # 文件写入成功后，再更新派生索引
        try:
            self.index.replace_page(
                normalized_page.page_id,
                normalized_page.links,
            )
        except Exception as exc:
            # 页面文件已经保存，索引需要重建
            self._index_dirty = True

            raise WikiStoreError(
                f"WikiPage 已保存，但索引更新失败，"
                f"下次查询时需要重建索引: {exc}"
            ) from exc

        return normalized_page

    def get_page(self, page_id: UUID | str) -> WikiPage | None:
        """根据 ID 获取 WikiPage。"""

        path = self._build_path(page_id)

        if not path.exists():
            return None

        return self._read_page(path)

    def list_pages(self) -> list[WikiPage]:
        """列出全部 WikiPage。"""

        pages = []

        for path in sorted(self.wiki_dir.glob("wiki_*.md")):
            pages.append(self._read_page(path))

        return pages

    def delete_page(self, page_id: UUID | str) -> bool:
        """
        删除指定 WikiPage。

        仅删除页面自身的正向引用。
        其他页面指向它的反向引用仍然保留。
        """
        #1.根据uuid构建路径
        path = self._build_path(page_id)
        #2.判断路径是否存在
        if not path.exists():
            return False
        #3.如果索引不存在那么构建索引
        self._ensure_index()
        #4.文件执行删除操作
        try:
            #4.1.根据文件路径执行删除操作
            path.unlink()
        except OSError as exc:
            raise WikiStoreError(
                f"删除 WikiPage 失败: {page_id}: {exc}"
            ) from exc
        #5.文件删除完成之后，进行索引更新
        try:
            self.index.remove_page(
                self._normalize_uuid(page_id)
            )
        except Exception as exc:
            self._index_dirty = True

            raise WikiStoreError(
                f"WikiPage 已删除，但索引更新失败，"
                f"需要重建索引: {exc}"
            ) from exc

        return True

    # --------------------------------------------------
    # Link Queries
    # --------------------------------------------------

    def find_backlinks(
        self,
        target_type: WikiLinkType,
        target_id: UUID | str,
    ) -> list[UUID]:
        """
        查询当前页面被哪些页面引用了

        可以查询 WikiPage、MemoryNote、Experience 的反向引用。

        """

        self._ensure_index()

        target_id = self._normalize_uuid(target_id)

        return sorted(
            self.index.find_backlinks(
                target_type,
                target_id,
            ),
            key=str,
        )

    def get_outgoing_links(
        self,
        page_id: UUID | str,
    ) -> set[tuple[WikiLinkType, UUID]]:
        """
        查询当前页面引用了哪些页面
        """

        self._ensure_index()

        page_id = self._normalize_uuid(page_id)

        return self.index.get_outgoing_links(page_id)
