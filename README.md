# Mini Git

커밋 그래프, 탐색, 정렬, 역색인을 직접 구현한 CLI 프로그램입니다. 파일 내용이 아니라 커밋 메타데이터만 다루며, 데이터는 메모리에만 저장되어 프로그램을 종료하면 사라집니다.

## 실행

Python 3.10 이상이 필요하고, 외부 라이브러리는 쓰지 않습니다.

```bash
python main.py
```

`mini-git>` 프롬프트에 명령을 입력하고, `exit` 또는 `quit`로 종료합니다.

## 명령어

명령어는 대소문자를 구분하지 않습니다. 공백이 들어간 인자는 따옴표로 감쌉니다.

| 명령 | 동작 |
|---|---|
| `INIT <user_name>` | 저장소 초기화, `main` 브랜치 생성, 현재 사용자 설정 |
| `BRANCH <branch_name>` | 현재 커밋을 가리키는 브랜치 생성 |
| `SWITCH <branch_name>` | HEAD를 지정한 브랜치로 이동 |
| `COMMIT <message>` | 현재 HEAD를 부모로 하는 커밋 생성 |
| `LOG` | 부모가 항상 자식보다 먼저 나오도록 전체 커밋 출력 |
| `LOG --sort-by=date\|author` | 날짜 또는 작성자 기준으로 정렬해 출력 |
| `PATH <commit1> <commit2>` | 두 커밋의 최단 경로 출력, 없으면 `No path` |
| `ANCESTORS <commit_hash>` | 모든 조상 커밋 출력 |
| `SEARCH <keyword>` | 메시지에 키워드가 있는 커밋 출력 |
| `SEARCH --author=<name>` | 해당 작성자의 커밋 출력 |
| `MERGE <branch_name>` | (보너스) 부모가 2개인 병합 커밋 생성 |
| `DIFF <file1> <file2>` | (보너스) 두 텍스트 파일을 줄 단위로 비교 |
| `BENCHMARK` | (보너스) 병합 정렬과 삽입 정렬의 실행 시간 비교 |
| `USER <user_name>` | (추가) 커밋을 유지한 채 현재 사용자 변경 |
| `HELP` | (추가) 명령어 목록 출력 |

잘못된 입력에는 `Invalid args`, `Unknown branch: <name>`, `Unknown commit: <hash>`, `Unknown command: <name>` 등을 출력하고 계속 실행됩니다.

## 실행 예시

커밋 hash는 실행할 때마다 달라집니다.

```text
mini-git> init "Alice"
Initialized repository.
Current branch: main
Current user: Alice
mini-git> commit "Initial commit"
[main bb85921] Initial commit
mini-git> branch feature
Created branch: feature
mini-git> switch feature
Switched to branch: feature
mini-git> user "Bob"
Current user: Bob
mini-git> commit "Add login feature"
[feature 7ed95b2] Add login feature
mini-git> switch main
Switched to branch: main
mini-git> user "Alice"
Current user: Alice
mini-git> commit "Add payment feature"
[main 9eadd53] Add payment feature
mini-git> merge feature
[main 4f296a2] Merge branch 'feature' into main
mini-git> log
commit bb85921 (Alice, 2026-12-24 12:48:07) [main]
    Initial commit
commit 7ed95b2 (Bob, 2026-12-24 12:48:08) [feature]
    Add login feature
commit 9eadd53 (Alice, 2026-12-24 12:48:09) [main]
    Add payment feature
commit 4f296a2 (Alice, 2026-12-24 12:48:10) [main]
    Merge: 9eadd53 7ed95b2
    Merge branch 'feature' into main
mini-git> path 7ed95b2 9eadd53
Path: 7ed95b2 -> 4f296a2 -> 9eadd53
mini-git> ancestors 4f296a2
Found 3 ancestors:
- 9eadd53: Add payment feature
- 7ed95b2: Add login feature
- bb85921: Initial commit
mini-git> search "login"
Found 1 commit:
- 7ed95b2: Add login feature
mini-git> diff old.txt new.txt
  apple
- banana
+ blueberry
  cherry
+ durian
2 added, 1 deleted, 2 common
mini-git> switch dev
Unknown branch: dev
```

이 예시의 커밋 그래프는 다음과 같습니다. 화살표는 자식에서 부모로 향합니다.

```text
bb85921 <--- 7ed95b2 (feature) <---+
   ^                               |
   +-------- 9eadd53 <--------- 4f296a2 (main)
```

## 핵심 개념

### 1. 커밋 그래프는 왜 DAG인가

- **방향성:** 각 커밋은 부모의 hash를 저장하므로, 간선은 자식에서 부모로 향합니다.
- **비순환:** 커밋을 만들 때 부모는 이미 존재해야 하고, 만든 뒤에는 부모를 바꿀 수 없습니다. 간선이 항상 새 커밋에서 기존 커밋으로만 향하므로, 부모를 따라가다 자기 자신으로 돌아올 수 없습니다.
- **트리가 아닌 이유:** 병합 커밋은 부모가 2개입니다.

실제 Git에서는 커밋 hash를 계산할 때 부모 hash가 재료로 들어갑니다. 순환을 만들려면 아직 정해지지 않은 자식의 hash를 부모가 미리 알아야 하므로 사실상 불가능합니다. 이 프로그램도 부모 hash, 작성자, 시각, 메시지로 SHA-1을 계산해 앞 7자리를 쓰고, 겹치면 값을 바꿔 다시 계산합니다.

### 2. 부모가 먼저 나오는 로그: 위상 정렬

`topological_order`는 Kahn 알고리즘을 사용합니다.

1. 커밋마다 아직 출력하지 않은 부모의 수를 셉니다.
2. 그 수가 0인 커밋을 큐에 넣습니다.
3. 큐에서 하나를 꺼내 출력하고, 그 자식들의 수를 1씩 줄입니다. 0이 된 자식은 큐에 넣습니다.

부모가 모두 출력되어야 0이 되므로 순서가 보장됩니다. 시각 순 정렬은 컴퓨터 시계가 바뀌면 순서가 어긋날 수 있지만, 이 방법은 부모-자식 관계만 봅니다.

### 3. 최단 경로와 조상 탐색

**최단 경로(`shortest_path`):** 간선의 가중치가 모두 같으므로 BFS로 처음 도달한 거리가 최단 거리입니다. 도착 커밋에서 BFS로 거리를 구한 뒤, 출발 커밋에서 거리가 1씩 줄어드는 이웃을 따라갑니다. 후보가 여럿이면 hash가 가장 작은 쪽을 고릅니다. hash 길이가 모두 같으므로 이렇게 만든 경로 문자열이 사전순으로 가장 작습니다.

위 예시의 `7ed95b2`에서 `9eadd53`까지는 `bb85921`을 거치는 길과 `4f296a2`를 거치는 길이 모두 간선 2개입니다. `4f296a2`가 사전순으로 앞서므로 이 경로가 선택됩니다.

**조상 탐색(`find_ancestors`):** 부모 방향으로만 BFS를 합니다. 병합 때문에 같은 조상에 여러 길로 도달할 수 있어, 방문한 커밋을 `set`에 기록해 한 번만 출력합니다.

### 4. 정렬 알고리즘

`LOG --sort-by`는 병합 정렬을 사용합니다. `key` 함수를 바꿔 날짜 기준과 작성자 기준을 전환합니다.

| 알고리즘 | 평균 | 최악 | 추가 메모리 | 안정 정렬 |
|---|---|---|---|---|
| 병합 정렬 | O(n log n) | O(n log n) | O(n) | 예 |
| 삽입 정렬 | O(n²) | O(n²) | O(n) (입력 복사) | 예 |

- 병합 정렬은 절반씩 나누는 깊이가 log n이고 각 단계에서 n개를 합치므로, 입력 순서와 관계없이 O(n log n)입니다.
- 안정 정렬은 값이 같은 원소의 원래 순서를 유지합니다. 합칠 때 값이 같으면 왼쪽을 먼저 넣기 때문에(`<=`) 안정적이며, `<`로 바꾸면 안정성이 깨집니다.
- 덕분에 작성자가 같은 커밋은 생성 순서대로 출력됩니다.

`BENCHMARK` 실행 결과입니다. (Linux, Python 3.10, 난수 입력, 3회 중 최솟값)

| 입력 크기 | 병합 정렬 | 삽입 정렬 |
|---:|---:|---:|
| 100 | 0.15 ms | 0.27 ms |
| 500 | 1.31 ms | 7.22 ms |
| 1000 | 2.00 ms | 30.77 ms |
| 2000 | 4.37 ms | 184.06 ms |
| 4000 | 15.95 ms | 667.24 ms |

입력이 1000에서 4000으로 4배가 될 때 병합 정렬은 약 8배, 삽입 정렬은 약 22배 느려졌습니다. 이론값은 각각 약 4.8배와 16배입니다. 측정 오차가 있지만, 입력이 커질수록 차이가 벌어지는 경향은 같습니다.

### 5. 역색인

커밋을 만들 때 메시지를 소문자로 바꾸고 공백으로 나눠, `단어 -> 커밋 hash 목록`을 저장합니다. 작성자도 `작성자 -> 커밋 hash 목록`으로 저장합니다.

```text
커밋
  7ed95b2  "Add login feature"
  9eadd53  "Add payment feature"

역색인
  add     -> [7ed95b2, 9eadd53]
  login   -> [7ed95b2]
  payment -> [9eadd53]
  feature -> [7ed95b2, 9eadd53]
```

| 방식 | 검색 시간 |
|---|---|
| 전체 순회 | O(N × L): 커밋 N개의 메시지(평균 길이 L)를 모두 확인 |
| 역색인 | 평균 O(1 + K): `dict` 조회 한 번 + 결과 K개 출력 |

커밋이 늘어도 결과 수가 같으면 역색인의 검색 시간은 거의 그대로입니다. 대신 커밋할 때 색인을 갱신하는 시간과 색인을 저장할 메모리가 더 듭니다.

### 시간복잡도 요약

V는 커밋 수, E는 부모 연결 수입니다.

| 기능 | 구현 | 시간복잡도 |
|---|---|---|
| 커밋 조회 | `CommitGraph.get` | 평균 O(1) |
| `LOG` | `topological_order` | O(V + E) |
| `PATH` | `shortest_path` | O(V + E) |
| `ANCESTORS` | `find_ancestors` | O(V + E) |
| `LOG --sort-by` | `merge_sort` | O(V log V) |
| `DIFF` | `diff_lines` (LCS) | O(n × m), n과 m은 두 파일의 줄 수 |

## 설계 결정

과제에서 정하지 않았거나 해석이 필요한 부분은 다음과 같이 정했습니다.

- **`INIT` 재실행:** 새 저장소로 초기화하고, 사라진 커밋 수를 알려 줍니다.
- **`USER` 추가:** `INIT`만으로는 한 저장소에 작성자가 한 명뿐이라, 작성자 정렬과 검색을 확인할 수 있도록 추가했습니다.
- **`LOG` 범위:** 현재 브랜치만이 아니라 저장소의 모든 커밋을 출력합니다. `[main]` 표시는 그 커밋이 만들어진 브랜치입니다.
- **커밋 전 브랜치 생성:** 허용합니다. 이 브랜치의 첫 커밋은 부모가 없으므로 서로 연결되지 않은 이력이 생기고, 이때 `PATH`가 `No path`를 출력합니다.
- **검색 단위:** 단어가 정확히 일치해야 합니다. `log`로는 `login`을 찾지 못합니다. 여러 단어를 검색하면 그 단어들이 이어서 나오는 메시지를 찾습니다.
- **작성자 검색:** 이름의 대소문자까지 일치해야 합니다.
- **`MERGE`:** 항상 부모가 2개인 커밋을 만듭니다. 대상 커밋이 이미 현재 이력에 있으면 `Already up to date`를 출력합니다.
