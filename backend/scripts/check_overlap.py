"""Проверка текстов каталога на совпадения с источниками.

Скачивает страницы из полей sources и price.source_url и ищет в описаниях и советах
фразы из N и более слов подряд, которые есть на этих страницах.

    python scripts/check_overlap.py            # N = 6
    python scripts/check_overlap.py 5 page.html  # свой порог и дополнительные сохранённые страницы

Совпадение не всегда нарушение: названия музеев и даты повторяются везде. Смотрите на длинные
фрагменты связного текста: их нужно переписать своими словами.
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.catalog import get_catalog  # noqa: E402

WORD = re.compile(r"[a-zа-я0-9]+")


def words(text: str) -> list[str]:
    return WORD.findall(text.lower().replace("ё", "е"))


def page_words(raw: str) -> list[str]:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    return words(html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    extra = [Path(p) for p in sys.argv[2:]]
    cat = get_catalog()
    entities = [*cat.places, *cat.hotels, *cat.restaurants]
    urls = sorted({u for e in entities for u in (e.sources or [])}
                  | {str(e.price.source_url) for e in entities if getattr(e, "price", None) and e.price.source_url})
    grams: dict[tuple[str, ...], set[str]] = {}

    def add(name: str, w: list[str]) -> None:
        for k in range(len(w) - n + 1):
            grams.setdefault(tuple(w[k:k + n]), set()).add(name)

    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": "UlyanovskGuide-copycheck/1.0"}) as client:
        for u in urls:
            try:
                r = client.get(u)
                r.raise_for_status()
            except httpx.HTTPError as exc:
                print(f"! не скачалось: {u} ({type(exc).__name__})")
                continue
            add(u, page_words(r.text))
    for p in extra:
        add(p.name, page_words(p.read_text(encoding="utf-8", errors="ignore")))

    found = 0
    for e in entities:
        for field in ("description", "tip"):
            text = getattr(e, field, None)
            if not text:
                continue
            w = words(text)
            hit = [False] * len(w)
            where: set[str] = set()
            for k in range(len(w) - n + 1):
                g = tuple(w[k:k + n])
                if g in grams:
                    where |= grams[g]
                    hit[k:k + n] = [True] * n
            if any(hit):
                found += 1
                spans = re.findall(r"\S+(?: \S+)*", " ".join(x if h else "|" for x, h in zip(w, hit)).replace("|", "\n"))
                print(f"{e.id}.{field}: {sum(hit)}/{len(w)} слов совпадает -> {', '.join(sorted(where))}")
                for s in spans:
                    if s.strip():
                        print(f"    «{s.strip()}»")
    print(f"Проверено записей: {len(entities)}, источников: {len(urls) + len(extra)}, совпадений: {found}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
