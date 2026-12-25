"""Mini Git - 커밋 그래프를 직접 구현해 보는 CLI 프로그램.

실행: python main.py  (Python 3.10 이상, 외부 라이브러리 없음)

파일 구성
    1. 오류 정의
    2. 커밋 그래프          Commit, CommitGraph
    3. 그래프 탐색 알고리즘  bfs, topological_order, shortest_path, find_ancestors
    4. 역색인               InvertedIndex
    5. 정렬 알고리즘         merge_sort, insertion_sort, benchmark_sorts
    6. 파일 비교            diff_lines
    7. 저장소               Repository
    8. CLI                 tokenize, MiniGitCLI
"""

import hashlib
import random
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime

try:
    import readline  # noqa: F401  (방향키, 한글 입력 시 백스페이스가 정상 동작하도록 함)
except ImportError:
    pass  # Windows에는 readline이 없지만 없어도 실행에는 문제가 없다.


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

def bfs(starts: Iterable[str],
        expand: Callable[[str], Iterable[str]]) -> Iterator[tuple[str, int]]:
    """LOG, PATH, ANCESTORS가 함께 쓰는 너비 우선 탐색. (hash, 거리)를 가까운 순서로 낸다.

    큐와 방문 기록은 여기서 관리하고, 다음에 갈 커밋은 expand 함수가 정한다.
    같은 커밋은 한 번만 나온다. 제너레이터이므로 호출한 쪽에서 중간에 멈출 수 있다.
    """
    distance = dict.fromkeys(starts, 0)  # 방문 기록을 겸한다.
    queue = deque(distance)
    while queue:
        current = queue.popleft()
        yield current, distance[current]
        for neighbor in expand(current):
            if neighbor not in distance:
                distance[neighbor] = distance[current] + 1
                queue.append(neighbor)


def topological_order(graph: CommitGraph) -> list[str]:
    """부모가 항상 자식보다 먼저 나오는 순서를 구한다 (Kahn 알고리즘).

    아직 출력하지 않은 부모의 수를 세어 두고, 그 수가 0이 된 커밋으로만 이동한다.
    시간복잡도 O(V + E)
    """
    remaining_parents = {h: len(c.parents) for h, c in graph.commits.items()}

    def ready_children(current: str) -> Iterator[str]:
        """current를 출력한 뒤, 부모가 모두 출력된 자식만 낸다."""
        for child in graph.children[current]:
            remaining_parents[child] -= 1
            if remaining_parents[child] == 0:
                yield child

    roots = [h for h, count in remaining_parents.items() if count == 0]
    return [h for h, _ in bfs(roots, ready_children)]


def shortest_path(graph: CommitGraph, start: str, goal: str) -> list[str] | None:
    """무방향 그래프로 보았을 때의 최단 경로를 구한다. 없으면 None.

    1단계: goal에서 BFS를 시작해 각 커밋에서 goal까지의 거리를 구한다.
    2단계: start에서 출발해 '거리가 1 줄어드는 이웃' 중 hash가 가장 작은 쪽으로 간다.

    hash 길이가 모두 같으므로, 앞에서부터 매번 가장 작은 hash를 고르면
    'hash1->hash2->...' 문자열도 사전순으로 가장 작다.
    시간복잡도 O(V + E)
    """
    distance = {}
    for commit_hash, steps in bfs([goal], graph.neighbors):
        distance[commit_hash] = steps
        if commit_hash == start:
            break  # start보다 가까운 커밋의 거리는 이미 모두 구했다.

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

    merge 때문에 같은 조상에 여러 길로 도달하더라도 bfs가 방문 여부를 기록하므로
    한 번만 담긴다. 시작 커밋 자신은 포함하지 않는다.
    시간복잡도 O(V + E)
    """
    reachable = bfs([commit_hash], lambda current: graph.commits[current].parents)
    return [h for h, _ in reachable if h != commit_hash]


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


def insertion_sort(items: list, key) -> list:
    """삽입 정렬. merge_sort와 성능을 비교하기 위해 구현했다.

    평균/최악 O(n^2), 이미 정렬된 입력은 O(n), 안정 정렬
    """
    result = list(items)
    for i in range(1, len(result)):
        current = result[i]
        j = i - 1
        while j >= 0 and key(result[j]) > key(current):
            result[j + 1] = result[j]
            j -= 1
        result[j + 1] = current
    return result


def benchmark_sorts(sizes: tuple[int, ...] = (100, 500, 1000, 2000, 4000)) -> list[tuple]:
    """같은 난수 입력으로 두 정렬의 실행 시간을 잰다.

    반환값은 (입력 크기, 병합 정렬 ms, 삽입 정렬 ms) 목록이며, 3회 중 최솟값을 쓴다.
    """
    def measure(sort, data: list[int]) -> float:
        best = float("inf")
        for _ in range(3):
            started = time.perf_counter()
            sort(data, key=lambda value: value)
            best = min(best, time.perf_counter() - started)
        return best * 1000

    generator = random.Random(42)  # 실행할 때마다 같은 입력을 쓰도록 시드를 고정한다.
    results = []
    for size in sizes:
        data = [generator.randrange(size * 10) for _ in range(size)]
        results.append((size, measure(merge_sort, data), measure(insertion_sort, data)))
    return results


# ---------------------------------------------------------------------------
# 6. 파일 비교
# ---------------------------------------------------------------------------

def diff_lines(old: list[str], new: list[str]) -> list[tuple[str, str]]:
    """두 줄 목록을 비교해 (기호, 줄) 목록을 만든다. 기호는 '+', '-', ' '(공통).

    최장 공통 부분 수열(LCS)을 동적 계획법으로 구해, LCS에 속한 줄은 공통으로,
    나머지는 삭제 또는 추가로 표시한다. 시간/공간복잡도 O(n * m)
    """
    # lcs[i][j] = old[i:]와 new[j:]의 LCS 길이
    lcs = [[0] * (len(new) + 1) for _ in range(len(old) + 1)]
    for i in range(len(old) - 1, -1, -1):
        for j in range(len(new) - 1, -1, -1):
            if old[i] == new[j]:
                lcs[i][j] = lcs[i + 1][j + 1] + 1
            else:
                lcs[i][j] = max(lcs[i + 1][j], lcs[i][j + 1])

    result = []
    i = j = 0
    while i < len(old) and j < len(new):
        if old[i] == new[j]:
            result.append((" ", old[i]))
            i += 1
            j += 1
        elif lcs[i + 1][j] >= lcs[i][j + 1]:
            result.append(("-", old[i]))
            i += 1
        else:
            result.append(("+", new[j]))
            j += 1
    result.extend(("-", line) for line in old[i:])
    result.extend(("+", line) for line in new[j:])
    return result


# ---------------------------------------------------------------------------
# 7. 저장소
# ---------------------------------------------------------------------------

class Repository:
    """그래프, 역색인, 브랜치, HEAD를 묶어 Git의 동작을 제공한다.

    브랜치는 '커밋 hash를 가리키는 이름'이고, HEAD는 '현재 브랜치'를 가리킨다.
    아직 커밋이 없는 브랜치는 None을 가리킨다.
    """

    def __init__(self, user: str):
        self.user = user
        self.graph = CommitGraph()
        self.index = InvertedIndex()
        self.branches: dict[str, str | None] = {"main": None}
        self.current_branch = "main"

    @property
    def head(self) -> str | None:
        """현재 브랜치가 가리키는 커밋 hash."""
        return self.branches[self.current_branch]

    def create_branch(self, name: str) -> None:
        """현재 커밋을 가리키는 새 브랜치를 만든다. 커밋은 복사하지 않는다."""
        if name in self.branches:
            raise MiniGitError(f"Branch already exists: {name}")
        self.branches[name] = self.head

    def switch(self, name: str) -> None:
        """HEAD를 지정한 브랜치로 옮긴다."""
        self._require_branch(name)
        self.current_branch = name

    def commit(self, message: str) -> Commit:
        """현재 HEAD를 부모로 하는 커밋을 만든다. 첫 커밋은 부모가 없다."""
        return self._create_commit(message, (self.head,) if self.head else ())

    def merge(self, name: str) -> Commit | None:
        """현재 HEAD와 대상 브랜치의 HEAD를 부모로 하는 커밋을 만든다.

        대상 커밋이 이미 현재 이력에 들어 있으면 합칠 것이 없으므로 None을 반환한다.
        """
        self._require_branch(name)
        target = self.branches[name]
        if self.head is None or target is None:
            raise MiniGitError("Cannot merge: branch has no commits")
        if target == self.head or target in find_ancestors(self.graph, self.head):
            return None
        return self._create_commit(
            f"Merge branch '{name}' into {self.current_branch}", (self.head, target))

    def log(self, sort_by: str | None = None) -> list[Commit]:
        """모든 커밋을 위상 정렬 순서, 또는 지정한 기준으로 정렬해 반환한다."""
        if sort_by is None:
            return self.get_commits(topological_order(self.graph))
        sort_keys = {
            "date": lambda commit: commit.timestamp,
            "author": lambda commit: (commit.author.lower(), commit.author),
        }
        # 입력이 생성 순서이고 병합 정렬이 안정적이므로, 값이 같으면 생성 순서가 유지된다.
        return merge_sort(list(self.graph.commits.values()), key=sort_keys[sort_by])

    def get_commits(self, hashes: list[str]) -> list[Commit]:
        """hash 목록을 커밋 목록으로 바꾼다."""
        return [self.graph.commits[h] for h in hashes]

    def _require_branch(self, name: str) -> None:
        if name not in self.branches:
            raise MiniGitError(f"Unknown branch: {name}")

    def _create_commit(self, message: str, parents: tuple[str, ...]) -> Commit:
        """그래프에 추가하고, 색인을 갱신하고, 현재 브랜치를 새 커밋으로 옮긴다."""
        commit = self.graph.add(message, self.user, parents, self.current_branch)
        self.index.add(commit)
        self.branches[self.current_branch] = commit.hash
        return commit


# ---------------------------------------------------------------------------
# 8. CLI
# ---------------------------------------------------------------------------

def tokenize(line: str) -> list[str]:
    """입력 한 줄을 공백 기준으로 나누되, 따옴표 안의 공백은 유지한다.

    따옴표는 인자의 맨 앞이나 '=' 바로 뒤에서만 여는 따옴표로 본다.
    그래서 --author="Alice Kim"은 묶이고, don't의 '는 글자로 남는다.
    """
    tokens = []
    current = ""
    in_token = False
    quote = None

    for char in line:
        if quote:
            if char == quote:
                quote = None
            else:
                current += char
        elif char in "\"'" and (not in_token or current.endswith("=")):
            quote = char
            in_token = True
        elif char.isspace():
            if in_token:
                tokens.append(current)
                current = ""
                in_token = False
        else:
            current += char
            in_token = True

    if quote:  # 따옴표를 닫지 않은 입력
        raise InvalidArgs()
    if in_token:
        tokens.append(current)
    return tokens


class MiniGitCLI:
    """명령을 해석해 Repository를 호출하고, 결과를 문자열로 만든다."""

    def __init__(self):
        self.repo: Repository | None = None
        # 명령어 -> (처리 함수, 사용법, 저장소 필요 여부)
        self.commands = {
            "init": (self.do_init, "INIT <user_name>", False),
            "user": (self.do_user, "USER <user_name>", True),
            "branch": (self.do_branch, "BRANCH <branch_name>", True),
            "switch": (self.do_switch, "SWITCH <branch_name>", True),
            "commit": (self.do_commit, "COMMIT <message>", True),
            "merge": (self.do_merge, "MERGE <branch_name>", True),
            "log": (self.do_log, "LOG [--sort-by=date|author]", True),
            "path": (self.do_path, "PATH <commit1> <commit2>", True),
            "ancestors": (self.do_ancestors, "ANCESTORS <commit_hash>", True),
            "search": (self.do_search, "SEARCH <keyword> | SEARCH --author=<name>", True),
            "diff": (self.do_diff, "DIFF <file1> <file2>", False),
            "benchmark": (self.do_benchmark, "BENCHMARK", False),
            "help": (self.do_help, "HELP", False),
        }

    def run(self) -> None:
        """REPL: 입력 -> 해석 -> 실행 -> 출력을 exit/quit까지 반복한다."""
        print("Mini Git - type 'help' for commands, 'exit' to quit.")
        while True:
            try:
                line = input("mini-git> ").strip()
            except (EOFError, KeyboardInterrupt):  # Ctrl+D, Ctrl+C
                print()
                break
            if line.lower() in ("exit", "quit"):
                break
            if line:
                print(self.execute(line))
        print("Bye.")

    def execute(self, line: str) -> str:
        """명령 한 줄을 실행하고 출력할 문자열을 반환한다."""
        usage = None
        try:
            name, *args = tokenize(line)
            if name.lower() not in self.commands:
                raise MiniGitError(f"Unknown command: {name}")
            handler, usage, needs_repo = self.commands[name.lower()]
            if needs_repo and self.repo is None:
                raise MiniGitError("Not initialized: run INIT <user_name> first")
            return handler(args)
        except InvalidArgs as error:
            return f"{error}\nUsage: {usage}" if usage else str(error)
        except MiniGitError as error:
            return str(error)

    # --- 인자 검사와 출력 형식 -------------------------------------------------

    @staticmethod
    def expect_args(args: list[str], count: int) -> list[str]:
        """인자 개수가 맞고 빈 문자열이 없는지 확인한다."""
        if len(args) != count or any(not arg.strip() for arg in args):
            raise InvalidArgs()
        return args

    @staticmethod
    def parse_option(arg: str, expected_name: str) -> str:
        """'--name=value'에서 value를 꺼낸다. 이름이 다르거나 값이 없으면 오류."""
        name, _, value = arg.partition("=")
        if name.lower() != expected_name or not value.strip():
            raise InvalidArgs()
        return value

    @staticmethod
    def format_log(commits: list[Commit]) -> str:
        """LOG 출력 형식. 병합 커밋은 두 부모도 함께 보여 준다."""
        if not commits:
            return "No commits yet"
        lines = []
        for commit in commits:
            timestamp = commit.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            lines.append(f"commit {commit.hash} ({commit.author}, {timestamp}) [{commit.branch}]")
            if len(commit.parents) > 1:
                lines.append(f"    Merge: {' '.join(commit.parents)}")
            lines.append(f"    {commit.message}")
        return "\n".join(lines)

    @staticmethod
    def format_list(commits: list[Commit], noun: str) -> str:
        """SEARCH, ANCESTORS 출력 형식."""
        if not commits:
            return f"No {noun}s found"
        header = f"Found {len(commits)} {noun}{'s' if len(commits) > 1 else ''}:"
        return "\n".join([header, *(f"- {c.hash}: {c.message}" for c in commits)])

    # --- 명령 처리 -----------------------------------------------------------

    def do_init(self, args: list[str]) -> str:
        [user] = self.expect_args(args, 1)
        discarded = len(self.repo.graph.commits) if self.repo else 0
        self.repo = Repository(user)
        lines = ["Initialized repository."]
        if discarded:
            lines.append(f"Previous commits discarded: {discarded}")
        lines += [f"Current branch: {self.repo.current_branch}", f"Current user: {user}"]
        return "\n".join(lines)

    def do_user(self, args: list[str]) -> str:
        [user] = self.expect_args(args, 1)
        self.repo.user = user
        return f"Current user: {user}"

    def do_branch(self, args: list[str]) -> str:
        [name] = self.expect_args(args, 1)
        if name.startswith("-") or len(name.split()) != 1:  # 실제 Git처럼 공백은 허용하지 않는다.
            raise InvalidArgs()
        self.repo.create_branch(name)
        return f"Created branch: {name}"

    def do_switch(self, args: list[str]) -> str:
        [name] = self.expect_args(args, 1)
        self.repo.switch(name)
        return f"Switched to branch: {name}"

    def do_commit(self, args: list[str]) -> str:
        [message] = self.expect_args(args, 1)
        commit = self.repo.commit(message)
        return f"[{commit.branch} {commit.hash}] {commit.message}"

    def do_merge(self, args: list[str]) -> str:
        [name] = self.expect_args(args, 1)
        commit = self.repo.merge(name)
        if commit is None:
            return "Already up to date"
        return f"[{commit.branch} {commit.hash}] {commit.message}"

    def do_log(self, args: list[str]) -> str:
        if not args:
            return self.format_log(self.repo.log())
        [option] = self.expect_args(args, 1)
        sort_by = self.parse_option(option, "--sort-by").lower()
        if sort_by not in ("date", "author"):
            raise InvalidArgs()
        return self.format_log(self.repo.log(sort_by))

    def do_path(self, args: list[str]) -> str:
        start, goal = self.expect_args(args, 2)
        self.repo.graph.get(start)
        self.repo.graph.get(goal)
        path = shortest_path(self.repo.graph, start, goal)
        return f"Path: {' -> '.join(path)}" if path else "No path"

    def do_ancestors(self, args: list[str]) -> str:
        [commit_hash] = self.expect_args(args, 1)
        self.repo.graph.get(commit_hash)
        ancestors = find_ancestors(self.repo.graph, commit_hash)
        return self.format_list(self.repo.get_commits(ancestors), "ancestor")

    def do_search(self, args: list[str]) -> str:
        [query] = self.expect_args(args, 1)
        if query.startswith("--"):
            hashes = self.repo.index.search_author(self.parse_option(query, "--author"))
        else:
            hashes = self.repo.index.search_keyword(query, self.repo.graph)
        return self.format_list(self.repo.get_commits(hashes), "commit")

    def do_diff(self, args: list[str]) -> str:
        contents = []
        for path in self.expect_args(args, 2):
            try:
                with open(path, encoding="utf-8-sig") as file:
                    contents.append(file.read().splitlines())
            except (OSError, ValueError):  # 파일이 없거나 UTF-8 텍스트가 아닌 경우
                raise MiniGitError(f"Cannot read file: {path}") from None

        result = diff_lines(*contents)
        signs = [sign for sign, _ in result]
        summary = (f"{signs.count('+')} added, {signs.count('-')} deleted, "
                   f"{signs.count(' ')} common")
        return "\n".join([*(f"{sign} {line}" for sign, line in result), summary])

    def do_benchmark(self, args: list[str]) -> str:
        self.expect_args(args, 0)
        lines = [f"{'size':>6} {'merge sort':>14} {'insertion sort':>16}"]
        for size, merge_ms, insertion_ms in benchmark_sorts():
            lines.append(f"{size:>6} {merge_ms:>11.2f} ms {insertion_ms:>13.2f} ms")
        return "\n".join(lines)

    def do_help(self, args: list[str]) -> str:
        self.expect_args(args, 0)
        usages = [usage for _, usage, _ in self.commands.values()]
        return "\n".join(["Commands:", *(f"  {usage}" for usage in [*usages, "EXIT | QUIT"])])


if __name__ == "__main__":
    MiniGitCLI().run()
