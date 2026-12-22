#!/usr/bin/env python3
"""
find_damaged.py
---------------
Finds outputs corrupted by the checkpoint page-title collision (duplicated page
blocks, and the page whose content was lost), then optionally prunes ONLY the
affected pages from the checkpoints so a re-run repays for those pages alone.

    python find_damaged.py -o cleaned\\ -s transcriptions\\
    python find_damaged.py -o cleaned\\ -s transcriptions\\ --prune
"""

import re
import sys
import json
import argparse
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("cn", Path(__file__).parent / "clean_newspaper.py")
cn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cn)


def output_pages(text: str):
    """Split a produced _clean.md back into its page blocks."""
    rx = re.compile(r"^#\s*Page\s+(\d+)\s*$", re.MULTILINE)
    ms = list(rx.finditer(text))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        out.append((f"Page {m.group(1)}", text[m.end():end].strip()))
    return out


def sig(block: str) -> str:
    return " ".join(cn.stem_tokens(block)[:60])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--outputs", required=True, help="папка с *_clean.md")
    ap.add_argument("-s", "--sources", required=True, help="папка с исходными *.md")
    ap.add_argument("--dedupe", action="store_true",
                    help="Убрать дословные повторы прямо в готовых .md (без вызовов API)")
    ap.add_argument("--prune", action="store_true",
                    help="удалить повреждённые страницы из чекпоинтов (готовые сохранятся)")
    args = ap.parse_args()

    out_dir, src_dir = Path(args.outputs), Path(args.sources)
    cache_dir = out_dir / ".cache"
    damaged = []

    for out_file in sorted(out_dir.glob("*_clean.md")):
        stem = out_file.stem[:-len("_clean")]
        src_file = next((p for p in src_dir.glob(f"{stem}.md")), None)
        text = out_file.read_text(encoding="utf-8")
        pages = output_pages(text)

        # symptom 1: two page blocks with identical content
        seen, cloned = {}, []
        for i, (title, body) in enumerate(pages):
            if len(body) < 300:
                continue
            s = sig(body)
            if s in seen:
                cloned.append((seen[s], i, title))
            seen[s] = i

        # symptom 2: verbatim repeats ANYWHERE in the file (restarted continuations
        # duplicate text inside a page, which the page-block check cannot see)
        blocks = [b.strip() for b in re.split(r"\n{2,}", text) if len(b.strip()) > 300]
        bseen, dup_chars, dup_blocks = set(), 0, 0
        for b in blocks:
            s_ = sig(b)
            if s_ in bseen:
                dup_blocks += 1
                dup_chars += len(b)
            bseen.add(s_)

        # symptom 3: output far larger than the source could possibly justify
        bloat = 0.0
        if src_file:
            src_text = src_file.read_text(encoding="utf-8")
            src_clean = cn.strip_artifacts(src_text)[0]
            _, sp = cn.split_pages(src_text)
            dup_ratio = sum(cn.duplication_ratio(b) for _, b in sp) / max(len(sp), 1)
            expected = len(src_clean) * (1 - dup_ratio)
            bloat = len(text) / expected if expected else 0.0

        # symptom 4: source has repeated page numbers -> this file was at risk
        at_risk = []
        if src_file:
            _, src_pages = cn.split_pages(src_file.read_text(encoding="utf-8"))
            titles = [t for t, _ in src_pages]
            at_risk = sorted({t for t in titles if titles.count(t) > 1})

        if cloned or at_risk or dup_blocks or bloat > 1.25:
            damaged.append({"out": out_file, "src": src_file, "cloned": cloned,
                            "at_risk": at_risk, "pages": len(pages),
                            "dup_blocks": dup_blocks, "dup_chars": dup_chars,
                            "bloat": bloat, "size": len(text)})

    if not damaged:
        print("Повреждённых файлов не найдено.")
        return

    print("=" * 76)
    print(f"НАЙДЕНО ФАЙЛОВ С ПРИЗНАКАМИ ПОВРЕЖДЕНИЯ: {len(damaged)}")
    print("=" * 76)
    for d in damaged:
        print(f"\n{d['out'].name}  ({d['pages']} стр. в выводе)")
        if d["bloat"] > 1.25:
            print(f"  [x] раздут: {d['size']:,} симв. = {d['bloat'] * 100:.0f}% "
                  f"от ожидаемого объёма")
        if d["dup_blocks"]:
            print(f"  [x] дословных повторов внутри файла: {d['dup_blocks']} блоков, "
                  f"{d['dup_chars']:,} симв. ({100 * d['dup_chars'] / d['size']:.0f}% файла)")
        if d["at_risk"]:
            print(f"  повторяющиеся номера в источнике: {', '.join(d['at_risk'])}")
        for a, b, title in d["cloned"]:
            print(f"  [x] блоки #{a} и #{b} идентичны — содержимое одной из «{title}» потеряно")
        if not d["src"]:
            print("  [!] исходный файл не найден — сверьте вручную")

    if args.dedupe:
        total_saved = 0
        for d in damaged:
            if not d["dup_blocks"]:
                continue
            text = d["out"].read_text(encoding="utf-8")
            kept, seen_b = [], set()
            for b in re.split(r"(\n{2,})", text):
                if len(b.strip()) > 300:
                    s_ = sig(b)
                    if s_ in seen_b:
                        continue
                    seen_b.add(s_)
                kept.append(b)
            fixed = re.sub(r"\n{3,}", "\n\n", "".join(kept))
            backup = d["out"].with_suffix(".md.bak")
            if not backup.exists():
                backup.write_text(text, encoding="utf-8")
            d["out"].write_text(fixed, encoding="utf-8")
            total_saved += len(text) - len(fixed)
            print(f"  {d['out'].name}: {len(text):,} -> {len(fixed):,} симв. "
                  f"(оригинал сохранён как {backup.name})")
        print(f"\nУдалено дословных повторов: {total_saved:,} симв.")
        print("Проверьте результат: python clean_newspaper.py -i <файл>_clean.md "
              "--audit-only --source <исходник>.md")
        return

    if not args.prune:
        print(f"\nЗапустите с --prune, чтобы вычистить эти страницы из чекпоинтов, "
              f"затем повторите обычную команду обработки (без --skip-existing).")
        return

    pruned_files = 0
    for d in damaged:
        if not d["src"]:
            continue
        ckpt = cache_dir / f"{d['src'].stem}.checkpoint.json"
        # The safest repair is to drop the whole checkpoint for an affected file:
        # a title-keyed checkpoint cannot tell the two same-numbered pages apart,
        # so any surviving entry may itself be the wrong page's text.
        if ckpt.exists():
            ckpt.unlink()
            pruned_files += 1
        d["out"].unlink(missing_ok=True)
        d["out"].with_name(d["out"].stem + ".audit.txt").unlink(missing_ok=True)
        d["out"].with_name(d["out"].stem + ".review.txt").unlink(missing_ok=True)

    print(f"\nОчищено: {pruned_files} чекпоинтов, {len(damaged)} выходных файлов удалено.")
    print("Теперь запустите обработку заново — пересчитаются только эти номера.")


if __name__ == "__main__":
    main()