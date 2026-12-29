
from collections import defaultdict
from uuid import UUID

from runtime.memory.models.wiki_page import WikiLink, WikiLinkType


class WikiLinkIndex:
    """
    Wiki 引用关系的内存索引。

    正向引用和反向引用均为派生数据，
    权威数据仍然是 WikiPage 正文。
    """

    def __init__(self):
        # 正向索引 page_id -> {(target_type, target_id), ...}
        self._outgoing_by_page: dict[
            UUID, set[tuple[WikiLinkType, UUID]]
        ] = {}

        # 反向索引 (target_type, target_id) -> {source_page_id, ...}
        self._backlinks_by_target: dict[
            tuple[WikiLinkType, UUID], set[UUID]
        ] = defaultdict(set)

    @staticmethod
    def _make_target_key(
        target_type: WikiLinkType,
        target_id: UUID,
    ) -> tuple[WikiLinkType, UUID]:
        return target_type, target_id

    def replace_page(
        self,
        page_id: UUID,
        links: list[WikiLink],
    ) -> None:
        """
        替换指定页面的全部正向引用。
        只修改发生变化的引用关系。
        Args:
            page_id (UUID):正在被更新的源页面ID
            links:list[WikiLink]:该页面当前正文解析出的最新引用列表（允许为空列表[],表示页面不再引用任何对象）
        """
        #1.归一化新出边集合
        new_targets = {
            self._make_target_key(link.target_type, link.target_id)
            for link in links
        }
        #2.取出正向索引旧引用的集合
        old_targets = self._outgoing_by_page.get(page_id, set())
        #2.1 新增的引用目标
        added = new_targets - old_targets
        #2.2 被删掉的旧引用目标
        removed = old_targets - new_targets

        #3. 删除旧的反向引用
        for target in removed:
            #3.1 找到被删除的引用对应的反向引用的集合
            sources = self._backlinks_by_target.get(target)
            #3.2 判断集合是否为空
            if sources is None:
                continue
            #3.3 删除当前页面id
            sources.discard(page_id)

            if not sources:
                self._backlinks_by_target.pop(target, None)

        #4. 添加新的反向引用
        for target in added:
            self._backlinks_by_target[target].add(page_id)

        #5. 更新正向引用
        self._outgoing_by_page[page_id] = new_targets

    def remove_page(self, page_id: UUID) -> None:
        """
        删除页面自身的正向引用关系。

        注意：
        不删除其他页面指向该 page_id 的反向引用。
        这样可以保留失效引用信息。快速定位到哪个还在引用当前已经删除的失效界面
        Args:
            page_id (UUID):被下线或删除的页面ID
        """
        #1.弹出并移除正向索引集合
        old_targets = self._outgoing_by_page.pop(page_id, set())
        #2.删除反向索引集合存有当前索引的集合
        for target in old_targets:
            #2.1 找到被删除的引用对应的反向引用的集合
            sources = self._backlinks_by_target.get(target)

            if sources is None:
                continue
            #2.2 删除当前page_id
            sources.discard(page_id)

            if not sources:
                self._backlinks_by_target.pop(target, None)

    def find_backlinks(
        self,
        target_type: WikiLinkType,
        target_id: UUID,
    ) -> set[UUID]:
        """
        查询引用指定对象的页面 ID。

        当某个页面已经删除了可以根据这个来找到哪个页面还有残留的链接指向已经删除的页面
        """

        target = self._make_target_key(target_type, target_id)

        return set(self._backlinks_by_target.get(target, set()))

    def get_outgoing_links(self, page_id: UUID) -> set[
        tuple[WikiLinkType, UUID]
    ]:
        """查询指定页面引用的对象。"""

        return set(self._outgoing_by_page.get(page_id, set()))

    def clear(self) -> None:
        """清空全部索引。"""

        self._outgoing_by_page.clear()
        self._backlinks_by_target.clear()

    def __len__(self) -> int:
        """返回当前已登记正向引用关系的页面数量。"""

        return len(self._outgoing_by_page)
