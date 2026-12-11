#!/usr/bin/env python3
"""跨文件类型共享的暴力测试。

每个用例是一个独立的小项目，跑 `sigilc --build` 后比对预期：
  ok       应当编译链接成功
  conflict 应当报 cross-file type conflict

用法：python tools/brutal_xfile.py [-v]
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIGILC = os.path.join(ROOT, "sigilc.py")
WORK = os.path.join(ROOT, "artifacts", "brutal_xfile")

MAIN0 = "i4 main(v.) {\n    r; 0;\n}\n"


def main_call(expr="add(2, 3)"):
    return f"i4 main(v.) {{\n    o! i4 n m, {expr};\n    r; n;\n}}\n"


CASES = [
    ("01 一方定义一方使用", {
        "a.sigil": "s{ Vec2 { i4 x; i4 y; };\n" + MAIN0,
        "b.sigil": "i4 use(p* Vec2 v) {\n    r; v->x;\n}\n",
    }, "ok"),

    ("02 两边定义相同（空白不同）", {
        "a.sigil": "s{ Vec2 { i4 x; i4 y; };\n" + MAIN0,
        "b.sigil": "s{ Vec2 {    i4 x;     i4 y;   };\n",
    }, "ok"),

    ("03 两边定义相同但一方有注释", {
        "a.sigil": "s{ Vec2 { i4 x; i4 y; };\n" + MAIN0,
        "b.sigil": "s{ Vec2 { /* same shape */ i4 x; i4 y; };\n",
    }, "ok"),

    ("04 字段顺序不同", {
        "a.sigil": "s{ Vec2 { i4 x; i4 y; };\n" + MAIN0,
        "b.sigil": "s{ Vec2 { i4 y; i4 x; };\n",
    }, "conflict"),

    ("05 字段类型不同", {
        "a.sigil": "s{ Vec2 { i4 x; i4 y; };\n" + MAIN0,
        "b.sigil": "s{ Vec2 { u4 x; i4 y; };\n",
    }, "conflict"),

    ("06 三层嵌套 三文件", {
        "a.sigil": "s{ Inner { i4 v; };\n",
        "b.sigil": "s{ Outer { Inner in; i4 tag; };\n",
        "c.sigil": "i4 main(v.) {\n    o! Outer o;\n    o.in.v m, 7;\n    r; o.in.v;\n}\n",
    }, "ok"),

    ("07 深链 A->B->C->D", {
        "a.sigil": "s{ D { i4 d; };\n",
        "b.sigil": "s{ C { D d; };\n",
        "c.sigil": "s{ B { C c; };\n",
        "d.sigil": "s{ A { B b; };\n" + MAIN0,
    }, "ok"),

    ("08 菱形 D<-B,C<-A", {
        "a.sigil": "s{ D { i4 d; };\n",
        "b.sigil": "s{ B { D d; };\n",
        "c.sigil": "s{ C { D d; };\n",
        "d.sigil": "s{ A { B b; C c; };\n" + MAIN0,
    }, "ok"),

    ("09 自引用 struct", {
        "a.sigil": "s{ Node { i4 v; p* Node next; };\n" + MAIN0,
    }, "ok"),

    ("10 互引用 A<->B 指针", {
        "a.sigil": "s{ A { p* B other; i4 a; };\n" + MAIN0,
        "b.sigil": "s{ B { p* A other; i4 b; };\n",
    }, "ok"),

    ("11 数组字段跨文件", {
        "a.sigil": "s{ Vec2 { i4 x; i4 y; };\n",
        "b.sigil": "s{ Holder { Vec2[4] items; };\n" + MAIN0,
    }, "ok"),

    ("12 枚举按值嵌入 struct", {
        "a.sigil": "e{ Mode { M_A m, 0, M_B m, 1 };\n",
        "b.sigil": "s{ Cfg { Mode mode; i4 v; };\n" + MAIN0,
    }, "ok"),

    ("13 枚举同名同定义", {
        "a.sigil": "e{ Mode { M_A m, 0, M_B m, 1 };\n" + MAIN0,
        "b.sigil": "e{ Mode { M_A m, 0, M_B m, 1 };\n",
    }, "ok"),

    ("14 枚举同名不同项", {
        "a.sigil": "e{ Mode { M_A m, 0, M_B m, 1 };\n" + MAIN0,
        "b.sigil": "e{ Mode { M_A m, 0, M_C m, 2 };\n",
    }, "conflict"),

    ("15 联合体共享", {
        "a.sigil": "u{ Val { i4 i; f4 f; };\n",
        "b.sigil": "i4 use(p* Val v) {\n    r; v->i;\n}\n" + MAIN0,
    }, "ok"),

    ("16 对齐不一致 a!64", {
        "a.sigil": "s{ Buf a!64 { u1[64] raw; };\n" + MAIN0,
        "b.sigil": "s{ Buf { u1[64] raw; };\n",
    }, "conflict"),

    ("17 函数指针参数跨文件", {
        "a.sigil": "i4 apply(f^(i4) -> i4 cb, i4 v) {\n    r; cb(v);\n}\n",
        "b.sigil": "i4 dbl(i4 x) {\n    r; x * 2;\n}\n" + main_call("apply(dbl, 3)"),
    }, "ok"),

    ("18 多行函数签名跨文件", {
        "a.sigil": "i4 add(\n    i4 a,\n    i4 b\n) {\n    r; a + b;\n}\n",
        "b.sigil": main_call(),
    }, "ok"),

    ("19 指针返回跨文件", {
        "a.sigil": "o! u4 g m, 7;\np* u4 make(v.) {\n    r; p@ g;\n}\n",
        "b.sigil": "i4 main(v.) {\n    o! p* u4 q m, make();\n    r; (i4)p* q;\n}\n",
    }, "ok"),

    ("20 子目录与顶层混排", {
        "a.sigil": "s{ Deep { i4 v; };\n",
        "sub/b.sigil": "s{ Mid { Deep d; };\n",
        "c.sigil": "i4 main(v.) {\n    o! Mid m;\n    m.d.v m, 1;\n    r; m.d.v;\n}\n",
    }, "ok"),

    ("21 定义在字母序靠后的文件", {
        "a.sigil": "i4 main(v.) {\n    o! ZType z;\n    z.v m, 1;\n    r; z.v;\n}\n",
        "z.sigil": "s{ ZType { i4 v; };\n",
    }, "ok"),

    ("22 前向声明 + 完整定义分居两文件", {
        "a.sigil": "s{ Fwd;\n",
        "b.sigil": "s{ Fwd { i4 v; };\n" + MAIN0,
    }, "ok"),
    ("23 类型属性 a@(packed) 跨文件", {
        "a.sigil": "a@(packed) s{ P { u1 a; i4 b; };\n",
        "b.sigil": "t! (z? P == 5, \"packed layout\");\n" + MAIN0,
    }, "ok"),
]


def run_case(name, files, expect, verbose=False):
    d = os.path.join(WORK, name.split()[0])
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for rel, src in files.items():
        p = os.path.join(d, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(src)
    r = subprocess.run(
        [sys.executable, SIGILC, "--build", ".", "-o", "app"],
        cwd=d, capture_output=True, text=True,
    )
    out = (r.stdout + r.stderr).strip()
    ok = r.returncode == 0
    said_conflict = "cross-file type conflict" in out or "is a struct here" in out
    if expect == "ok":
        good = ok
    else:
        good = said_conflict
    if verbose or not good:
        first = out.splitlines()[0][:150] if out else "(no output)"
        print(f"    rc={r.returncode} {first}")
    return good


def main():
    verbose = "-v" in sys.argv
    passed = 0
    failures = []
    print(f"=== 跨文件类型共享暴力测试 ({len(CASES)} 例) ===\n")
    for name, files, expect in CASES:
        good = run_case(name, files, expect, verbose)
        tag = "PASS" if good else "FAIL"
        print(f"  [{tag}] {name}  (期望 {expect})")
        if good:
            passed += 1
        else:
            failures.append(name)
    print(f"\n=== {passed}/{len(CASES)} 通过 ===")
    if failures:
        print("失败用例：")
        for f in failures:
            print(f"  - {f}")
        print(f"\n现场保留在 {os.path.relpath(WORK, ROOT)}/")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
