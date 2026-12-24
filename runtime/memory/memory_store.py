"""负责把模型对象保存下来，并在读取时恢复对应的Pydantic模型"""
from pathlib import Path
from uuid import UUID

from runtime.memory.markdown_codec import (
    MarkdownCodec,
    MarkdownCodecError,
)

from runtime.memory.models.experience import Experience
from runtime.memory.models.memory_note import MemoryNote
from runtime.memory.models.memory_bootstrap import MemoryBootstrap




class MemoryStoreError(Exception):
    """Memory Store 基础异常。"""


class MemoryDataError(MemoryStoreError):
    """存储数据损坏或无法还原。"""

class MemoryStore:
    """基于Markdown 文件的长期记忆存储"""

    def __init__(self, storage_dir: str | Path):
        self.storage_dir = Path(storage_dir)

        self.experience_dir = self.storage_dir / 'experiences'
        self.note_dir = self.storage_dir / 'notes'
        self.bootstrap_path = self.storage_dir / 'bootstrap.md'
        #如果路径已经存在了不创建，不存在就创建
        self.experience_dir.mkdir(parents=True, exist_ok=True)
        self.note_dir.mkdir(parents=True, exist_ok=True)

    # ==================================================
    # Internal helpers
    # ==================================================

    @staticmethod
    def _validate_identity(
        metadata: dict,
        expected_id: UUID,
        field_name: str,
    ) -> None:
        """检查文件 Frontmatter 中的 ID 是否与请求 ID 一致。"""

        try:
            actual_id = UUID(str(metadata[field_name]))
        except (KeyError, ValueError, TypeError) as exc:
            raise MemoryDataError(
                f"文件缺少有效的 {field_name}"
            ) from exc

        if actual_id != expected_id:
            raise MemoryDataError(
                f"文件 ID 不匹配: expected={expected_id}, actual={actual_id}"
            )

    @staticmethod
    def _validate_filename_id(
        path: Path,
        expected_id: UUID,
    ) -> None:
        """检查文件名中的 UUID。"""

        try:
            filename_id = UUID(path.stem.split("_", 1)[1])
        except (IndexError, ValueError) as exc:
            raise MemoryDataError(
                f"文件名格式不正确: {path.name}"
            ) from exc

        if filename_id != expected_id:
            raise MemoryDataError(
                f"文件名 ID 与对象 ID 不一致: {path.name}"
            )

    @staticmethod
    def _read_model(
        path: Path,
        model_class,
        id_field: str,
        expected_id: UUID,
    ):
        """读取 Frontmatter 并还原 Pydantic 模型。"""

        try:
            metadata, body = MarkdownCodec.read(path)

            MemoryStore._validate_identity(
                metadata,
                expected_id,
                id_field,
            )

            # 正文内容作为独立字段恢复。
            if model_class is MemoryNote:
                metadata["content"] = body

            return model_class.model_validate(metadata)

        except (MarkdownCodecError, ValueError, TypeError, KeyError) as exc:
            raise MemoryDataError(
                f"无法读取记忆文件: {path}"
            ) from exc
    # ==================================================
    # Experience
    # ==================================================
    def save_experience(self,experience: Experience) -> None:
        """创建或更新Experience"""
        #1.校验数据模型
        if not isinstance(experience, Experience):
            raise TypeError("experience 必须是 Experience")

        #2.拼接路径
        path = (
            self.experience_dir
            / f"experience_{experience.experience_id}.md"
        )
        #3.将pydantic模型对象转换成普通字典
        metadata = experience.model_dump(
            mode="json"
        )
        #Experience的结构化事件保存在Frontmatter
        #正文提供便于人类阅读的经历概览
        body = (
            f"#{experience.title}\n\n"
            f"##Goal\n\n{experience.goal}\n\n"
            f"##Outcome\n\n{experience.outcome or '暂无结果'}\n\n"
        )
        try:
            MarkdownCodec.write(path, metadata, body)
        except MarkdownCodecError as exc:
            raise MemoryStoreError(
                f"保存Experience失败:{experience.experience_id}"
            ) from exc

    def get_experience(
            self,
            experience_id: UUID,) -> Experience | None:
        """根据UUID获取Experience"""

        path = self.experience_dir / f"experience_{experience_id}.md"

        if not path.exists():
            return None

        self._validate_filename_id(path, experience_id)

        return self._read_model(path,
                                Experience,
                                "experience_id",
                                experience_id)


    def list_experiences(self) -> list[Experience]:
        """读取所有Experience"""

        experiences = []
        for path in sorted(self.experience_dir.glob("experience_*.md")):
            metadata,_ = MarkdownCodec.read(path)

            try:
                experience_id = UUID(str(metadata["experience_id"]))
            except (KeyError, ValueError, TypeError) as exc:
                raise MemoryDataError(
                    f"Experience文件缺少有效ID:{path.name}"
                ) from exc
            self._validate_filename_id(path, experience_id)

            experience = self._read_model(
                path,
                Experience,
            "experience_id",
            experience_id,)
            experiences.append(experience)
        return experiences

    def delete_experience(self, experience_id: UUID) -> bool:
        """删除Experience"""
        path = self.experience_dir / f"experience_{experience_id}.md"

        if not path.exists():
            return False
        self._validate_filename_id(path, experience_id)
        #读取并校验Frontmatter,避免删错对象

        self._read_model(
            path,
            Experience,
            "experience_id",
            experience_id,
        )
        #删除文件
        path.unlink()
        return True


    # ==================================================
    # Memory Note
    # ==================================================

    def save_memory_note(self, note: MemoryNote) -> None:
        """创建或更新 MemoryNote。"""
        #1.校验是否是MemoryNote类型
        if not isinstance(note, MemoryNote):
            raise TypeError("note 必须是 MemoryNote 对象")
        #2.拼接保存路径通过
        path = self.note_dir / f"note_{note.memory_id}.md"
        #3.将pydantic模型对象转换成普通字典，排除content
        metadata = note.model_dump(
            mode="json",
            exclude={"content"},
        )

        try:
            #将字典根据Path写入
            MarkdownCodec.write(
                path,
                metadata,
                note.content,
            )
        except MarkdownCodecError as exc:
            raise MemoryStoreError(
                f"保存 MemoryNote 失败: {note.memory_id}"
            ) from exc

    def get_memory_note(
        self,
        memory_id: UUID,
    ) -> MemoryNote | None:
        """根据 UUID 获取 MemoryNote。"""
        #1.根据id拼接路径
        path = self.note_dir / f"note_{memory_id}.md"
        #2.路径是否为空
        if not path.exists():
            return None
        #3.核验路径中的uuid和memory_id是否匹配
        self._validate_filename_id(path, memory_id)
        #4.读取并转换成MemoryNote数据类型
        return self._read_model(
            path,
            MemoryNote,
            "memory_id",
            memory_id,
        )

    def list_memory_notes(self) -> list[MemoryNote]:
        """读取所有 MemoryNote。"""

        notes = []

        for path in sorted(self.note_dir.glob("note_*.md")):
            metadata, _ = MarkdownCodec.read(path)

            try:
                memory_id = UUID(str(metadata["memory_id"]))
            except (KeyError, ValueError, TypeError) as exc:
                raise MemoryDataError(
                    f"MemoryNote 文件缺少有效 ID: {path.name}"
                ) from exc

            self._validate_filename_id(path, memory_id)

            note = self._read_model(
                path,
                MemoryNote,
                "memory_id",
                memory_id,
            )

            notes.append(note)

        return notes

    def delete_memory_note(self, memory_id: UUID) -> bool:
        """删除 MemoryNote。"""

        path = self.note_dir / f"note_{memory_id}.md"

        if not path.exists():
            return False

        self._validate_filename_id(path, memory_id)

        self._read_model(
            path,
            MemoryNote,
            "memory_id",
            memory_id,
        )

        path.unlink()
        return True

    # ==================================================
    # Memory Bootstrap
    # ==================================================

    def save_bootstrap(self, bootstrap: MemoryBootstrap) -> None:
        """保存当前唯一的 MemoryBootstrap。"""
        #1.数据类型校验
        if not isinstance(bootstrap, MemoryBootstrap):
            raise TypeError("bootstrap 必须是 MemoryBootstrap 对象")
        #2.转换成字典
        metadata = bootstrap.model_dump(
            mode="json",
            exclude={"overview"},
        )
        #3.指定路径将字典写入
        try:
            MarkdownCodec.write(
                self.bootstrap_path,
                metadata,
                bootstrap.overview or "",
            )
        except MarkdownCodecError as exc:
            raise MemoryStoreError(
                "保存 MemoryBootstrap 失败"
            ) from exc

    def get_bootstrap(self) -> MemoryBootstrap | None:
        """读取当前 MemoryBootstrap。"""
        #1.判断路径是否存在
        if not self.bootstrap_path.exists():
            return None

        try:
            #2.根据路径读取md,加载成字典
            metadata, body = MarkdownCodec.read(
                self.bootstrap_path
            )

            metadata["overview"] = body or None
            #3.转换成MemoryBootstrap形式返回
            return MemoryBootstrap.model_validate(metadata)

        except (MarkdownCodecError, ValueError, TypeError) as exc:
            raise MemoryDataError(
                "无法读取 MemoryBootstrap"
            ) from exc