"""Mini Git - 커밋 그래프를 직접 구현해 보는 CLI 프로그램.

실행: python main.py  (Python 3.10 이상, 외부 라이브러리 없음)

파일 구성
    1. 오류 정의
    2. 커밋 그래프          Commit, CommitGraph
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime


# ---------------------------------------------------------------------------
# 1. 오류 정의
# ---------------------------------------------------------------------------

class MiniGitError(Exception):
    """사용자에게 메시지로 보여 줄 오류. REPL은 이 오류로 종료되지 않는다."""


class InvalidArgs(MiniGitError):
    """인자의 개수나 형식이 잘못된 경우."""

    def __init__(self):
        super().__init__("Invalid args")


# ---------------------------------------------------------------------------
# 2. 커밋 그래프
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Commit:
    """커밋 노드. frozen=True이므로 만든 뒤에는 부모를 바꿀 수 없다."""

    hash: str
    message: str
    author: str
    timestamp: datetime
    parents: tuple[str, ...]
    branch: str  # 커밋이 만들어진 브랜치 이름 (LOG 표시용)


class CommitGraph:
    """커밋을 노드, '자식 -> 부모'를 간선으로 갖는 DAG.

    commits  : hash -> Commit. 해시맵이라 hash 조회가 평균 O(1)이다.
    children : hash -> 자식 hash 목록. 부모 방향의 반대 간선을 미리 저장해
               위상 정렬과 최단 경로 탐색에서 자식을 바로 찾는다.
    """

    HASH_LENGTH = 7

    def __init__(self):
        self.commits: dict[str, Commit] = {}
        self.children: dict[str, list[str]] = {}

    def add(self, message: str, author: str, parents: tuple[str, ...], branch: str) -> Commit:
        """새 커밋을 만들어 그래프에 추가한다.

        부모는 이미 저장된 커밋이어야 한다. 간선이 항상 새 커밋에서 기존 커밋으로만
        향하고 이후 바뀌지 않으므로, 순환이 생길 수 없다(DAG 유지).
        """
        for parent in parents:
            self.get(parent)

        timestamp = datetime.now()
        commit_hash = self._new_hash(message, author, parents, timestamp)
        commit = Commit(commit_hash, message, author, timestamp, parents, branch)

        self.commits[commit_hash] = commit
        self.children[commit_hash] = []
        for parent in parents:
            self.children[parent].append(commit_hash)
        return commit

    def get(self, commit_hash: str) -> Commit:
        """hash로 커밋을 찾는다. 없으면 오류를 발생시킨다."""
        if commit_hash not in self.commits:
            raise MiniGitError(f"Unknown commit: {commit_hash}")
        return self.commits[commit_hash]

    def neighbors(self, commit_hash: str) -> list[str]:
        """간선의 방향을 무시했을 때 이웃한 커밋(부모 + 자식)을 반환한다."""
        return [*self.commits[commit_hash].parents, *self.children[commit_hash]]

    def _new_hash(self, message: str, author: str, parents: tuple[str, ...],
                  timestamp: datetime) -> str:
        """커밋 내용으로 SHA-1을 계산하고 앞 7자리를 사용한다.

        앞자리만 쓰면 드물게 겹칠 수 있으므로, 이미 있는 hash라면 nonce를 바꿔
        다시 계산한다. 따라서 세션 안에서 hash는 항상 유일하다.
        """
        nonce = 0
        while True:
            content = "\n".join([*parents, author, timestamp.isoformat(), message, str(nonce)])
            commit_hash = hashlib.sha1(content.encode("utf-8")).hexdigest()[:self.HASH_LENGTH]
            if commit_hash not in self.commits:
                return commit_hash
            nonce += 1
