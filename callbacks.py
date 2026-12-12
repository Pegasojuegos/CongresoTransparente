"""Stable, compact callback-data encoding for Telegram inline keyboards."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re


@dataclass(frozen=True)
class CallbackData:
    action: str
    args: tuple[str, ...] = ()


_CALLBACK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("home", re.compile(r"m:home")),
    ("search", re.compile(r"m:search")),
    ("deputy_search", re.compile(r"m:deputies")),
    ("alerts", re.compile(r"m:alerts")),
    ("glossary", re.compile(r"m:glossary")),
    ("law_menu", re.compile(r"l:menu")),
    ("law_list", re.compile(r"l:list:(all|dec|ley|lo):(\d+)")),
    ("law_item", re.compile(r"l:item:(\d+)")),
    ("law_full_title", re.compile(r"l:full:(\d+)")),
    ("law_explanation", re.compile(r"l:exp:(\d+)")),
    ("law_request", re.compile(r"l:req:(\d+)")),
    ("law_votes", re.compile(r"l:votes:(\d+)")),
    ("vote_menu", re.compile(r"v:menu")),
    ("vote_list", re.compile(r"v:list:(\d+)")),
    ("vote_item", re.compile(r"v:item:(\d+)")),
    ("vote_full_title", re.compile(r"v:full:(\d+)")),
    ("vote_meaning", re.compile(r"v:meaning:(\d+)")),
    ("vote_explanation", re.compile(r"v:exp:(\d+)")),
    ("vote_request", re.compile(r"v:req:(\d+)")),
    ("explanation_report", re.compile(r"e:report:(l|v):(\d+)")),
    ("explanation_wait", re.compile(r"x:wait")),
    ("vote_groups", re.compile(r"v:grp:(\d+)")),
    ("vote_date", re.compile(r"v:date:(\d{8}):(\d+)")),
    ("vote_group", re.compile(r"v:group:(\d+):(\d+)")),
    ("vote_deputies", re.compile(r"v:dip:(\d+):(\d+):(s|n|a|x):(\d+)")),
    ("deputy_item", re.compile(r"d:item:(\d+)")),
    ("deputy_votes", re.compile(r"d:votes:(\d+):(\d+)")),
    ("deputy_filter", re.compile(r"d:f:(\d+):(s|n|a|x|t):(\d+)")),
    ("deputy_vote", re.compile(r"v:dv:(\d+):(\d+):(s|n|a|x|t):(\d+)")),
    ("deputy_vote_groups", re.compile(r"v:dg:(\d+):(\d+):(s|n|a|x|t):(\d+)")),
    ("deputy_group", re.compile(r"v:gb:(\d+):(\d+):(\d+):(s|n|a|x):(\d+)")),
    ("group_deputies", re.compile(r"v:dl:(\d+):(\d+):(\d+):(s|n|a|x):(\d+)")),
    ("group_deputy", re.compile(r"d:g:(\d+):(\d+):(\d+):(s|n|a|x):(\d+)")),
    ("norma_vote", re.compile(r"v:n:(\d+):(\d+)")),
    ("norma_other_votes", re.compile(r"v:no:(\d+):(\d+):(\d+)")),
    ("date_months", re.compile(r"d:months:(\d+)")),
    ("calendar", re.compile(r"d:cal:(\d{6})")),
    ("calendar_day", re.compile(r"d:day:(\d{8})")),
    ("help", re.compile(r"i:help")),
    ("help_detail", re.compile(r"i:help:detail")),
    ("sources", re.compile(r"i:sources")),
    ("sources_detail", re.compile(r"i:sources:detail")),
    ("follow_add", re.compile(r"f:add:(\d+)")),
    ("follow_remove", re.compile(r"f:del:(\d+)")),
    ("follow_list", re.compile(r"f:list:(\d+)")),
    ("follow_toggle", re.compile(r"f:toggle")),
    ("follow_clear", re.compile(r"f:clear")),
    ("follow_clear_confirm", re.compile(r"f:clear:yes")),
)

_ENCODERS = {name: pattern for name, pattern in _CALLBACK_PATTERNS}
_MAX_CALLBACK_INTEGER = 2**63 - 1
_MAX_CALLBACK_PAGE = 1_000_000


def codificar_callback(action: str, *args: object) -> str:
    """Encode a typed action; reject malformed payloads and Telegram overflow."""
    templates = {
        "home": "m:home",
        "search": "m:search",
        "deputy_search": "m:deputies",
        "alerts": "m:alerts",
        "glossary": "m:glossary",
        "law_menu": "l:menu",
        "law_list": "l:list:{category}:{page}",
        "law_item": "l:item:{law_id}",
        "law_full_title": "l:full:{law_id}",
        "law_explanation": "l:exp:{law_id}",
        "law_request": "l:req:{law_id}",
        "law_votes": "l:votes:{law_id}",
        "vote_menu": "v:menu",
        "vote_list": "v:list:{page}",
        "vote_item": "v:item:{vote_id}",
        "vote_full_title": "v:full:{vote_id}",
        "vote_meaning": "v:meaning:{vote_id}",
        "vote_explanation": "v:exp:{vote_id}",
        "vote_request": "v:req:{vote_id}",
        "explanation_report": "e:report:{kind}:{entity_id}",
        "explanation_wait": "x:wait",
        "vote_groups": "v:grp:{vote_id}",
        "vote_date": "v:date:{day}:{page}",
        "vote_group": "v:group:{vote_id}:{group_index}",
        "vote_deputies": "v:dip:{vote_id}:{group_index}:{sense}:{page}",
        "deputy_item": "d:item:{deputy_id}",
        "deputy_votes": "d:votes:{deputy_id}:{page}",
        "deputy_filter": "d:f:{deputy_id}:{sense}:{page}",
        "deputy_vote": "v:dv:{vote_id}:{deputy_id}:{sense}:{page}",
        "deputy_vote_groups": "v:dg:{vote_id}:{deputy_id}:{sense}:{page}",
        "deputy_group": "v:gb:{vote_id}:{group_index}:{deputy_id}:{sense}:{page}",
        "group_deputies": "v:dl:{vote_id}:{group_index}:{deputy_id}:{sense}:{page}",
        "group_deputy": "d:g:{deputy_id}:{vote_id}:{group_index}:{sense}:{page}",
        "norma_vote": "v:n:{vote_id}:{law_id}",
        "norma_other_votes": "v:no:{vote_id}:{law_id}:{deputy_id}",
        "date_months": "d:months:{page}",
        "calendar": "d:cal:{month}",
        "calendar_day": "d:day:{day}",
        "help": "i:help",
        "help_detail": "i:help:detail",
        "sources": "i:sources",
        "sources_detail": "i:sources:detail",
        "follow_add": "f:add:{law_id}",
        "follow_remove": "f:del:{law_id}",
        "follow_list": "f:list:{page}",
        "follow_toggle": "f:toggle",
        "follow_clear": "f:clear",
        "follow_clear_confirm": "f:clear:yes",
    }
    if action not in templates:
        raise ValueError(f"Acción de callback desconocida: {action}")
    fields = re.findall(r"\{([a-z_]+)\}", templates[action])
    if len(fields) != len(args):
        raise ValueError(f"Número de argumentos no válido para {action}")
    values = dict(zip(fields, map(str, args), strict=True))
    payload = templates[action].format(**values)
    if not any(pattern.fullmatch(payload) for pattern in _ENCODERS.values()):
        raise ValueError(f"Datos de callback no válidos para {action}")
    if len(payload.encode("utf-8")) > 64:
        raise ValueError("callback_data supera el máximo de 64 bytes")
    if any(
        value.isdecimal() and int(value) > _MAX_CALLBACK_INTEGER
        for value in values.values()
    ):
        raise ValueError("Valor numérico de callback no válido")
    if action == "calendar" and not 1 <= int(values["month"][4:]) <= 12:
        raise ValueError("Mes de callback no válido")
    if action == "law_list" and values["category"] not in {"all", "dec", "ley", "lo"}:
        raise ValueError("Categoría de callback no válida")
    if action == "explanation_report" and values["kind"] not in {"l", "v"}:
        raise ValueError("Tipo de informe de explicación no válido")
    if action in {"law_list", "vote_list", "date_months"} and not (
        0 <= int(values["page"]) <= _MAX_CALLBACK_PAGE
    ):
        raise ValueError("Página de callback no válida")
    if action in {
        "vote_deputies", "deputy_votes", "deputy_filter", "deputy_vote",
        "deputy_vote_groups", "deputy_group", "group_deputies", "group_deputy",
    } and not (
        0 <= int(values["page"]) <= _MAX_CALLBACK_PAGE
    ):
        raise ValueError("Página de callback no válida")
    if action == "follow_list" and not (
        0 <= int(values["page"]) <= _MAX_CALLBACK_PAGE
    ):
        raise ValueError("Página de callback no válida")
    if action in {"calendar_day", "vote_date"}:
        raw_day = values["day"]
        try:
            datetime.strptime(raw_day, "%Y%m%d")
        except ValueError as exc:
            raise ValueError("Fecha de callback no válida") from exc
    return payload


def decodificar_callback(payload: str | None) -> CallbackData | None:
    """Decode a known callback payload, returning None for invalid input."""
    if not isinstance(payload, str) or len(payload.encode("utf-8")) > 64:
        return None
    for action, pattern in _CALLBACK_PATTERNS:
        match = pattern.fullmatch(payload)
        if match:
            values = match.groups()
            try:
                if any(
                    value.isdecimal() and int(value) > _MAX_CALLBACK_INTEGER
                    for value in values
                ):
                    return None
                if action == "calendar" and not 1 <= int(values[0][4:]) <= 12:
                    return None
                if action in {"law_list", "vote_list", "date_months"} and not (
                    0 <= int(values[-1]) <= _MAX_CALLBACK_PAGE
                ):
                    return None
                if action in {
                    "vote_deputies", "deputy_votes", "deputy_filter", "deputy_vote",
                    "deputy_vote_groups", "deputy_group", "group_deputies", "group_deputy",
                } and not (
                    0 <= int(values[-1]) <= _MAX_CALLBACK_PAGE
                ):
                    return None
                if action == "follow_list" and not (
                    0 <= int(values[0]) <= _MAX_CALLBACK_PAGE
                ):
                    return None
                if action == "calendar_day":
                    datetime.strptime(values[0], "%Y%m%d")
                if action == "vote_date":
                    datetime.strptime(values[0], "%Y%m%d")
            except ValueError:
                return None
            return CallbackData(action, values)
    return None
