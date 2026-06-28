import json
import os
import re
import ssl
import urllib.error
import urllib.request
from typing import Any

from dotenv import load_dotenv

try:
    import certifi
    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _SSL_CONTEXT = ssl.create_default_context()


load_dotenv()


def _book_to_dict(book: Any) -> dict:
    if isinstance(book, dict):
        return book
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "category": book.category,
        "description": book.description,
        "highlights": getattr(book, "highlights", ""),
        "suitable_for": getattr(book, "suitable_for", ""),
        "learning_advice": getattr(book, "learning_advice", ""),
        "difficulty": getattr(book, "difficulty", "入门"),
        "available_count": book.available_count,
        "borrow_count": book.borrow_count,
    }


def _mock_recommendations(context: str, books: list, history_titles: set | None = None) -> list[dict]:
    """离线推荐：关键词匹配 + 热度排序，确保无 API Key 时也可演示。"""
    history_titles = history_titles or set()
    source = [_book_to_dict(book) for book in books]
    keyword_map = {
        "python": ["python", "编程", "fastapi", "软件开发"],
        "人工智能": ["人工智能", "机器学习", "深度学习", "ai"],
        "机器学习": ["机器学习", "人工智能", "算法", "数据"],
        "深度学习": ["深度学习", "人工智能", "机器学习"],
        "前端": ["前端", "web", "javascript", "html", "css"],
        "数据库": ["数据库", "sql", "数据"],
        "网络": ["网络", "计算机网络"],
        "算法": ["算法", "数据结构"],
        "linux": ["linux", "操作系统"],
        "职业": ["职业", "规划", "就业"],
        "测试": ["测试", "质量"],
    }
    lowered = context.lower()
    expanded = set(re.findall(r"[\w\u4e00-\u9fff]+", lowered))
    for key, values in keyword_map.items():
        if key in lowered:
            expanded.update(values)

    def score(book: dict) -> float:
        text = " ".join(
            [book.get("title", ""), book.get("category", ""), book.get("description", "")]
        ).lower()
        matched = sum(3 if word in book.get("title", "").lower() else 1 for word in expanded if word in text)
        available_bonus = 2 if book.get("available_count", 0) > 0 else 0
        history_penalty = -100 if book.get("title") in history_titles else 0
        return matched + available_bonus + min(book.get("borrow_count", 0), 10) * 0.1 + history_penalty

    ranked = sorted(source, key=score, reverse=True)
    candidates = [book for book in ranked if book.get("title") not in history_titles][:5]
    results = []
    for index, book in enumerate(candidates, 1):
        category = book.get("category", "综合")
        results.append(
            {
                "book_id": book.get("id"),
                "title": book["title"],
                "reason": f"该书与您的学习方向匹配，内容聚焦{category}，适合作为第{index}阶段的阅读材料。",
                "audience": f"希望系统学习{category}知识的在校学生和入门学习者。",
                "advice": "建议先浏览目录建立知识框架，再按章节完成示例或练习，并整理个人学习笔记。",
            }
        )
    return results


def _call_deepseek(prompt: str) -> list[dict] | None:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        return None

    payload = {
        "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是校园图书推荐助手。只从提供的图书库中推荐3到5本书。"
                    "只输出JSON数组，每项包含book_id、title、reason、audience、advice。"
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.6,
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions"),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=25, context=_SSL_CONTEXT) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"].strip()
        content = re.sub(r"^```(?:json)?|```$", "", content, flags=re.MULTILINE).strip()
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            parsed = parsed.get("recommendations") or parsed.get("books") or parsed.get("result")
        return parsed if isinstance(parsed, list) else None
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError):
        return None


def recommend_books_by_interest(user_interest, books):
    book_data = [_book_to_dict(book) for book in books]
    prompt = (
        f"用户兴趣、专业方向和学习目标：{user_interest}\n"
        f"可选图书库：{json.dumps(book_data, ensure_ascii=False)}"
    )
    return _call_deepseek(prompt) or _mock_recommendations(user_interest, books)


def recommend_books_by_history(history_books, books):
    history = [_book_to_dict(book) for book in history_books]
    history_titles = {book["title"] for book in history}
    context = "、".join(history_titles)
    prompt = (
        f"用户历史借阅：{json.dumps(history, ensure_ascii=False)}\n"
        f"请推荐相似或进阶图书，不要重复已借阅图书。\n"
        f"可选图书库：{json.dumps([_book_to_dict(book) for book in books], ensure_ascii=False)}"
    )
    return _call_deepseek(prompt) or _mock_recommendations(
        context, books, history_titles=history_titles
    )


def _local_library_chat(message: str, books: list) -> dict:
    """本地对话降级：围绕馆藏检索并返回可点击图书链接。"""
    source = [_book_to_dict(book) for book in books]
    recommendations = _mock_recommendations(message, source)[:4]
    lowered = message.lower()

    exact_matches = [
        book for book in source
        if book["title"].lower() in lowered
        or any(token and token in book["title"].lower() for token in re.findall(r"[\w\u4e00-\u9fff]{2,}", lowered))
    ]
    if exact_matches:
        selected = exact_matches[:4]
        recommendations = [
            {
                "book_id": book["id"],
                "title": book["title"],
                "reason": book.get("description", ""),
                "audience": book.get("suitable_for", "在校学生"),
                "advice": book.get("learning_advice", "建议结合目录制定阅读计划。"),
            }
            for book in selected
        ]

    if any(word in lowered for word in ("你好", "嗨", "hello", "你是谁")):
        answer = "你好，我是书伴AI图书馆助手。我可以帮你找书、比较学习路线、查看馆藏，并推荐适合当前阶段的图书。"
    elif any(word in lowered for word in ("有库存", "能借", "可借")):
        answer = "我从当前可借馆藏中筛选了这些图书。点击书名即可查看详情和借阅。"
        recommendations = [item for item in recommendations if next(
            (book["available_count"] > 0 for book in source if book["id"] == item["book_id"]), False
        )]
    else:
        answer = "根据你的问题和本馆现有图书，我建议先查看下面几本。你也可以继续告诉我你的专业、基础和学习目标。"

    return {"answer": answer, "books": recommendations, "mode": "local"}


def chat_with_library(message: str, books: list, history: list | None = None) -> dict:
    """调用 DeepSeek 进行馆藏问答，失败时自动使用本地助手。"""
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        return _local_library_chat(message, books)

    book_data = [_book_to_dict(book) for book in books]
    compact_books = [
        {
            "id": book["id"],
            "title": book["title"],
            "author": book["author"],
            "category": book["category"],
            "difficulty": book["difficulty"],
            "available_count": book["available_count"],
            "description": book["description"],
        }
        for book in book_data
    ]
    messages = [
        {
            "role": "system",
            "content": (
                "你是“书伴AI”校园图书馆助手。只能推荐所给馆藏中的图书，不得编造。"
                "回答简洁、友好、有学习路径意识。输出严格JSON对象："
                '{"answer":"回答","book_ids":[1,2,3]}。推荐0到4本，book_ids必须来自馆藏。'
            ),
        }
    ]
    for item in (history or [])[-6:]:
        if item.get("role") in {"user", "assistant"} and item.get("content"):
            messages.append({"role": item["role"], "content": str(item["content"])[:500]})
    messages.append(
        {
            "role": "user",
            "content": f"用户问题：{message}\n当前馆藏：{json.dumps(compact_books, ensure_ascii=False)}",
        }
    )
    payload = {
        "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        "messages": messages,
        "temperature": 0.5,
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions"),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30, context=_SSL_CONTEXT) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"].strip()
        content = re.sub(r"^```(?:json)?|```$", "", content, flags=re.MULTILINE).strip()
        parsed = json.loads(content)
        ids = {int(item) for item in parsed.get("book_ids", []) if str(item).isdigit()}
        selected = [book for book in book_data if book["id"] in ids][:4]
        return {
            "answer": str(parsed.get("answer", "我为你找到了以下馆藏。")),
            "books": [
                {
                    "book_id": book["id"],
                    "title": book["title"],
                    "reason": book["description"],
                    "audience": book["suitable_for"],
                    "advice": book["learning_advice"],
                }
                for book in selected
            ],
            "mode": "deepseek",
        }
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError):
        result = _local_library_chat(message, books)
        result["answer"] += "（DeepSeek 暂时不可用，已切换为本地馆藏推荐。）"
        return result
