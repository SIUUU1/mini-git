"""Mini Git - 커밋 그래프를 직접 구현해 보는 CLI 프로그램.

실행: python main.py  (Python 3.10 이상, 외부 라이브러리 없음)

파일 구성
    1. 오류 정의
    2. 커밋 그래프          Commit, CommitGraph
    3. 그래프 탐색 알고리즘  topological_order, shortest_path, find_ancestors
    4. 역색인               InvertedIndex
    5. 정렬 알고리즘         merge_sort
"""

import hashlib
from collections import deque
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


# ---------------------------------------------------------------------------
# 3. 그래프 탐색 알고리즘
# ---------------------------------------------------------------------------

def topological_order(graph: CommitGraph) -> list[str]:
    """부모가 항상 자식보다 먼저 나오는 순서를 구한다 (Kahn 알고리즘).

    아직 출력하지 않은 부모의 수를 세어 두고, 그 수가 0이 된 커밋만 꺼낸다.
    시간복잡도 O(V + E)
    """
    remaining_parents = {h: len(c.parents) for h, c in graph.commits.items()}
    ready = deque(h for h, count in remaining_parents.items() if count == 0)
    order = []

    while ready:
        current = ready.popleft()
        order.append(current)
        for child in graph.children[current]:
            remaining_parents[child] -= 1
            if remaining_parents[child] == 0:
                ready.append(child)
    return order


def shortest_path(graph: CommitGraph, start: str, goal: str) -> list[str] | None:
    """무방향 그래프로 보았을 때의 최단 경로를 구한다. 없으면 None.

    1단계: goal에서 BFS를 시작해 각 커밋에서 goal까지의 거리를 구한다.
    2단계: start에서 출발해 '거리가 1 줄어드는 이웃' 중 hash가 가장 작은 쪽으로 간다.

    hash 길이가 모두 같으므로, 앞에서부터 매번 가장 작은 hash를 고르면
    'hash1->hash2->...' 문자열도 사전순으로 가장 작다.
    시간복잡도 O(V + E)
    """
    distance = {goal: 0}
    queue = deque([goal])
    while queue and start not in distance:
        current = queue.popleft()
        for neighbor in graph.neighbors(current):
            if neighbor not in distance:
                distance[neighbor] = distance[current] + 1
                queue.append(neighbor)

    if start not in distance:
        return None

    path = [start]
    while path[-1] != goal:
        current = path[-1]
        path.append(min(
            neighbor for neighbor in graph.neighbors(current)
            if distance.get(neighbor) == distance[current] - 1
        ))
    return path


def find_ancestors(graph: CommitGraph, commit_hash: str) -> list[str]:
    """부모 방향으로 도달할 수 있는 모든 커밋을 가까운 순서로 구한다 (BFS).

    visited로 방문 여부를 기록하므로, merge 때문에 같은 조상에 여러 길로
    도달하더라도 한 번만 담긴다. 시작 커밋 자신은 포함하지 않는다.
    시간복잡도 O(V + E)
    """
    visited = {commit_hash}
    queue = deque([commit_hash])
    ancestors = []

    while queue:
        for parent in graph.commits[queue.popleft()].parents:
            if parent not in visited:
                visited.add(parent)
                ancestors.append(parent)
                queue.append(parent)
    return ancestors


# ---------------------------------------------------------------------------
# 4. 역색인
# ---------------------------------------------------------------------------

class InvertedIndex:
    """'단어 -> 커밋 목록', '작성자 -> 커밋 목록'을 미리 만들어 두는 색인."""

    def __init__(self):
        self.by_keyword: dict[str, list[str]] = {}
        self.by_author: dict[str, list[str]] = {}

    @staticmethod
    def extract_keywords(text: str) -> list[str]:
        """소문자로 바꾸고 공백 기준으로 나눈다."""
        return text.lower().split()

    def add(self, commit: Commit) -> None:
        """커밋 하나를 색인에 추가한다. 커밋을 만들 때마다 호출한다."""
        # set으로 중복을 없애, 한 메시지에 같은 단어가 두 번 나와도 한 번만 등록한다.
        for keyword in set(self.extract_keywords(commit.message)):
            self.by_keyword.setdefault(keyword, []).append(commit.hash)
        self.by_author.setdefault(commit.author, []).append(commit.hash)

    def search_keyword(self, query: str, graph: CommitGraph) -> list[str]:
        """검색어가 단어 단위로 포함된 커밋을 찾는다.

        한 단어라면 색인 조회 한 번으로 끝난다. 여러 단어라면 그중 가장 적게
        등장한 단어의 목록만 후보로 가져와, 단어들이 이어서 나오는지 확인한다.
        """
        words = self.extract_keywords(query)
        posting_lists = [self.by_keyword.get(word, []) for word in words]
        candidates = min(posting_lists, key=len)
        if len(words) == 1:
            return list(candidates)

        phrase = f" {' '.join(words)} "
        return [
            h for h in candidates
            if phrase in f" {' '.join(self.extract_keywords(graph.commits[h].message))} "
        ]

    def search_author(self, author: str) -> list[str]:
        """작성자 이름이 정확히 일치하는 커밋을 찾는다."""
        return list(self.by_author.get(author, []))


# ---------------------------------------------------------------------------
# 5. 정렬 알고리즘 (sorted, list.sort 미사용)
# ---------------------------------------------------------------------------

def merge_sort(items: list, key) -> list:
    """병합 정렬. key 함수를 바꾸면 정렬 기준이 바뀐다.

    평균/최악 O(n log n), 추가 메모리 O(n), 안정 정렬
    """
    if len(items) <= 1:
        return list(items)

    middle = len(items) // 2
    left = merge_sort(items[:middle], key)
    right = merge_sort(items[middle:], key)

    merged = []
    i = j = 0
    while i < len(left) and j < len(right):
        # 값이 같으면(<=) 왼쪽을 먼저 넣어 원래 순서를 지킨다. 안정 정렬이 되는 이유다.
        if key(left[i]) <= key(right[j]):
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged
