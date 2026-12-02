"""Read WoW SavedVariables files (the subset WoW writes: tables, strings,
numbers, booleans, nil and "-- [n]" comments)."""

import re

_NUMBER = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|-?inf|-?nan", re.I)
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "\n": "\n", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}


class LuaError(ValueError):
    pass


class _Parser:
    def __init__(self, text):
        self.s = text
        self.i = 0

    def ws(self):
        s, n = self.s, len(self.s)
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n,;":
                self.i += 1
            elif s.startswith("--", self.i):
                if s.startswith("--[[", self.i):
                    end = s.find("]]", self.i)
                    self.i = n if end < 0 else end + 2
                else:
                    end = s.find("\n", self.i)
                    self.i = n if end < 0 else end + 1
            else:
                break

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def expect(self, ch):
        if self.peek() != ch:
            raise LuaError(f"expected {ch!r} at {self.i}")
        self.i += 1

    def string(self):
        quote = self.s[self.i]
        self.i += 1
        out = []
        s = self.s
        while True:
            if self.i >= len(s):
                raise LuaError("unterminated string")
            c = s[self.i]
            if c == quote:
                self.i += 1
                return "".join(out)
            if c == "\\":
                self.i += 1
                e = s[self.i]
                if e.isdigit():
                    m = re.match(r"\d{1,3}", s[self.i:])
                    out.append(chr(int(m.group())))
                    self.i += len(m.group())
                    continue
                out.append(_ESCAPES.get(e, e))
                self.i += 1
                continue
            out.append(c)
            self.i += 1

    def value(self):
        c = self.peek()
        if not c:
            raise LuaError("unexpected end of file")
        if c == "{":
            return self.table()
        if c in "\"'":
            return self.string()
        m = _NAME.match(self.s, self.i)
        if m and m.group() in ("true", "false", "nil"):
            self.i = m.end()
            return {"true": True, "false": False, "nil": None}[m.group()]
        m = _NUMBER.match(self.s, self.i)
        if m:
            self.i = m.end()
            txt = m.group()
            try:
                return int(txt)
            except ValueError:
                return float(txt)
        raise LuaError(f"unexpected {c!r} at {self.i}")

    def table(self):
        self.expect("{")
        result, arr = {}, []
        while True:
            c = self.peek()
            if c == "}":
                self.i += 1
                break
            if c == "[":
                self.i += 1
                key = self.value()
                self.expect("]")
                self.expect("=")
                result[key] = self.value()
            else:
                m = _NAME.match(self.s, self.i)
                after = m and self.s[m.end():].lstrip()
                if m and m.group() not in ("true", "false", "nil") and after.startswith("=") and not after.startswith("=="):
                    self.i = m.end()
                    self.expect("=")
                    result[m.group()] = self.value()
                else:
                    arr.append(self.value())
        if arr and not result:
            return arr
        for n, v in enumerate(arr, 1):
            result[n] = v
        return result


def parse_saved_variables(text):
    """Returns {global name: value} for a SavedVariables file."""
    p = _Parser(text.lstrip("﻿"))
    out = {}
    while p.peek():
        m = _NAME.match(p.s, p.i)
        if not m:
            raise LuaError(f"expected a variable name at {p.i}")
        p.i = m.end()
        p.expect("=")
        out[m.group()] = p.value()
    return out
