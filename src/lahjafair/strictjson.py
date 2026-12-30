"""Strict JSON text decoding for every LahjaFair text door (0.8.0).

The 0.3.0-0.7.0 contracts validate the parsed dict, but plain
``json.loads`` silently last-wins duplicate keys and accepts the
non-standard ``NaN``/``Infinity`` tokens: measured on 0.7.0, a gate
candidate file carrying duplicate ``demo|*|MAG`` keys turned a -20 pt
MAG collapse into a PASS. ``loads_json_strict`` refuses, by name,
duplicate keys at any depth, NaN/Infinity constants, float overflow
(``1e999``), oversized integers, deep nesting, invalid UTF-8 and
malformed JSON. Identical-value duplicates are refused too: a file
that says the same key twice does not have one honest reading.
"""
import json
import math


class StrictJSONError(ValueError):
    """JSON text cannot be read honestly; the message names the defect."""


def _no_duplicates(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise StrictJSONError(
                f"duplicate JSON key {key!r}; refusing to guess which "
                f"value was meant (plain json.loads would silently "
                f"keep the last)")
        obj[key] = value
    return obj


def _no_constant(name):
    raise StrictJSONError(
        f"non-standard JSON constant {name!r} is not allowed; "
        f"use a finite number or null")


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise StrictJSONError(
            f"JSON number {text!r} overflows to a non-finite value")
    return value


def _bounded_int(text):
    if len(text.lstrip("-")) > 4300:
        raise StrictJSONError(
            f"JSON integer with {len(text.lstrip('-'))} digits is "
            f"oversized; refusing it by name")
    return int(text)


def loads_json_strict(text, source="JSON"):
    """Decode JSON text (str or bytes) or raise StrictJSONError."""
    if isinstance(text, (bytes, bytearray)):
        try:
            text = bytes(text).decode("utf-8")
        except UnicodeDecodeError as e:
            raise StrictJSONError(f"{source}: invalid UTF-8 ({e})") from e
    try:
        return json.loads(
            text,
            object_pairs_hook=_no_duplicates,
            parse_constant=_no_constant,
            parse_float=_finite_float,
            parse_int=_bounded_int,
        )
    except StrictJSONError as e:
        raise StrictJSONError(f"{source}: {e}") from e
    except RecursionError as e:
        raise StrictJSONError(
            f"{source}: JSON nesting too deep to read safely") from e
    except ValueError as e:  # JSONDecodeError and friends
        raise StrictJSONError(f"{source}: malformed JSON ({e})") from e
