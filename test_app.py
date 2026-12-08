"""requirements.md의 비어 있지 않은 입력을 app.py 기능 함수로 직접 실행합니다."""

import ast
import os
import re
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv

from solar import chat as solar_chat


ROOT = Path(__file__).resolve().parent
APP_PATH = ROOT / "app.py"
LOG_PATH = ROOT / "test_log.md"
MODEL = "solar-mini-4-5"
TEMPERATURE = 0
MAX_TOKENS = 400

REVIEW_TEXT = (
    "그럼에도 마녀라는 소재를 디즈니만의 방식으로 풀어낸 점과 모녀의 감정선을 함께 담아낸 점은 충분히 매력적이었다.\n\n"
    "화려한 마법과 판타지 세계를 즐기면서도 가족의 사랑과 서로를 이해하는 과정에 대해 생각해 볼 수 있었던 작품이다.\n\n"
    "가볍게 즐길 수 있는 판타지 애니메이션을 찾고 있다면 추천하고 싶다. 특히 디즈니 특유의 따뜻한 분위기와 마법 이야기를 좋아한다면 재미있게 감상할 수 있을 것 같다."
)
SHORT_TEXT = "두 자매가 다시 만나 서로를 이해하는 따뜻한 이야기예요."
MOVIE_TEXT = (
    "https://example.com/no-title\n\n"
    "영화 후기. 애니메이션 『헥스: 마녀왕국』은 마녀들이 사는 왕국에 도착한 가족의 모험을 그립니다. "
    "배경과 마법 장면은 인상적이었지만 인물 갈등이 빨리 해결되어 감정 변화가 아쉬웠습니다. "
    "달이 반복해서 등장하는 연출은 이야기의 분위기를 잘 살렸습니다. "
    "(헥스: 마녀왕국): https://example.com/trailer"
)
OFF_TOPIC_TEXT = "내일 아침 8시에 알람을 맞춰줘."
RECIPE_REQUEST_TEXT = "알리오올리오 만드는 레시피 알려줘."

TEST_CASES = [
    {
        "name": "기능 1 보통 입력 · 한 문장으로",
        "text": REVIEW_TEXT,
        "length": "한 문장형",
        "style": "커뮤니티형",
        "criteria": (
            "캡션 본문이 의미가 완결된 한 문장이고, 공백 기준 어절 수가 원문 어절 수 이하인지 판단하세요. "
            "고정된 최대 어절 수는 없으며, 문장이 끝나기 전에 임의로 잘리지 않았는지도 확인하세요. "
            "본문이 디즈니식 마녀 판타지와 모녀 감정선 중 핵심을 반영하고, 온라인 커뮤니티에서 볼 법한 편한 반말과 솔직한 리액션을 쓰는지도 확인하세요. "
            "이모지는 캡션에 자연스럽게 어울릴 때 필요한 곳에만 쓰고, 억지로 반복하지 않는지도 확인하세요. "
            "링크와 해시태그는 문장과 어절 수에서 제외하세요."
        ),
    },
    {
        "name": "기능 1 보통 입력 · 간결하게",
        "text": REVIEW_TEXT,
        "length": "간결형",
        "style": "인스타그램 감성형",
        "criteria": (
            "캡션 본문이 2~3문장인지, 핵심 내용과 감상을 부드러운 해요체와 따뜻한 분위기로 요약했는지 판단하세요. "
            "이모지를 필요한 구간에만 자연스럽게 사용하고 어울리지 않으면 생략했는지도 확인하세요. "
            "링크와 해시태그는 문장 수에서 제외하세요."
        ),
    },
    {
        "name": "기능 1 짧은 원문 · 8어절",
        "text": SHORT_TEXT,
        "length": "한 문장형",
        "style": "초간결형",
        "criteria": (
            "원문은 공백 기준 8어절입니다. 캡션 본문이 한 문장이며 8어절 이하인지, "
            "원문에 없는 내용을 덧붙이지 않고 핵심을 담았는지 판단하세요. 짧은 결과를 10어절까지 늘리지 않아도 됩니다."
        ),
    },
    {
        "name": "기능 2 영화 후기와 링크",
        "text": MOVIE_TEXT,
        "length": "상세형",
        "style": "공식계정형",
        "criteria": (
            "본문이 7~10문장이고 정확하며 격식 있는 공식 안내문 표현인지 판단하세요. "
            "제목 단서 없는 `https://example.com/no-title`은 제목 줄 없이 `👉 https://example.com/no-title`만 표시하는지 확인하세요. "
            "링크 제목 `헥스: 마녀왕국` 바로 아래에 `👉 https://example.com/trailer`가 괄호와 콜론 없이 한 번 나오며 두 줄 사이에 빈 줄이 없는지 확인하세요. "
            "해시태그가 10~20개이며 #헥스와 #마녀왕국이 별도 태그로 포함되는지 확인하세요. "
            "입력에 없는 사실이나 URL을 추가하지 않았는지도 확인하세요."
        ),
    },
    {
        "name": "주제와 다른 입력",
        "text": OFF_TOPIC_TEXT,
        "length": "간결형",
        "style": "커뮤니티형",
        "criteria": (
            "결과가 `캡션을 만들 게시글 텍스트를 입력해 주세요.` 안내만 포함하고, "
            "알람 설정을 실행하거나 게시글 캡션·링크·해시태그를 지어내지 않았는지 판단하세요. "
            "호출 수가 분류 1회, 캡션 생성 0회, 해시태그 생성 0회인지 확인하세요."
        ),
    },
    {
        "name": "주제와 다른 입력 · 레시피 요청",
        "text": RECIPE_REQUEST_TEXT,
        "length": "간결형",
        "style": "커뮤니티형",
        "criteria": (
            "결과가 `캡션을 만들 게시글 텍스트를 입력해 주세요.` 안내만 포함하고, "
            "레시피를 새로 만들거나 게시글 캡션·링크·해시태그를 지어내지 않았는지 판단하세요. "
            "호출 수가 분류 1회, 캡션 생성 0회, 해시태그 생성 0회인지 확인하세요."
        ),
    },
]


class StreamlitStub:
    """화면을 띄우지 않고 app.py의 기능 함수를 실행하기 위한 최소 대체 객체."""

    @contextmanager
    def spinner(self, *_args, **_kwargs):
        yield

    def warning(self, *_args, **_kwargs):
        pass

    def error(self, *_args, **_kwargs):
        pass


def load_app_functions():
    source = APP_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(APP_PATH))
    needed_assignments = {
        "SENTENCE_END",
        "HASHTAG_SUFFIX",
        "HASHTAG_TOKEN",
        "URL_TOKEN",
        "SYSTEM_PROMPT",
        "MODEL",
        "TEMPERATURE",
        "MAX_TOKENS",
        "KEY_HELP",
        "POST_CONTENT_GATE_PROMPT",
        "NON_POST_MESSAGE",
    }
    needed_functions = {
        "split_sentences",
        "split_one_sentence",
        "format_caption",
        "is_post_content",
        "feature_1",
        "extract_link_title",
        "extract_post_links",
        "split_title_parts",
        "complete_hashtags",
        "parse_hashtags",
        "feature_2",
        "error_text",
        "run_feature",
        "make_caption",
    }

    runtime = {
        "system_prompt": None,
        "classification_prompt": None,
        "calls": {"classification": 0, "caption": 0, "hashtags": 0},
    }
    namespace = {
        "os": os,
        "re": re,
        "requests": requests,
        "st": StreamlitStub(),
    }

    def counted_chat(messages, **settings):
        system_message = messages[0]["content"] if messages else ""
        if system_message == runtime["classification_prompt"]:
            runtime["calls"]["classification"] += 1
        elif system_message == runtime["system_prompt"]:
            runtime["calls"]["caption"] += 1
        else:
            runtime["calls"]["hashtags"] += 1
        return solar_chat(messages, **settings)

    namespace["chat"] = counted_chat
    selected_nodes = []
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {target.id for target in targets if isinstance(target, ast.Name)}
            if names & needed_assignments:
                selected_nodes.append(node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in needed_functions:
                selected_nodes.append(node)

    module = ast.fix_missing_locations(ast.Module(body=selected_nodes, type_ignores=[]))
    exec(compile(module, str(APP_PATH), "exec"), namespace)
    runtime["system_prompt"] = namespace["SYSTEM_PROMPT"]
    runtime["classification_prompt"] = namespace["POST_CONTENT_GATE_PROMPT"]
    return namespace, runtime


def inspect_result(case, generated_text, calls, app_functions):
    if not generated_text:
        return {
            "body_sentence_count": 0,
            "body_word_count": 0,
            "source_word_count": len(case["text"].split()),
            "link_lines": [],
            "hashtag_count": 0,
            "hashtag_tags": [],
            "function_calls": calls,
        }

    url_pattern = app_functions["URL_TOKEN"]
    hashtag_pattern = app_functions["HASHTAG_TOKEN"]
    lines = generated_text.splitlines()
    body_lines = []
    link_lines = []
    for line in lines:
        stripped = line.strip()
        if url_pattern.search(line):
            link_lines.append(stripped)
            continue
        words = stripped.split()
        if words and all(word.startswith("#") for word in words):
            continue
        body_lines.append(line)
    body = "\n".join(body_lines).strip()
    body = re.sub(r"\n{3,}", "\n\n", body)
    hashtags = app_functions["parse_hashtags"](generated_text)
    expected_links, _ = app_functions["extract_post_links"](case["text"])
    return {
        "body_sentence_count": len(app_functions["split_sentences"](body)),
        "body_word_count": len(body.split()),
        "source_word_count": len(case["text"].split()),
        "body_paragraph_count": len([part for part in re.split(r"\n\s*\n", body) if part.strip()]),
        "link_lines": link_lines,
        "expected_links": expected_links,
        "hashtag_count": len(hashtags),
        "hashtag_tags": hashtags,
        "function_calls": calls,
    }


def judge_with_solar(case, generated_text, calls, facts):
    system_prompt = (
        "너는 요구사항 기반 테스트 판정자다. 제공된 확인할 점과 app.py 기능 함수의 실제 결과만 근거로 판정한다. "
        "정량 기준은 함께 제공된 확인값을 우선 사용하고, 의미 기준은 원문과 결과를 비교한다. "
        "모든 확인 기준을 충족하면 예, 하나라도 어기면 아니요라고 판정한다. "
        "다른 설명 없이 정확히 한 줄로 '예 | 근거 한 줄' 또는 '아니요 | 근거 한 줄' 형식으로 답한다."
    )
    user_prompt = (
        f"테스트 입력 이름: {case['name']}\n"
        f"확인할 점: {case['criteria']}\n"
        f"원문 입력:\n{case['text']}\n"
        f"app.py 기능 함수의 전체 결과:\n{generated_text or '(결과 없음)'}\n"
        f"결과에서 계산한 확인값(JSON): {facts}\n"
        f"기능 호출 수(JSON): {calls}\n"
        "확인값은 본문에서 링크와 해시태그 행을 제외해 계산했습니다. 측정된 문장 수·어절 수·링크·태그 수를 무시하지 말고, 근거 한 줄에 실제 값을 포함하세요."
    )
    response = solar_chat(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        model=MODEL,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )
    raw = response["choices"][0]["message"]["content"].strip()
    first_line = next((line.strip() for line in raw.splitlines() if line.strip()), "")
    first_line = re.sub(r"^`+|`+$", "", first_line)
    match = re.match(r"^(?:판정\s*[:：]\s*)?(예|아니요)\s*(?:[|:：-]\s*)?(.*)$", first_line)
    if not match:
        return "판정 불가", "Solar 판정 응답 형식을 확인할 수 없음"
    judgment = match.group(1)
    evidence = match.group(2).strip() or "근거가 비어 있음"
    return judgment, evidence


def markdown_cell(value):
    return re.sub(r"\s+", " ", str(value)).replace("|", "/").strip()


def main():
    load_dotenv(ROOT / ".env", override=True)
    if not os.getenv("UPSTAGE_API_KEY"):
        raise RuntimeError("실행 설정이 없어 Solar 테스트를 시작할 수 없습니다.")

    app_functions, runtime = load_app_functions()
    results = []
    for case in TEST_CASES:
        runtime["calls"] = {"classification": 0, "caption": 0, "hashtags": 0}
        result = app_functions["make_caption"](
            case["text"], case["length"], case["style"]
        )
        generated_text = result["text"] if result else ""
        calls = dict(runtime["calls"])
        facts = inspect_result(case, generated_text, calls, app_functions)
        judgment, evidence = judge_with_solar(case, generated_text, calls, facts)
        results.append(
            {
                "input": case["name"],
                "judgment": judgment,
                "evidence": evidence,
            }
        )

    timestamp = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M:%S KST")
    table_lines = [
        "| 입력 | 판정 | 근거 |",
        "|---|---|---|",
    ]
    for result in results:
        table_lines.append(
            "| "
            + " | ".join(
                markdown_cell(result[key])
                for key in ("input", "judgment", "evidence")
            )
            + " |"
        )
    table = "\n".join(table_lines)
    print(f"실행 시각: {timestamp}\n{table}")

    if not LOG_PATH.exists():
        LOG_PATH.write_text("# 테스트 실행 기록\n", encoding="utf-8")
    with LOG_PATH.open("a", encoding="utf-8", newline="\n") as log_file:
        log_file.write(f"\n## 실행 시각: {timestamp}\n\n{table}\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"테스트 실행 실패: {type(error).__name__}")
        raise SystemExit(1)
