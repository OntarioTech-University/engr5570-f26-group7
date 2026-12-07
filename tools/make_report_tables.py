"""ENGR 5570 Group 7: rebuild the numbers in the tables of the final report.

Reads only files that are already in the repository, so it needs no API key
and calls no model. Run from the repository root:

    python tools/make_report_tables.py

Needs scipy for the Wilcoxon tests (pip install scipy).
"""

import csv
import glob
import json
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = {
    "General": ("outputs", "difftest", "scores/a3_tradeoff.csv"),
    "Main function": ("outputs_task_main", "difftest_task_main", "scores/a3_tradeoff_outputs_task_main.csv"),
    "Extract": ("outputs_task_extract", "difftest_task_extract", "scores/a3_tradeoff_outputs_task_extract.csv"),
}
MODELS = ["gpt", "deepseek", "qwen"]
# Programs where one model gave no usable code in one task. Task comparisons
# use the other 32 programs, so every task is compared on the same programs.
NOT_IN_ALL = {"p031", "p034"}


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def rows(path):
    with open(ROOT / path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def title(text):
    print(f"\n== {text} ==")


def subjects():
    title("Study subjects")
    progs = rows("data/programs.csv")
    meta = rows("data/subjects_meta.csv")
    print("programs", len(progs), "problems", len({p["problem_id"] for p in progs}))
    print("source models", dict(Counter(p["source_model"] for p in progs)))
    print("difficulty", dict(Counter(m["difficulty"] for m in meta)))
    sloc = [int(m["sloc"]) for m in meta]
    print("lines of code: min", min(sloc), "median", st.median(sloc), "max", max(sloc))
    pub = priv = gen = 0
    for f in glob.glob(str(ROOT / "data/tests/p*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        pub += len(d["public"])
        priv += len(d.get("private", []))
        gen += len(d.get("generated", []))
    print("tests: public", pub, "hidden", priv + gen, "private", priv, "generated", gen)


def behavior():
    title("Behavior of the refactored versions")
    total = Counter()
    for task, (out, diff, _) in TASKS.items():
        usable = passed = 0
        for s in glob.glob(str(ROOT / out / "p*" / "*" / "single" / "summary.json")):
            j = json.loads(Path(s).read_text(encoding="utf-8"))
            if not j.get("final_code"):
                continue
            usable += 1
            h = json.loads(Path(s).with_name("hidden.json").read_text(encoding="utf-8"))
            passed += h["passed"] == h["total"]
        comps = diffs = 0
        for f in glob.glob(str(ROOT / diff / "p*" / "*" / "single.json")):
            j = json.loads(Path(f).read_text(encoding="utf-8"))
            comps += j["total"]
            diffs += j["different"]
        total.update(usable=usable, passed=passed, comps=comps, diffs=diffs)
        print(f"{task:14} usable {usable:4}  pass all hidden {passed:4}  comparisons {comps:6}  differences {diffs}")
    print(f"{'Total':14} usable {total['usable']:4}  pass all hidden {total['passed']:4}  "
          f"comparisons {total['comps']:6}  differences {total['diffs']}")
    rounds = Counter()
    for out, _, _ in TASKS.values():
        for s in glob.glob(str(ROOT / out / "p*" / "*" / "*" / "summary.json")):
            rounds[len(glob.glob(str(Path(s).parent / "round_*")))] += 1
    print("runs by number of rounds", dict(rounds))


def bugs():
    title("Planted bugs")
    res = rows("bug_validation/results.csv")
    yes = lambda r, k: r[k] in ("1", "True")
    kinds = defaultdict(lambda: [0, 0, 0, 0])
    for r in res:
        k = kinds[r["kind"]]
        k[0] += 1
        k[1] += yes(r, "hidden")
        k[2] += yes(r, "new_inputs")
        k[3] += yes(r, "either")
    for kind, (n, h, ni, e) in sorted(kinds.items(), key=lambda x: -x[1][0]):
        print(f"{kind:12} bugs {n:3}  hidden {h:3}  new inputs {ni:3}  either {e:3}")
    n = len(res)
    h = sum(yes(r, "hidden") for r in res)
    ni = sum(yes(r, "new_inputs") for r in res)
    b = sum(yes(r, "both") for r in res)
    e = sum(yes(r, "either") for r in res)
    print(f"total {n}: hidden {h} ({h/n:.1%}), new inputs {ni} ({ni/n:.1%}), both {b}, either {e} ({e/n:.1%})")
    missed = [r for r in res if not yes(r, "either")]
    print("missed", len(missed), "most in", Counter(r["program_id"] for r in missed).most_common(4))
    weak = {r["bug_id"] for r in rows("bug_validation/oracle_review.csv")}
    rest = [r for r in res if r["bug_id"] not in weak]
    caught = sum(yes(r, "either") for r in rest)
    print(f"without the {len(weak)} bugs in programs with an imperfect reference: {caught} of {len(rest)} ({caught/len(rest):.1%})")
    report = load("data/buggy_report.json")
    print("removed before testing", report["removed_by_reason"])


def tasks_and_models():
    from scipy.stats import wilcoxon

    title("Effect of the task, same 32 programs")
    up = count = 0
    for task, (_, _, scores) in TASKS.items():
        data = rows(scores)
        orig = {r["program_id"]: r for r in data if r["model"] == "original"}
        vers = [r for r in data if r["model"] != "original"]
        same = [r for r in vers if r["program_id"] not in NOT_IN_ALL]
        o32 = [r for p, r in orig.items() if p not in NOT_IN_ALL]
        m = lambda rs, k: st.mean(float(r[k]) for r in rs)
        print(f"{task:14} functions {m(same,'n_functions'):.1f}  highest CC {m(same,'max_cc'):.1f}  "
              f"total CC {m(same,'total_cc'):.1f}  smells {m(same,'n_smells'):.2f}")
        if task == "General":
            print(f"{'Original':14} functions {m(o32,'n_functions'):.1f}  highest CC {m(o32,'max_cc'):.1f}  "
                  f"total CC {m(o32,'total_cc'):.1f}  smells {m(o32,'n_smells'):.2f}")
        for model in MODELS:
            mv = [r for r in same if r["model"] == model]
            print(f"   {model:9} functions {m(mv,'n_functions'):.1f}  highest CC {m(mv,'max_cc'):.1f}  "
                  f"total CC {m(mv,'total_cc'):.1f}  smells {m(mv,'n_smells'):.2f}")
        # Total complexity up: all versions of the general and extract tasks, and the 96 main function versions of the 32 programs where all three models gave usable code. This gives the 300 versions in the report.
        usable = vers if task != "Main function" else same
        up += sum(float(r["total_cc"]) > float(orig[r["program_id"]]["total_cc"]) for r in usable)
        count += len(usable)
        for model in MODELS:
            mv = [r for r in vers if r["model"] == model]
            a = [float(orig[r["program_id"]]["max_cc"]) for r in mv]
            b = [float(r["max_cc"]) for r in mv]
            c = [float(orig[r["program_id"]]["total_cc"]) for r in mv]
            d = [float(r["total_cc"]) for r in mv]
            smells = {k: sum(float(r[k]) for r in mv) for k in ("Long Method", "Long Parameter List", "Data Clumps")}
            print(f"   Wilcoxon {model:9} highest p={wilcoxon(a, b).pvalue:.1e}  total p={wilcoxon(c, d).pvalue:.1e}  {smells}")
    print(f"total CC went up in {up} of {count} versions")
    orig = [r for r in rows(TASKS["General"][2]) if r["model"] == "original"]
    print("original smells", {k: sum(float(r[k]) for r in orig) for k in ("Long Method", "Long Parameter List", "Data Clumps")})


def rerun():
    title("Rerun")
    path = ROOT / "outputs_rerun" / "rerun_comparison.csv"
    if not path.exists():
        print("run python tools/compare_rerun.py first")
        return
    for r in rows("outputs_rerun/rerun_comparison.csv"):
        print(r["program"], r["model"], r["a2_hidden"], r["rerun_hidden"], r["rerun_new_input_diffs"],
              "lines changed", r["lines_changed"])


def subgroups():
    title("Subgroups")
    progs = {p["program_id"]: p for p in rows("data/programs.csv")}
    meta = {m["program_id"]: m for m in rows("data/subjects_meta.csv")}
    family = lambda p: "Qwen or DeepSeek" if progs[p]["source_model"].startswith(("qwen", "deepseek")) else "other"
    g = defaultdict(lambda: [0, 0, []])
    for _, _, scores in TASKS.values():
        data = rows(scores)
        orig = {r["program_id"]: r for r in data if r["model"] == "original"}
        for r in data:
            if r["model"] == "original" or r["program_id"] in NOT_IN_ALL:
                continue
            x = g[family(r["program_id"])]
            x[0] += 1
            x[1] += float(r["total_cc"]) > float(orig[r["program_id"]]["total_cc"])
            x[2].append(float(r["n_functions"]))
    for k, (n, up, f) in g.items():
        print(f"{k:16} functions {st.mean(f):.1f}  total CC up {up/n:.0%}")
    res = rows("bug_validation/results.csv")
    for key, name in ((family, "source"), (lambda p: meta[p]["difficulty"], "difficulty")):
        c = defaultdict(lambda: [0, 0])
        for r in res:
            x = c[key(r["program_id"])]
            x[0] += 1
            x[1] += r["either"] in ("1", "True")
        print(name, {k: f"{e}/{n} = {e/n:.0%}" for k, (n, e) in c.items()})


if __name__ == "__main__":
    subjects()
    behavior()
    bugs()
    tasks_and_models()
    rerun()
    subgroups()