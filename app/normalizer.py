from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Iterable

logger = logging.getLogger(__name__)


def _normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())


TITLE_KEYS = {
    "title",
    "name",
    "productname",
    "caption",
    "label",
    "displayname",
}
IMAGE_KEYS = {
    "image",
    "imageurl",
    "imageuri",
    "imagehref",
    "img",
    "picture",
    "photo",
    "thumbnail",
    "mainimage",
    "preview",
    "link",
}
PRICE_KEYS = {
    "price",
    "currentprice",
    "offerprice",
    "amount",
    "value",
    "finalprice",
    "cost",
}
ORIGINAL_PRICE_KEYS = {
    "originalprice",
    "oldprice",
    "baseprice",
    "regularprice",
    "listprice",
    "wasprice",
}

PRICE_STYLE_MARKERS = {"price", "saleprice", "cardprice"}
ORIGINAL_PRICE_STYLE_MARKERS = {"originalprice", "oldprice", "regularprice"}
MARKER_KEYS = {"id", "type", "field", "code", "key"}


@dataclass
class NormalizedProduct:
    title: str
    image_url: str | None = None
    price: float | None = None
    original_price: float | None = None


class ProductNormalizer:
    def __init__(self) -> None:
        self._title_fallback_counter = 0
        self._seen_signatures: set[tuple[str, float | None, str | None]] = set()

    def normalize(self, payload: Any) -> list[NormalizedProduct]:
        self._title_fallback_counter = 0
        self._seen_signatures.clear()
        results: list[NormalizedProduct] = []
        self._walk(payload, results, depth=0)
        return results

    def _walk(self, node: Any, results: list[NormalizedProduct], depth: int) -> None:
        if depth > 30:  # страховка от чрезмерно глубокой вложенности
            return
        if isinstance(node, dict):
            if self._has_product_clues(node):
                product = self._build_product(node)
                if product and self._register(product):
                    results.append(product)
            for value in node.values():
                self._walk(value, results, depth + 1)
        elif isinstance(node, list):
            for item in node:
                self._walk(item, results, depth + 1)
        elif isinstance(node, str) and node and node[0] in ("{", "["):
            parsed = self._maybe_parse_json(node)
            if parsed is not None:
                self._walk(parsed, results, depth + 1)

    def _register(self, product: NormalizedProduct) -> bool:
        signature = (product.title.lower(), product.price, product.image_url)
        if signature in self._seen_signatures:
            return False
        self._seen_signatures.add(signature)
        return True

    def _build_product(self, node: dict[str, Any]) -> NormalizedProduct | None:
        title = self._find_title(node)
        image_url = self._find_image(node)
        price = self._find_price(node)
        original_price = self._find_original_price(node)
        has_main_state = isinstance(node.get("mainState"), list)

        if title and len(title) > 250:
            title = None
        if title and self._looks_like_url(title):
            title = None
        if title and not self._is_meaningful_title(title):
            title = None

        signal_score = sum(
            1
            for candidate in (
                bool(title),
                price is not None,
                bool(image_url),
                original_price is not None,
            )
            if candidate
        )

        if price is None and original_price is None and not has_main_state:
            return None
        if price is not None and not (has_main_state or image_url or "sku" in node):
            return None
        if signal_score < 2:
            return None
        if not (price is not None or image_url):
            return None
        if not (title or image_url):
            return None
        if not title:
            self._title_fallback_counter += 1
            title = f"Неизвестный товар {self._title_fallback_counter}"
        return NormalizedProduct(
            title=title,
            image_url=image_url,
            price=price,
            original_price=original_price,
        )

    def _find_title(self, node: dict[str, Any]) -> str | None:
        from_state = self._extract_title_from_main_state(node)
        if from_state:
            return from_state
        found = self._search_by_marker(node, TITLE_KEYS)
        if found:
            cleaned = self._clean_text(found)
            if cleaned and self._is_meaningful_title(cleaned):
                return cleaned
        found = self._search_by_synonyms(node, TITLE_KEYS, prefer_string=True)
        if found:
            cleaned = self._clean_text(found)
            if cleaned and self._is_meaningful_title(cleaned):
                return cleaned
        fallback = self._search_longest_string(node, min_length=12, skip_urls=True)
        fallback = self._clean_text(fallback) if fallback else None
        if fallback and self._is_meaningful_title(fallback):
            return fallback
        return None

    def _find_image(self, node: dict[str, Any]) -> str | None:
        url = self._search_by_synonyms(node, IMAGE_KEYS, prefer_url=True)
        if url:
            return url
        return self._search_first_url(node)

    def _find_price(self, node: dict[str, Any]) -> float | None:
        value = self._search_by_synonyms(node, PRICE_KEYS, prefer_numeric=True)
        if value is not None:
            return value
        value = self._search_by_style_marker(node, PRICE_STYLE_MARKERS)
        if value is not None:
            return value
        return self._search_currency_like(node)

    def _find_original_price(self, node: dict[str, Any]) -> float | None:
        value = self._search_by_synonyms(node, ORIGINAL_PRICE_KEYS, prefer_numeric=True)
        if value is not None:
            return value
        return self._search_by_style_marker(node, ORIGINAL_PRICE_STYLE_MARKERS)

    def _search_by_synonyms(
        self,
        node: Any,
        synonyms: set[str],
        prefer_numeric: bool = False,
        prefer_url: bool = False,
        prefer_string: bool = False,
    ) -> Any | None:
        stack: list[Any] = [node]
        normalized_synonyms = {_normalize_key(key) for key in synonyms}

        while stack:
            current = stack.pop()
            if isinstance(current, dict):
                for key, value in current.items():
                    if isinstance(key, str) and _normalize_key(key) in normalized_synonyms:
                        extracted = self._extract_value(
                            value,
                            prefer_numeric=prefer_numeric,
                            prefer_url=prefer_url,
                            prefer_string=prefer_string,
                        )
                        if extracted is not None:
                            return extracted
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(current, list):
                stack.extend(current)
        return None

    def _search_by_marker(self, node: Any, synonyms: set[str]) -> str | None:
        normalized_synonyms = {_normalize_key(key) for key in synonyms}
        stack: list[Any] = [node]

        while stack:
            current = stack.pop()
            if isinstance(current, dict):
                marker_value = None
                for key, value in current.items():
                    if (
                        isinstance(key, str)
                        and key in MARKER_KEYS
                        and isinstance(value, str)
                        and _normalize_key(value) in normalized_synonyms
                    ):
                        marker_value = value
                        break
                if marker_value:
                    for candidate_key in ("text", "value", "label", "title", "name"):
                        if candidate_key in current:
                            extracted = self._extract_value(
                                current[candidate_key], prefer_string=True
                            )
                            if isinstance(extracted, str) and len(extracted.strip()) >= 4:
                                return extracted
                    for nested_value in current.values():
                        extracted = self._extract_value(
                            nested_value, prefer_string=True, prefer_url=False
                        )
                        if isinstance(extracted, str) and len(extracted.strip()) >= 4:
                            return extracted
                for value in current.values():
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(current, list):
                stack.extend(current)
        return None

    def _search_by_style_marker(self, node: Any, styles: set[str]) -> float | None:
        target_styles = {_normalize_key(style) for style in styles}
        stack: list[Any] = [node]

        while stack:
            current = stack.pop()
            if isinstance(current, dict):
                style_value = current.get("textStyle") or current.get("styleType")
                if isinstance(style_value, str) and _normalize_key(style_value) in target_styles:
                    text_candidate = current.get("text") or current.get("value")
                    parsed = self._extract_value(text_candidate, prefer_numeric=True)
                    if parsed is not None:
                        return parsed
                for value in current.values():
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(current, list):
                stack.extend(current)
        return None

    def _search_longest_string(
        self, node: Any, min_length: int = 0, max_length: int = 200, skip_urls: bool = False
    ) -> str | None:
        longest: str | None = None
        stack: list[Any] = [node]
        while stack:
            current = stack.pop()
            if isinstance(current, dict):
                for value in current.values():
                    if (
                        isinstance(value, str)
                        and len(value) >= min_length
                        and len(value) <= max_length
                        and (not skip_urls or not self._looks_like_url(value))
                    ):
                        if not longest or len(value) > len(longest):
                            longest = value
                    elif isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(current, list):
                stack.extend(current)
        return longest

    def _search_first_url(self, node: Any) -> str | None:
        stack: list[Any] = [node]
        while stack:
            current = stack.pop()
            if isinstance(current, dict):
                for value in current.values():
                    if isinstance(value, str) and self._looks_like_url(value):
                        return value
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(current, list):
                stack.extend(current)
        return None

    def _search_currency_like(self, node: Any) -> float | None:
        stack: list[Any] = [node]
        while stack:
            current = stack.pop()
            if isinstance(current, dict):
                for value in current.values():
                    if isinstance(value, (dict, list)):
                        stack.append(value)
                    elif isinstance(value, str) and self._looks_like_price_text(value):
                        parsed = self._parse_price(value)
                        if parsed is not None:
                            return parsed
            elif isinstance(current, list):
                stack.extend(current)
        return None

    def _extract_value(
        self,
        value: Any,
        prefer_numeric: bool = False,
        prefer_url: bool = False,
        prefer_string: bool = False,
    ) -> Any | None:
        if value is None:
            return None
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            if prefer_numeric:
                return float(value)
            return value
        if isinstance(value, str):
            if prefer_numeric:
                return self._parse_price(value)
            if prefer_url:
                return value if self._looks_like_url(value) else None
            if prefer_string:
                return value
            return value
        if isinstance(value, dict):
            for nested_key in ("text", "value", "amount", "raw", "link", "url", "href"):
                if nested_key in value:
                    nested_value = self._extract_value(
                        value[nested_key],
                        prefer_numeric=prefer_numeric,
                        prefer_url=prefer_url,
                        prefer_string=prefer_string,
                    )
                    if nested_value is not None:
                        return nested_value
            for nested in value.values():
                nested_value = self._extract_value(
                    nested,
                    prefer_numeric=prefer_numeric,
                    prefer_url=prefer_url,
                    prefer_string=prefer_string,
                )
                if nested_value is not None:
                    return nested_value
        if isinstance(value, list):
            for item in value:
                nested_value = self._extract_value(
                    item,
                    prefer_numeric=prefer_numeric,
                    prefer_url=prefer_url,
                    prefer_string=prefer_string,
                )
                if nested_value is not None:
                    return nested_value
        return None

    def _looks_like_price_text(self, value: str) -> bool:
        lowered = value.lower()
        if any(symbol in lowered for symbol in ("₽", "руб", "eur", "usd", "$", "€")):
            return True
        return bool(re.search(r"\d[\s\u00a0\u202f]\d{3}", lowered))

    def _clean_text(self, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = re.sub(r"<[^>]+>", "", value).strip()
        return cleaned or None

    def _is_meaningful_title(self, text: str | None) -> bool:
        if not text:
            return False
        stripped = text.strip()
        if len(stripped) < 6:
            return False
        word_groups = re.findall(r"[A-Za-zА-Яа-я]{2,}", stripped)
        if " " in stripped:
            return bool(word_groups)
        if re.search(r"[\\d_/]", stripped):
            return False
        return len(stripped) >= 4

    def _parse_price(self, value: str) -> float | None:
        clean = (
            value.replace("\u00a0", "")
            .replace("\u202f", "")
            .replace("\u2009", "")
            .replace(" ", "")
        )
        clean = clean.replace("руб", "").replace("₽", "").replace("р.", "").replace("$", "")
        clean = clean.replace("€", "")
        clean = re.sub(r"[^\d,.-]", "", clean)
        if not clean:
            return None
        if clean.count(",") == 1 and clean.count(".") == 0:
            clean = clean.replace(",", ".")
        else:
            clean = clean.replace(",", "")
        try:
            return float(clean)
        except ValueError:
            return None

    def _looks_like_url(self, value: str) -> bool:
        return value.startswith("http://") or value.startswith("https://")

    def _maybe_parse_json(self, value: str) -> Any | None:
        try:
            return json.loads(value)
        except Exception:
            return None

    def _has_product_clues(self, node: dict[str, Any]) -> bool:
        normalized_keys = {_normalize_key(key) for key in node.keys() if isinstance(key, str)}
        clue_keys = TITLE_KEYS | IMAGE_KEYS | PRICE_KEYS | ORIGINAL_PRICE_KEYS | {"mainstate", "sku"}
        if "mainState" in node or "sku" in node:
            return True
        has_title_key = bool(normalized_keys & TITLE_KEYS)
        has_price_key = bool(normalized_keys & PRICE_KEYS)
        has_image_key = bool(normalized_keys & IMAGE_KEYS)

        if not has_price_key:
            has_price_key = any(
                isinstance(value, dict)
                and {_normalize_key(k) for k in value.keys() if isinstance(k, str)} & PRICE_KEYS
                for value in node.values()
            )
        if not has_image_key:
            has_image_key = any(
                isinstance(value, dict)
                and {_normalize_key(k) for k in value.keys() if isinstance(k, str)} & IMAGE_KEYS
                for value in node.values()
            )
        signals = sum(bool(flag) for flag in (has_title_key, has_price_key, has_image_key))
        return signals >= 2

    def _extract_title_from_main_state(self, node: dict[str, Any]) -> str | None:
        main_state = node.get("mainState")
        if not isinstance(main_state, list):
            return None

        for entry in main_state:
            if not isinstance(entry, dict):
                continue
            if entry.get("id") == "name":
                text_atom = entry.get("textAtom")
                if isinstance(text_atom, dict):
                    cleaned = self._clean_text(text_atom.get("text"))
                    if self._is_meaningful_title(cleaned):
                        return cleaned

        for entry in main_state:
            if not isinstance(entry, dict):
                continue
            text_atom = entry.get("textAtom")
            if isinstance(text_atom, dict):
                cleaned = self._clean_text(text_atom.get("text"))
                if self._is_meaningful_title(cleaned):
                    return cleaned
        return None


def normalize_products(payload: Any) -> list[NormalizedProduct]:
    normalizer = ProductNormalizer()
    return normalizer.normalize(payload)
