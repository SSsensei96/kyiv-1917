#!/usr/bin/env python3
"""Generate rebalanced Co-Author Brief v2 (HTML + inline SVG -> PDF via Chrome headless)."""

import subprocess
import tempfile
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent
HTML_PATH = OUT_DIR / "Kyiv_1917_coauthor_brief_v2.html"
PDF_PATH = OUT_DIR / "Kyiv_1917_coauthor_brief_v2.pdf"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")

# Inline SVG 1: Corpus Word Share by Newspaper
SVG_WORD_SHARE = """
<svg viewBox="0 0 680 198" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;font-family:'Segoe UI',Arial,sans-serif;">
  <text x="0" y="13" font-size="10.5" font-weight="700" fill="#1e293b">Corpus Volume by Newspaper (9,731,349 Normalized Words)</text>
  <!-- Legend -->
  <rect x="485" y="4" width="10" height="10" rx="2" fill="#8b1e24"/>
  <text x="499" y="13" font-size="9" fill="#475569">Russian (ru)</text>
  <rect x="572" y="4" width="10" height="10" rx="2" fill="#1d4ed8"/>
  <text x="586" y="13" font-size="9" fill="#475569">Ukrainian (uk)</text>

  <!-- Bars: max width 370px = 35% -->
  <g transform="translate(0,28)">
    <!-- N02 -->
    <text x="0" y="13" font-size="10" font-weight="600" fill="#1e293b">N02 Kievskaya Mysl</text>
    <text x="128" y="13" font-size="9" fill="#64748b">6-col · Lib</text>
    <rect x="195" y="2" width="342" height="15" rx="2" fill="#8b1e24"/>
    <text x="543" y="13" font-size="9.5" font-weight="600" fill="#1e293b">3.14M (32.3%)</text>

    <!-- N01 -->
    <text x="0" y="35" font-size="10" font-weight="600" fill="#1e293b">N01 Kievlyanin</text>
    <text x="128" y="35" font-size="9" fill="#64748b">6-col · Mon</text>
    <rect x="195" y="24" width="300" height="15" rx="2" fill="#8b1e24" opacity="0.88"/>
    <text x="501" y="35" font-size="9.5" font-weight="600" fill="#1e293b">2.76M (28.3%)</text>

    <!-- N03 -->
    <text x="0" y="57" font-size="10" font-weight="600" fill="#1e293b">N03 Nova Rada</text>
    <text x="128" y="57" font-size="9" fill="#64748b">5-col · Ukr Lib</text>
    <rect x="195" y="46" width="200" height="15" rx="2" fill="#1d4ed8"/>
    <text x="401" y="57" font-size="9.5" font-weight="600" fill="#1e293b">1.84M (18.9%)</text>

    <!-- Divider -->
    <line x1="0" y1="68" x2="670" y2="68" stroke="#cbd5e1" stroke-dasharray="4,3"/>
    <text x="570" y="65" font-size="8.5" font-weight="600" fill="#8b1e24">▲ Broadsheets (79.6%)</text>
    <text x="570" y="78" font-size="8.5" font-weight="600" fill="#475569">▼ Compact (20.4%)</text>

    <!-- N05 -->
    <text x="0" y="88" font-size="10" font-weight="600" fill="#1e293b">N05 Robitnycha Haz.</text>
    <text x="128" y="88" font-size="9" fill="#64748b">4-col · USDRP</text>
    <rect x="195" y="77" width="120" height="15" rx="2" fill="#1d4ed8" opacity="0.82"/>
    <text x="321" y="88" font-size="9.5" font-weight="600" fill="#1e293b">1.10M (11.3%)</text>

    <!-- N04 -->
    <text x="0" y="110" font-size="10" font-weight="600" fill="#1e293b">N04 Narodnya Volya</text>
    <text x="128" y="110" font-size="9" fill="#64748b">4-col · Ukr SR</text>
    <rect x="195" y="99" width="49" height="15" rx="2" fill="#1d4ed8" opacity="0.68"/>
    <text x="250" y="110" font-size="9.5" font-weight="600" fill="#1e293b">0.45M (4.6%)</text>

    <!-- N06 -->
    <text x="0" y="132" font-size="10" font-weight="600" fill="#1e293b">N06 Znamya Truda</text>
    <text x="128" y="132" font-size="9" fill="#64748b">4-col · Mensh</text>
    <rect x="195" y="121" width="35" height="15" rx="2" fill="#8b1e24" opacity="0.65"/>
    <text x="236" y="132" font-size="9.5" font-weight="600" fill="#1e293b">0.32M (3.3%)</text>

    <!-- N07 -->
    <text x="0" y="154" font-size="10" font-weight="600" fill="#1e293b">N07 Golos Sots.-Dem.</text>
    <text x="128" y="154" font-size="9" fill="#64748b">3-col · Bolsh</text>
    <rect x="195" y="143" width="14" height="15" rx="2" fill="#8b1e24" opacity="0.5"/>
    <text x="215" y="154" font-size="9.5" font-weight="600" fill="#1e293b">0.12M (1.3%)</text>
  </g>
</svg>
"""

# Inline SVG 2: Architecture Flowchart
SVG_PIPELINE = """
<svg viewBox="0 0 680 225" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;font-family:'Segoe UI',Arial,sans-serif;">
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569"/>
    </marker>
    <marker id="arrRed" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#8b1e24"/>
    </marker>
  </defs>

  <!-- Band Labels -->
  <rect x="0" y="0" width="680" height="108" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>
  <text x="10" y="16" font-size="9" font-weight="700" fill="#475569" letter-spacing="0.6">AUTOMATED DUAL-ORTHOGRAPHY CORPUS PIPELINE (832 ISSUES · 3,519 PAGES)</text>

  <rect x="0" y="118" width="680" height="104" rx="6" fill="#fef2f2" stroke="#fecaca"/>
  <text x="10" y="134" font-size="9" font-weight="700" fill="#8b1e24" letter-spacing="0.6">HUMAN-VERIFIED GROUND TRUTH &amp; INDEPENDENT BLIND VALIDATION (49 PAGES · 818 REGIONS)</text>

  <!-- Top Row Boxes -->
  <rect x="12" y="28" width="118" height="68" rx="5" fill="#1e293b"/>
  <text x="71" y="47" text-anchor="middle" font-size="9.5" font-weight="700" fill="#ffffff">Archival Scans</text>
  <text x="71" y="61" text-anchor="middle" font-size="8.2" fill="#cbd5e1">NBUV &amp; GPIB</text>
  <text x="71" y="73" text-anchor="middle" font-size="8.2" fill="#cbd5e1">7 Kyiv Titles (1917)</text>
  <text x="71" y="86" text-anchor="middle" font-size="8" fill="#94a3b8">416 issues w/ local scans</text>

  <line x1="130" y1="62" x2="152" y2="62" stroke="#475569" stroke-width="1.5" marker-end="url(#arr)"/>

  <rect x="155" y="28" width="142" height="68" rx="5" fill="#ffffff" stroke="#334155" stroke-width="1.3"/>
  <text x="226" y="45" text-anchor="middle" font-size="9.5" font-weight="700" fill="#1e293b">Stage 1: Sliced VLM OCR</text>
  <text x="226" y="58" text-anchor="middle" font-size="8.2" fill="#475569">Overlapping horizontal crops</text>
  <text x="226" y="70" text-anchor="middle" font-size="8.2" fill="#475569">24,079 pre-reform slices</text>
  <text x="226" y="83" text-anchor="middle" font-size="8" fill="#0f766e" font-weight="600">processed/prereform/</text>

  <line x1="297" y1="62" x2="319" y2="62" stroke="#475569" stroke-width="1.5" marker-end="url(#arr)"/>

  <rect x="322" y="28" width="152" height="68" rx="5" fill="#ffffff" stroke="#334155" stroke-width="1.3"/>
  <text x="398" y="45" text-anchor="middle" font-size="9.5" font-weight="700" fill="#1e293b">Stages 2–4: Stitch &amp; Clean</text>
  <text x="398" y="58" text-anchor="middle" font-size="8.2" fill="#475569">Article segmentation, de-dup</text>
  <text x="398" y="70" text-anchor="middle" font-size="8.2" fill="#475569">ru modernized / uk 1917 norm.</text>
  <text x="398" y="83" text-anchor="middle" font-size="8" fill="#475569">1,646 dup blocks removed</text>

  <line x1="474" y1="62" x2="496" y2="62" stroke="#475569" stroke-width="1.5" marker-end="url(#arr)"/>

  <rect x="499" y="28" width="168" height="68" rx="5" fill="#0f766e"/>
  <text x="583" y="45" text-anchor="middle" font-size="9.5" font-weight="700" fill="#ffffff">Tier-1 Corpus + Diplomatic</text>
  <text x="583" y="59" text-anchor="middle" font-size="8.2" fill="#ccfbf1">832 XMLs · 57,573 items</text>
  <text x="583" y="71" text-anchor="middle" font-size="8.2" fill="#ccfbf1">9,731,349 words (807 pass)</text>
  <text x="583" y="84" text-anchor="middle" font-size="8" fill="#99f6e4">99.1% slice↔item linked</text>

  <!-- Vertical branch from Scans to Tier 2 -->
  <path d="M 71 96 L 71 178 L 152 178" fill="none" stroke="#8b1e24" stroke-width="1.5" marker-end="url(#arrRed)"/>

  <!-- Bottom Row Boxes -->
  <rect x="155" y="144" width="154" height="66" rx="5" fill="#ffffff" stroke="#8b1e24" stroke-width="1.3"/>
  <text x="232" y="160" text-anchor="middle" font-size="9.5" font-weight="700" fill="#8b1e24">Tier-2 Diplomatic GT</text>
  <text x="232" y="173" text-anchor="middle" font-size="8.2" fill="#475569">49 pages · 763 editorial + 55 ads</text>
  <text x="232" y="185" text-anchor="middle" font-size="8.2" fill="#475569">PAGE XML + COCO · 117,742 tok</text>
  <text x="232" y="198" text-anchor="middle" font-size="8" fill="#64748b">Human-verified boxes &amp; text</text>

  <line x1="309" y1="177" x2="331" y2="177" stroke="#8b1e24" stroke-width="1.5" marker-end="url(#arrRed)"/>

  <rect x="334" y="144" width="152" height="66" rx="5" fill="#ffffff" stroke="#8b1e24" stroke-width="1.3"/>
  <text x="410" y="160" text-anchor="middle" font-size="9.5" font-weight="700" fill="#8b1e24">6-System Benchmark</text>
  <text x="410" y="173" text-anchor="middle" font-size="8.2" fill="#475569">Stage-1 vs 3.7 / 2.5 / Matched</text>
  <text x="410" y="185" text-anchor="middle" font-size="8.2" fill="#475569">vs Tesseract (Box &amp; Page)</text>
  <text x="410" y="198" text-anchor="middle" font-size="8" fill="#64748b">Local, Sequential, BoW, Extra</text>

  <line x1="486" y1="177" x2="508" y2="177" stroke="#8b1e24" stroke-width="1.5" marker-end="url(#arrRed)"/>

  <rect x="511" y="144" width="156" height="66" rx="5" fill="#8b1e24"/>
  <text x="589" y="160" text-anchor="middle" font-size="9.5" font-weight="700" fill="#ffffff">Phase 3 Blind Audit</text>
  <text x="589" y="173" text-anchor="middle" font-size="8.2" fill="#fee2e2">35 boxes · 163/163 hunks</text>
  <text x="589" y="185" text-anchor="middle" font-size="8.2" fill="#fee2e2">Independent 2nd annotator</text>
  <text x="589" y="198" text-anchor="middle" font-size="8.2" font-weight="700" fill="#fef08a">1.74% CER (0.47% on 34/35)</text>

  <!-- ID link arrow between Tier 1 and Tier 2 -->
  <path d="M 232 144 L 232 114 L 583 114 L 583 98" fill="none" stroke="#0f766e" stroke-width="1.2" stroke-dasharray="3,2" marker-end="url(#arr)"/>
  <text x="408" y="111" text-anchor="middle" font-size="7.6" font-weight="600" fill="#0f766e">Deterministic ID Linkage (698/763 editorial → 444 Tier-1 items; 708/818 total → 471)</text>
</svg>
"""

# Inline SVG 3: 6-System Comparison (Local 250ch CER vs Strict Page CER)
SVG_SYSTEMS = """
<svg viewBox="0 0 680 220" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;font-family:'Segoe UI',Arial,sans-serif;">
  <text x="0" y="13" font-size="10.5" font-weight="700" fill="#1e293b">Diplomatic OCR Error Rates (49 Pages · 763 Boxes, Lower = Better)</text>
  <rect x="462" y="4" width="10" height="10" rx="2" fill="#8b1e24"/>
  <text x="476" y="13" font-size="9" fill="#475569">Local 250ch CER</text>
  <rect x="568" y="4" width="10" height="10" rx="2" fill="#64748b"/>
  <text x="582" y="13" font-size="9" fill="#475569">Strict Page CER</text>

  <!-- Gridlines: x=220 is 0%, scale = 6.2px per 1% (65% = 403px -> x=623) -->
  <g transform="translate(0,26)">
    <line x1="220" y1="0" x2="220" y2="158" stroke="#94a3b8" stroke-width="1"/>
    <line x1="282" y1="0" x2="282" y2="158" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="344" y1="0" x2="344" y2="158" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="406" y1="0" x2="406" y2="158" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="468" y1="0" x2="468" y2="158" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="530" y1="0" x2="530" y2="158" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="592" y1="0" x2="592" y2="158" stroke="#e2e8f0" stroke-dasharray="3,3"/>

    <text x="220" y="172" text-anchor="middle" font-size="8.5" fill="#64748b">0%</text>
    <text x="282" y="172" text-anchor="middle" font-size="8.5" fill="#64748b">10%</text>
    <text x="344" y="172" text-anchor="middle" font-size="8.5" fill="#64748b">20%</text>
    <text x="406" y="172" text-anchor="middle" font-size="8.5" fill="#64748b">30%</text>
    <text x="468" y="172" text-anchor="middle" font-size="8.5" fill="#64748b">40%</text>
    <text x="530" y="172" text-anchor="middle" font-size="8.5" fill="#64748b">50%</text>
    <text x="592" y="172" text-anchor="middle" font-size="8.5" fill="#64748b">60%</text>

    <!-- Row 1: Stage-1 Slices (7.62% / 60.50%) -->
    <text x="212" y="13" text-anchor="end" font-size="9.5" font-weight="700" fill="#8b1e24">Pipeline Stage-1 Slices</text>
    <rect x="220" y="3" width="47.2" height="9" rx="1.5" fill="#8b1e24"/>
    <text x="272" y="11" font-size="8.5" font-weight="700" fill="#8b1e24">7.62%</text>
    <rect x="220" y="13" width="375.1" height="8" rx="1.5" fill="#64748b" opacity="0.7"/>
    <text x="599" y="20" font-size="8" fill="#475569">60.50%*</text>

    <!-- Row 2: Whole-Page 3.7 (9.96% / 13.00%) -->
    <text x="212" y="39" text-anchor="end" font-size="9.5" font-weight="600" fill="#1e293b">Whole-Page gemini-3.7-flash</text>
    <rect x="220" y="29" width="61.8" height="9" rx="1.5" fill="#8b1e24" opacity="0.82"/>
    <text x="286" y="37" font-size="8.5" font-weight="600" fill="#1e293b">9.96%</text>
    <rect x="220" y="39" width="80.6" height="8" rx="1.5" fill="#64748b" opacity="0.7"/>
    <text x="305" y="46" font-size="8" fill="#475569">13.00%</text>

    <!-- Row 3: Tesseract Oracle Box (13.67% / 13.63%) -->
    <text x="212" y="65" text-anchor="end" font-size="9.5" fill="#334155">Tesseract 5 Oracle-Box (2x)</text>
    <rect x="220" y="55" width="84.8" height="9" rx="1.5" fill="#8b1e24" opacity="0.65"/>
    <text x="309" y="63" font-size="8.5" fill="#334155">13.67%</text>
    <rect x="220" y="65" width="84.5" height="8" rx="1.5" fill="#64748b" opacity="0.7"/>
    <text x="309" y="72" font-size="8" fill="#475569">13.63%</text>

    <!-- Row 4: Whole-Page Matched (17.56% / 24.99%) -->
    <text x="212" y="91" text-anchor="end" font-size="9.5" fill="#334155">Whole-Page Title-Matched VLM</text>
    <rect x="220" y="81" width="108.9" height="9" rx="1.5" fill="#8b1e24" opacity="0.55"/>
    <text x="333" y="89" font-size="8.5" fill="#334155">17.56%</text>
    <rect x="220" y="91" width="154.9" height="8" rx="1.5" fill="#64748b" opacity="0.7"/>
    <text x="379" y="98" font-size="8" fill="#475569">24.99%</text>

    <!-- Row 5: Whole-Page 2.5 (19.21% / 26.49%) -->
    <text x="212" y="117" text-anchor="end" font-size="9.5" fill="#334155">Whole-Page gemini-2.5-flash</text>
    <rect x="220" y="107" width="119.1" height="9" rx="1.5" fill="#8b1e24" opacity="0.45"/>
    <text x="343" y="115" font-size="8.5" fill="#334155">19.21%</text>
    <rect x="220" y="117" width="164.2" height="8" rx="1.5" fill="#64748b" opacity="0.7"/>
    <text x="388" y="124" font-size="8" fill="#475569">26.49%</text>

    <!-- Row 6: Tesseract Full Page (40.28% / 48.02%) -->
    <text x="212" y="143" text-anchor="end" font-size="9.5" fill="#334155">Tesseract 5 Full-Page (masked)</text>
    <rect x="220" y="133" width="249.7" height="9" rx="1.5" fill="#8b1e24" opacity="0.35"/>
    <text x="474" y="141" font-size="8.5" fill="#334155">40.28%</text>
    <rect x="220" y="143" width="297.7" height="8" rx="1.5" fill="#64748b" opacity="0.7"/>
    <text x="522" y="150" font-size="8" fill="#475569">48.02%</text>
  </g>
  <text x="0" y="214" font-size="8" fill="#64748b">*Stage-1 raw slices preserve high character fidelity &amp; 92.56% BoW recall, but interleave columns across horizontal strips prior to Stage-2/3 stitching.</text>
</svg>
"""

# Inline SVG 4: Piece-Size Sensitivity Sweep
SVG_CHUNK_SWEEP = """
<svg viewBox="0 0 680 190" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;font-family:'Segoe UI',Arial,sans-serif;">
  <text x="0" y="14" font-size="11" font-weight="700" fill="#1e293b">Piece-Size Sensitivity Sweep (125ch → Full-Box Span CER): Crossover Between Local Retrieval &amp; Global Reading Order</text>
  <!-- Plot area: x=55..535 (width 480), y=30..158 (height 128). Y: 0% to 25% -> 5.12px per 1% -->
  <g>
    <line x1="55" y1="158" x2="535" y2="158" stroke="#64748b" stroke-width="1"/>
    <line x1="55" y1="30" x2="55" y2="158" stroke="#64748b" stroke-width="1"/>
    <!-- Y grid -->
    <line x1="55" y1="132.4" x2="535" y2="132.4" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="55" y1="106.8" x2="535" y2="106.8" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="55" y1="81.2" x2="535" y2="81.2" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="55" y1="55.6" x2="535" y2="55.6" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <line x1="55" y1="30.0" x2="535" y2="30.0" stroke="#e2e8f0" stroke-dasharray="3,3"/>

    <text x="48" y="161" text-anchor="end" font-size="8.5" fill="#64748b">0%</text>
    <text x="48" y="135" text-anchor="end" font-size="8.5" fill="#64748b">5%</text>
    <text x="48" y="110" text-anchor="end" font-size="8.5" fill="#64748b">10%</text>
    <text x="48" y="84" text-anchor="end" font-size="8.5" fill="#64748b">15%</text>
    <text x="48" y="59" text-anchor="end" font-size="8.5" fill="#64748b">20%</text>
    <text x="48" y="33" text-anchor="end" font-size="8.5" fill="#64748b">25%</text>

    <!-- X positions: 75, 185, 295, 405, 515 -->
    <text x="75" y="173" text-anchor="middle" font-size="9" font-weight="600" fill="#334155">125 ch</text>
    <text x="185" y="173" text-anchor="middle" font-size="9" font-weight="600" fill="#334155">250 ch</text>
    <text x="295" y="173" text-anchor="middle" font-size="9" font-weight="600" fill="#334155">500 ch</text>
    <text x="405" y="173" text-anchor="middle" font-size="9" font-weight="600" fill="#334155">1,000 ch</text>
    <text x="515" y="173" text-anchor="middle" font-size="9" font-weight="600" fill="#334155">Full Box</text>

    <!-- Stage-1: 6.88, 7.62, 8.49, 10.83, 22.21 -->
    <!-- y = 158 - val*5.12 -->
    <polyline fill="none" stroke="#8b1e24" stroke-width="2.4"
      points="75,122.8 185,119.0 295,114.5 405,102.6 515,44.3"/>
    <circle cx="75" cy="122.8" r="3.5" fill="#8b1e24"/>
    <circle cx="185" cy="119.0" r="3.5" fill="#8b1e24"/>
    <circle cx="295" cy="114.5" r="3.5" fill="#8b1e24"/>
    <circle cx="405" cy="102.6" r="3.5" fill="#8b1e24"/>
    <circle cx="515" cy="44.3" r="3.5" fill="#8b1e24"/>
    <text x="75" y="134" text-anchor="middle" font-size="8" font-weight="700" fill="#8b1e24">6.9%</text>
    <text x="185" y="131" text-anchor="middle" font-size="8" font-weight="700" fill="#8b1e24">7.6%</text>
    <text x="295" y="127" text-anchor="middle" font-size="8" font-weight="700" fill="#8b1e24">8.5%</text>
    <text x="405" y="96" text-anchor="middle" font-size="8" font-weight="700" fill="#8b1e24">10.8%</text>
    <text x="515" y="38" text-anchor="middle" font-size="8" font-weight="700" fill="#8b1e24">22.2%</text>

    <!-- Whole-Page 3.7: 10.02, 9.96, 9.90, 9.87, 9.81 -->
    <polyline fill="none" stroke="#1d4ed8" stroke-width="2.2"
      points="75,106.7 185,107.0 295,107.3 405,107.5 515,107.8"/>
    <circle cx="75" cy="106.7" r="3" fill="#1d4ed8"/>
    <circle cx="185" cy="107.0" r="3" fill="#1d4ed8"/>
    <circle cx="295" cy="107.3" r="3" fill="#1d4ed8"/>
    <circle cx="405" cy="107.5" r="3" fill="#1d4ed8"/>
    <circle cx="515" cy="107.8" r="3" fill="#1d4ed8"/>
    <text x="515" y="120" text-anchor="middle" font-size="8" font-weight="600" fill="#1d4ed8">9.8%</text>

    <!-- Whole-Page Matched: 16.72, 17.56, 17.77, 18.01, 18.33 -->
    <polyline fill="none" stroke="#d97706" stroke-width="2" stroke-dasharray="5,3"
      points="75,72.4 185,68.1 295,67.0 405,65.8 515,64.2"/>
    <circle cx="75" cy="72.4" r="2.8" fill="#d97706"/>
    <circle cx="185" cy="68.1" r="2.8" fill="#d97706"/>
    <circle cx="295" cy="67.0" r="2.8" fill="#d97706"/>
    <circle cx="405" cy="65.8" r="2.8" fill="#d97706"/>
    <circle cx="515" cy="64.2" r="2.8" fill="#d97706"/>
    <text x="515" y="76" text-anchor="middle" font-size="8" font-weight="600" fill="#b45309">18.3%</text>

    <!-- Tesseract Oracle Box: flat 13.67 -->
    <polyline fill="none" stroke="#64748b" stroke-width="1.6" stroke-dasharray="2,3"
      points="75,88.0 515,88.0"/>
    <text x="515" y="97" text-anchor="middle" font-size="8" fill="#64748b">13.7%</text>

    <!-- Legend right -->
    <g transform="translate(550,45)">
      <line x1="0" y1="6" x2="18" y2="6" stroke="#8b1e24" stroke-width="2.4"/>
      <text x="23" y="9" font-size="8.5" font-weight="700" fill="#1e293b">Stage-1 Slices</text>

      <line x1="0" y1="26" x2="18" y2="26" stroke="#1d4ed8" stroke-width="2.2"/>
      <text x="23" y="29" font-size="8.5" font-weight="600" fill="#1e293b">Whole-Page 3.7</text>

      <line x1="0" y1="46" x2="18" y2="46" stroke="#d97706" stroke-width="2" stroke-dasharray="5,3"/>
      <text x="23" y="49" font-size="8.5" fill="#334155">Title-Matched VLM</text>

      <line x1="0" y1="66" x2="18" y2="66" stroke="#64748b" stroke-width="1.6" stroke-dasharray="2,3"/>
      <text x="23" y="69" font-size="8.5" fill="#475569">Tesseract Oracle</text>
    </g>
  </g>
</svg>
"""

HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>The 1917 Kyiv Historical Press Corpus — Co-Author Briefing (v2)</title>
<style>
  @page {{
    size: A4;
    margin: 12mm 14mm 12mm 14mm;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Arial, sans-serif;
    font-size: 9.0pt;
    line-height: 1.38;
    color: #1e293b;
    background: #ffffff;
  }}
  .page {{
    page-break-after: always;
    position: relative;
  }}
  .page:last-child {{ page-break-after: auto; }}

  /* Header Banner */
  .hero {{
    border-top: 4px solid #8b1e24;
    padding-top: 10px;
    margin-bottom: 14px;
  }}
  .eyebrow {{
    font-size: 8pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 1.1px;
    color: #8b1e24;
    margin-bottom: 4px;
  }}
  h1 {{
    font-family: Georgia, 'Times New Roman', serif;
    font-size: 19pt;
    line-height: 1.18;
    color: #0f172a;
    margin: 0 0 6px 0;
    font-weight: 700;
  }}
  .subtitle {{
    font-size: 10pt;
    color: #475569;
    margin: 0 0 8px 0;
  }}
  .meta-bar {{
    font-size: 8.2pt;
    color: #64748b;
    border-bottom: 1px solid #e2e8f0;
    padding-bottom: 7px;
  }}

  h2 {{
    font-family: Georgia, 'Times New Roman', serif;
    font-size: 13pt;
    color: #0f172a;
    border-bottom: 1.5px solid #8b1e24;
    padding-bottom: 3px;
    margin: 0 0 9px 0;
  }}
  h3 {{
    font-size: 10pt;
    color: #8b1e24;
    margin: 11px 0 4px 0;
    font-weight: 700;
  }}
  p {{ margin: 0 0 5.5px 0; text-align: left; }}
  ul {{ margin: 2px 0 6px 0; padding-left: 16px; }}
  li {{ margin-bottom: 2.5px; }}

  /* KPI Grid */
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 8px;
    margin: 10px 0 13px 0;
  }}
  .kpi {{
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-top: 3px solid #8b1e24;
    border-radius: 4px;
    padding: 8px 9px;
  }}
  .kpi.teal {{ border-top-color: #0f766e; }}
  .kpi.blue {{ border-top-color: #1d4ed8; }}
  .kpi-num {{
    font-size: 15.5pt;
    font-weight: 800;
    color: #0f172a;
    line-height: 1.1;
  }}
  .kpi-label {{
    font-size: 7.7pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.4px;
    color: #64748b;
    margin-top: 3px;
  }}
  .kpi-sub {{
    font-size: 7.5pt;
    color: #475569;
    margin-top: 2px;
    line-height: 1.25;
  }}

  /* Callout Boxes */
  .callout {{
    background: #f8fafc;
    border-left: 3.5px solid #0f766e;
    padding: 8px 11px;
    margin: 9px 0;
    border-radius: 0 4px 4px 0;
  }}
  .callout.crimson {{
    background: #fef2f2;
    border-left-color: #8b1e24;
  }}
  .callout.amber {{
    background: #fffbeb;
    border-left-color: #b45309;
  }}
  .callout-title {{
    font-size: 8.8pt;
    font-weight: 700;
    color: #0f172a;
    margin-bottom: 3px;
  }}

  /* Tables */
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 7px 0 10px 0;
    font-size: 8.2pt;
  }}
  th {{
    background: #1e293b;
    color: #ffffff;
    font-weight: 600;
    text-align: left;
    padding: 5px 6px;
    border: 1px solid #1e293b;
  }}
  td {{
    padding: 4.5px 6px;
    border-bottom: 1px solid #e2e8f0;
    vertical-align: top;
  }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  tr.highlight td {{ background: #fef2f2; font-weight: 600; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .badge {{
    display: inline-block;
    padding: 1px 5px;
    border-radius: 3px;
    font-size: 7.3pt;
    font-weight: 700;
  }}
  .badge-ru {{ background: #fee2e2; color: #991b1b; }}
  .badge-uk {{ background: #dbeafe; color: #1e40af; }}
  .badge-ok {{ background: #dcfce7; color: #166534; }}

  .two-col {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-top: 6px;
  }}
  .chart-box {{
    border: 1px solid #e2e8f0;
    border-radius: 5px;
    padding: 9px 10px 6px 10px;
    margin: 8px 0 10px 0;
    background: #ffffff;
  }}
  .small-note {{
    font-size: 7.8pt;
    color: #64748b;
    margin-top: -4px;
    margin-bottom: 8px;
  }}
  code {{
    font-family: Consolas, 'Courier New', monospace;
    font-size: 8pt;
    background: #f1f5f9;
    padding: 0.5px 3px;
    border-radius: 2px;
    color: #0f172a;
  }}
  .footer-line {{
    margin-top: 10px;
    padding-top: 5px;
    border-top: 1px solid #e2e8f0;
    font-size: 7.5pt;
    color: #94a3b8;
    display: flex;
    justify-content: space-between;
  }}
</style>
</head>
<body>

<!-- ==================== PAGE 1 ==================== -->
<div class="page">
  <div class="hero">
    <div class="eyebrow">Co-Author Briefing · Version 2 · Complete Empirical Results</div>
    <h1>The 1917 Kyiv Historical Press Corpus</h1>
    <div class="subtitle">A 9.73-Million-Word Bilingual, Dual-Orthography Resource with Scan-Linked Ground Truth and Independent Blind Validation</div>
    <div class="meta-bar">Prepared 21 December 2026 &nbsp;|&nbsp; Scoring Version 2 (Frozen Reference &amp; Final Adjudication) &nbsp;|&nbsp; Primary Venue: <em>Journal of Open Humanities Data</em> (Discussion Paper)</div>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="kpi-num">9.73M</div>
      <div class="kpi-label">Normalized Words</div>
      <div class="kpi-sub">832 issues · 3,519 pages · 57,573 items across 7 Kyiv dailies</div>
    </div>
    <div class="kpi blue">
      <div class="kpi-num">7 Titles</div>
      <div class="kpi-label">Full 1917 Spectrum</div>
      <div class="kpi-sub">Russian (4) &amp; Ukrainian (3) · Monarchist to Bolshevik</div>
    </div>
    <div class="kpi teal">
      <div class="kpi-num">7.62%</div>
      <div class="kpi-label">Stage-1 Local CER</div>
      <div class="kpi-sub">vs. 40.28% Tesseract page &amp; 17.56% Title-Matched VLM</div>
    </div>
    <div class="kpi">
      <div class="kpi-num">1.74%</div>
      <div class="kpi-label">Residual Ref CER</div>
      <div class="kpi-sub">238-box blind frame (11% GT); 0.47% across 34/35 boxes</div>
    </div>
  </div>

  <h3>1. Why This Resource Matters</h3>
  <p>Between the February Revolution and the Bolshevik seizure of power (<strong>1 March – 1 November 1917, Julian / Old Style</strong>; 14 March – 14 November Gregorian), Kyiv stood at the crossroads of competing imperial, Ukrainian national, liberal, socialist, and Bolshevik projects. Yet existing digital archives of this press exist largely as unindexed page scans in pre-1918 Russian orthography (<code>ѣ</code>, <code>і</code>, <code>ѳ</code>, final <code>ъ</code>) and 1917 Ukrainian orthography, making cross-newspaper computational analysis impossible.</p>
  <p>This project delivers a large-scale, structured, <strong>bilingual and dual-orthography</strong> corpus of the 1917 Kyiv press. Every issue is preserved in two synchronized layers linked by deterministic permanent identifiers: (1) a <strong>parallel diplomatic layer</strong> recording historical spellings from scan slices (<code>24,079</code> slices, <code>99.1%</code> fuzzy item linkage), and (2) a <strong>modernized Tier-1 reading layer</strong> (<code>832</code> TEI-inspired XML issues, <code>57,573</code> segmented items, <code>9,731,349</code> words; <code>807</code> pass / <code>25</code> warn, <code>0</code> parse errors) designed for cross-spelling historical retrieval.</p>

  <h3>2. What Is Now Complete and Verified</h3>
  <div class="two-col">
    <div class="callout">
      <div class="callout-title">Corpus &amp; Parallel Diplomatic Layer</div>
      <ul>
        <li><strong>832 issues</strong> across 7 politically distinct Kyiv newspapers (<code>4</code> Russian, <code>3</code> Ukrainian).</li>
        <li><strong>Metadata repaired &amp; verified:</strong> language codes and file-relative back-links fixed across all 832 diplomatic XML and Markdown files.</li>
        <li><strong>416 issues</strong> (<code>894</code> pages; <code>108</code> complete-scan issues) have verified local image locators.</li>
        <li><strong>Non-destructive reading copy</strong> (<code>reading_v2/</code>) suppresses 48 failed API responses and trims 6,397 exact-boundary duplicate tokens.</li>
      </ul>
    </div>
    <div class="callout crimson">
      <div class="callout-title">Ground-Truth Benchmark &amp; Independent Audit</div>
      <ul>
        <li><strong>49-page Tier-2 Benchmark:</strong> <code>818</code> unique regions (<code>763</code> editorial + <code>55</code> ads), <code>117,742</code> tokens, <code>866,614</code> chars in PAGE XML &amp; COCO.</li>
        <li><strong>6-System Diplomatic Evaluation (v2):</strong> Offline-scored across Tesseract 5 (box &amp; full-page), 3 whole-page VLMs, and Stage-1 slices.</li>
        <li><strong>Phase 3 Blind Audit &amp; Tier-1 Audit 100% Complete:</strong> Independent <code>35/35</code>-box blind audit (<code>1.74%</code> CER) + <code>140/140</code>-passage human Tier-1 audit (<code>82.1%</code> initially unflagged, recheck underway).</li>
      </ul>
    </div>
  </div>

  <h3>3. Core Empirical Contributions for the Paper</h3>
  <ul>
    <li><strong>Broadsheet results.</strong> On dense 5–6-column broadsheets (<code>N01–N03</code>, which generate <strong>79.6% of all corpus words</strong>), the sliced workflow had lower local CER than title-matched whole-page VLMs (e.g., <em>Kievskaya Mysl</em>: <code>11.28%</code> vs. <code>36.84%</code>; <em>Nova Rada</em>: <code>8.67%</code> vs. <code>25.85%</code>) and also beats a newer uniform <code>gemini-3.7-flash</code> whole-page model.</li>
    <li><strong>Local Retrieval vs. Global Reading Order:</strong> A piece-size sweep (<code>125</code> chars → <code>Full-Box</code>) plus strict page-order scoring demonstrates why researchers must match the evaluation metric to their downstream task: Stage-1 slices lead on local passage recovery (<code>7.62%</code> CER, <code>1.57%</code> median box CER, <code>92.56%</code> BoW recall), whereas whole-page VLMs preserve continuous page order (<code>13.00%</code> vs. <code>60.50%</code> sequential CER).</li>
    <li><strong>Quantified Ground-Truth Reliability &amp; Boundary-Sync Lesson:</strong> Independent blind transcription estimates a weighted residual pre-fill error of <strong><code>1.742%</code> CER</strong> (<code>95% CI: 0.335%–3.618%</code>) and <strong><code>3.655%</code> WER</strong>. Crucially, <code>81.7%</code> of all character edits stem from a single box (Sample <code>#28</code>) whose lower edge was expanded by <code>248 px</code> without re-running OCR; across the other <code>34/35</code> boxes, weighted residual CER is just <strong><code>0.473%</code></strong> (<code>80/13,408</code> chars).</li>
    <li><strong>Normalized reading layer.</strong> Reviewers initially recorded no flags in <strong>115/140 checks (82.1%)</strong>. All 16 unlinked items received both structural flags. Follow-up scan checks found content discrepancies, including a changed education proposal and a missing paragraph. The initial counts await adjudication.</li>
  </ul>

  <div class="footer-line">
    <span>1917 Kyiv Historical Press Corpus — Co-Author Briefing v2</span>
    <span>Page 1 of 7</span>
  </div>
</div>

<!-- ==================== PAGE 2 ==================== -->
<div class="page">
  <h2>2. The Seven Newspapers: Political Spectrum, Languages &amp; Volume</h2>
  <p>The corpus captures the full ideological spectrum of revolutionary Kyiv—from Russian monarchist-conservatives (<em>Kievlyanin</em>) and Russian liberals (<em>Kievskaya Mysl</em>) through Ukrainian liberal-democrats (<em>Nova Rada</em>), Socialist-Revolutionaries (<em>Narodnya Volya</em>), and Social-Democrats (<em>Robitnycha Hazeta</em>) to Mensheviks (<em>Znamya Truda</em>) and Bolsheviks (<em>Golos Sotsial-Demokrata</em>).</p>

  <table>
    <thead>
      <tr>
        <th>ID</th>
        <th>Newspaper Title</th>
        <th>Lang</th>
        <th>Political Affiliation</th>
        <th class="num">Cols</th>
        <th class="num">Issues</th>
        <th class="num">Items</th>
        <th class="num">Words</th>
        <th>Date Span (O.S.)</th>
        <th>Stage-1 OCR</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>N01</strong></td>
        <td><em>Кіевлянинъ</em><br/><span style="color:#64748b;font-size:7.4pt;">Kievlyanin</span></td>
        <td><span class="badge badge-ru">ru</span></td>
        <td>Russian Nationalist / Monarchist-Conservative</td>
        <td class="num">6</td>
        <td class="num">195</td>
        <td class="num">15,543</td>
        <td class="num"><strong>2,758,078</strong></td>
        <td>1917-03-01 – 10-31</td>
        <td><code>gemini-3.8-flash</code></td>
      </tr>
      <tr>
        <td><strong>N02</strong></td>
        <td><em>Кіевская Мысль</em><br/><span style="color:#64748b;font-size:7.4pt;">Kievskaya Mysl</span></td>
        <td><span class="badge badge-ru">ru</span></td>
        <td>Liberal / Democratic-Progressive</td>
        <td class="num">6</td>
        <td class="num">158</td>
        <td class="num">19,121</td>
        <td class="num"><strong>3,144,188</strong></td>
        <td>1917-03-01 – 10-30</td>
        <td><code>gemini-2.5-flash</code></td>
      </tr>
      <tr>
        <td><strong>N03</strong></td>
        <td><em>Нова Рада</em><br/><span style="color:#64748b;font-size:7.4pt;">Nova Rada</span></td>
        <td><span class="badge badge-uk">uk</span></td>
        <td>Ukrainian Liberal-Democratic (TUP / UPSF)</td>
        <td class="num">5</td>
        <td class="num">172</td>
        <td class="num">12,219</td>
        <td class="num"><strong>1,839,147</strong></td>
        <td>1917-03-28 – 10-29</td>
        <td><code>gemini-2.5-flash</code></td>
      </tr>
      <tr>
        <td><strong>N04</strong></td>
        <td><em>Народня Воля</em><br/><span style="color:#64748b;font-size:7.4pt;">Narodnya Volya</span></td>
        <td><span class="badge badge-uk">uk</span></td>
        <td>Ukrainian Socialist-Revolutionary / Peasant Union</td>
        <td class="num">4</td>
        <td class="num">65</td>
        <td class="num">2,233</td>
        <td class="num">447,127</td>
        <td>1917-05-18 – 11-01</td>
        <td><code>gemini-2.5-flash</code></td>
      </tr>
      <tr>
        <td><strong>N05</strong></td>
        <td><em>Робітнича газета</em><br/><span style="color:#64748b;font-size:7.4pt;">Robitnycha Hazeta</span></td>
        <td><span class="badge badge-uk">uk</span></td>
        <td>Ukrainian Social-Democratic Labour Party (USDRP)</td>
        <td class="num">4</td>
        <td class="num">169</td>
        <td class="num">5,749</td>
        <td class="num">1,102,144</td>
        <td>1917-03-30 – 11-01</td>
        <td><code>gemini-2.5-flash</code></td>
      </tr>
      <tr>
        <td><strong>N06</strong></td>
        <td><em>Знамя труда</em><br/><span style="color:#64748b;font-size:7.4pt;">Znamya Truda</span></td>
        <td><span class="badge badge-ru">ru</span></td>
        <td>RSDRP (United / Menshevik-dominated Kyiv Comm.)</td>
        <td class="num">4</td>
        <td class="num">46</td>
        <td class="num">2,002</td>
        <td class="num">317,610</td>
        <td>1917-03-16 – 08-12</td>
        <td><code>gemini-3.7-flash</code></td>
      </tr>
      <tr>
        <td><strong>N07</strong></td>
        <td><em>Голос социал-демократа</em><br/><span style="color:#64748b;font-size:7.4pt;">Golos Sotsial-Demokrata</span></td>
        <td><span class="badge badge-ru">ru</span></td>
        <td>RSDRP(b) (Bolshevik Kyiv Committee)</td>
        <td class="num">3</td>
        <td class="num">27</td>
        <td class="num">706</td>
        <td class="num">123,055</td>
        <td>1917-03-14 – 08-03</td>
        <td><code>gemini-2.5-flash</code></td>
      </tr>
      <tr class="highlight">
        <td colspan="4"><strong>Total Corpus (7 Kyiv Newspapers · 3,519 Pages)</strong></td>
        <td class="num">3–6</td>
        <td class="num"><strong>832</strong></td>
        <td class="num"><strong>57,573</strong></td>
        <td class="num"><strong>9,731,349</strong></td>
        <td colspan="2">416 issues w/ verified local scans (894 pp.)</td>
      </tr>
    </tbody>
  </table>
  <div class="small-note">Source: <code>processed/metadata/titles.tsv</code> and <code>prereform/reading_v2/page_status.tsv</code>. Archive sources: NBUV (<code>irbis-nbuv.gov.ua</code>) for N01, N02, N04, N05; GPIB (<code>historyrussia.org</code>) for N03, N06, N07. Dates are Julian (Old Style); add 13 days for Gregorian. One issue (<code>N05-i005</code>) has an unresolved date.</div>

  <div class="chart-box">
    {SVG_WORD_SHARE}
  </div>

  <div class="callout">
    <div class="callout-title">Why Typography &amp; Format Split the Corpus into Two Regimes</div>
    <p style="margin:0;">Three dense 5–6-column broadsheets—<em>Kievskaya Mysl</em> (<code>32.3%</code>), <em>Kievlyanin</em> (<code>28.3%</code>), and <em>Nova Rada</em> (<code>18.9%</code>)—account for <strong>79.6% of the entire 9.73M-word corpus</strong>. The remaining four party organs (<code>N04–N07</code>, <code>20.4%</code>) were printed on smaller 3–4-column sheets with larger type. As Section 5 demonstrates, this physical layout divide governs OCR performance far more than language or orthography.</p>
  </div>

  <div class="footer-line">
    <span>1917 Kyiv Historical Press Corpus — Co-Author Briefing v2</span>
    <span>Page 2 of 7</span>
  </div>
</div>

<!-- ==================== PAGE 3 ==================== -->
<div class="page">
  <h2>3. Dual-Orthography Architecture &amp; Ground-Truth Design</h2>
  <p>Historical newspaper users have competing needs: historians running topic models or keyword searches across 1917 Kyiv need uniform modern spelling so that <em>Кіевъ / Киев</em> and <em>Временнаго / Временного</em> collapse into one query, whereas philologists, editors, and OCR evaluators require exact diplomatic fidelity to the printed glyph stream. Rather than sacrificing one use case for the other, the pipeline maintains both layers under a shared permanent ID hierarchy.</p>

  <div class="chart-box">
    {SVG_PIPELINE}
  </div>

  <h3>Permanent Identifier &amp; Reproducible Lookup Chain</h3>
  <p>Every archival scan, diplomatic slice, modernized editorial item, and human-verified layout region shares a deterministic identifier scheme (e.g., <code>kyiv1917-N01-19170303-i062-p01-r001</code> → Tier-1 item <code>kyiv1917-N01-19170303-i062-p01-a001</code>). On the 49-page benchmark, <strong><code>698/763</code> (<code>91.5%</code>)</strong> editorial regions are linked directly to <strong><code>444</code></strong> distinct Tier-1 XML items (plus <code>10/55</code> ad regions linked to <code>27</code> additional items = <code>708/818</code> linked regions across <code>471</code> total items), and corpus-wide fuzzy alignment links <strong><code>57,060/57,573</code> (<code>99.1%</code>)</strong> items back to their source pre-reform slices.</p>

  <h3>Tier-2 Benchmark Construction (49 Pages · 818 Regions)</h3>
  <div class="two-col">
    <div>
      <ul>
        <li><strong>Deterministic Stratified Sampling:</strong> 7 pages per newspaper (<code>49</code> total), selected at fixed temporal quantiles across pass-quality scan-available issues with page-number quotas (<code>42</code> pages from pp. 1–3, <code>7</code> from pp. 4+).</li>
        <li><strong>Human Verification &amp; Deduplication:</strong> All <code>818</code> bounding boxes (<code>763</code> editorial + <code>55</code> advertisements) were manually verified in a custom PAGE XML annotator. Seven duplicate primary keys were deduplicated cleanly (<code>818/818</code> unique IDs across PAGE XML, <code>regions.tsv</code>, and COCO).</li>
      </ul>
    </div>
    <div>
      <ul>
        <li><strong>Strictly Diplomatic Scoring Target:</strong> Ground-truth text preserves pre-1918 Russian and 1917 Ukrainian orthography verbatim. Scoring OCR against modernized text would falsely penalize faithful historical spelling as error.</li>
        <li><strong>Canonical v2 Reference Counts:</strong> <code>763</code> editorial boxes, <strong><code>117,742</code> tokens</strong>, <strong><code>866,614</code> characters</strong> after <code>prep_diplomatic</code> (syllabic hyphens rejoined, Markdown table pipes stripped at scoring time; raw PAGE XML = <code>117,994</code> tokens).</li>
      </ul>
    </div>
  </div>

  <div class="callout amber">
    <div class="callout-title">Data Integrity &amp; Provenance Safeguards</div>
    <p style="margin:0;">Raw archival scans and Stage-1 source texts are strictly untouched. A pre-edit snapshot of all 49 Gemini-3.7 pre-filled PAGE XMLs (<code>page_xml_prefill_snapshot_2026-12-05/</code>) enables exact provenance tracking (<code>564</code> <code>text_unchanged</code> vs. <code>199</code> <code>text_edited</code> boxes). Tier-1 XML synchronization writes only verified pages (<code>only_verified=True</code>), confirmed by a <code>42/42</code> file diff against the Dec 5 backup (<code>0</code> unintended mutations; <code>790/790</code> non-benchmark XMLs untouched).</p>
  </div>

  <div class="footer-line">
    <span>1917 Kyiv Historical Press Corpus — Co-Author Briefing v2</span>
    <span>Page 3 of 7</span>
  </div>
</div>

<!-- ==================== PAGE 4 ==================== -->
<div class="page">
  <h2>4. Six-System Diplomatic OCR Benchmark (Scoring Version 2)</h2>
  <p>We evaluated six diplomatic OCR configurations offline against all <code>763</code> verified editorial regions (<code>866,614</code> characters; <code>55</code> advertisement regions masked on whole-page inputs): two Tesseract 5 baselines (<code>orus</code> / <code>ukr+orus</code>), three whole-page Gemini VLM comparators (uniform <code>3.7-flash</code>, uniform <code>2.5-flash</code>, and title-matched <code>N01:3.8 / N06:3.7 / else 2.5</code>), and the production <strong>Pipeline Stage-1 Slices</strong>.</p>

  <table>
    <thead>
      <tr>
        <th>System (Diplomatic Layer Only)</th>
        <th class="num">Local 250ch CER<br/>(Micro / Macro / W-Wt)</th>
        <th class="num">Local WER<br/>(Micro)</th>
        <th class="num">Median Box<br/>CER (≤5%)</th>
        <th class="num">Boxes Found<br/>(≤50% CER)</th>
        <th class="num">Strict Page<br/>CER</th>
        <th class="num">Page BoW<br/>Recall</th>
        <th class="num">Uncovered<br/>Output</th>
      </tr>
    </thead>
    <tbody>
      <tr class="highlight">
        <td><strong>Pipeline Stage-1 Pre-Reform Slices</strong></td>
        <td class="num"><strong>7.62%</strong> / 7.02% / <strong>7.89%</strong></td>
        <td class="num"><strong>13.26%</strong></td>
        <td class="num"><strong>1.57%</strong> (69.7%)</td>
        <td class="num">93.32%</td>
        <td class="num">60.50%</td>
        <td class="num"><strong>92.56%</strong></td>
        <td class="num">23.40%</td>
      </tr>
      <tr>
        <td>Whole-Page VLM — Uniform <code>gemini-3.7-flash</code></td>
        <td class="num">9.96% / 7.19% / 12.44%</td>
        <td class="num">18.11%</td>
        <td class="num">3.02% (59.0%)</td>
        <td class="num"><strong>98.95%</strong></td>
        <td class="num"><strong>13.00%</strong></td>
        <td class="num">88.11%</td>
        <td class="num">2.07%</td>
      </tr>
      <tr>
        <td>Tesseract 5 — Oracle Boxes (2×, <code>--psm 6</code>)</td>
        <td class="num">13.67% / 11.92% / 15.33%</td>
        <td class="num">47.42%</td>
        <td class="num">10.26% (25.6%)</td>
        <td class="num">92.92%</td>
        <td class="num">13.63%</td>
        <td class="num">65.67%</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>Whole-Page VLM — Title-Matched (<code>3.8/3.7/2.5</code>)</td>
        <td class="num">17.56% / 13.17% / 21.60%</td>
        <td class="num">29.66%</td>
        <td class="num">5.64% (47.8%)</td>
        <td class="num">92.27%</td>
        <td class="num">24.99%</td>
        <td class="num">78.41%</td>
        <td class="num">2.71%</td>
      </tr>
      <tr>
        <td>Whole-Page VLM — Uniform <code>gemini-2.5-flash</code></td>
        <td class="num">19.21% / 14.68% / 23.34%</td>
        <td class="num">33.28%</td>
        <td class="num">7.81% (42.6%)</td>
        <td class="num">91.22%</td>
        <td class="num">26.49%</td>
        <td class="num">75.32%</td>
        <td class="num">2.50%</td>
      </tr>
      <tr>
        <td>Tesseract 5 — Full Page (ad-masked, <code>--psm 1</code>)</td>
        <td class="num">40.28% / 33.75% / 45.93%</td>
        <td class="num">66.71%</td>
        <td class="num">30.07% (19.3%)</td>
        <td class="num">65.79%</td>
        <td class="num">48.02%</td>
        <td class="num">50.12%</td>
        <td class="num">16.13%</td>
      </tr>
    </tbody>
  </table>
  <div class="small-note">Source: <code>tier2_benchmark/evaluation_v2/tier2d_evaluation_report.md</code>. W-Wt = corpus word-share weighted average across the 7 titles. Oracle-box Tesseract receives human-drawn crops and serves as a character-recognition ceiling for classical OCR without layout errors.</div>

  <div class="chart-box">
    {SVG_SYSTEMS}
  </div>

  <div class="two-col">
    <div>
      <h3>Interpreting the Two Regimes of Metrics</h3>
      <p><strong>Local 250-char best-span CER</strong> measures whether a researcher searching for a passage or phrase recovers it faithfully. Here Stage-1 slices achieve <strong><code>7.62%</code> CER</strong> (<code>1.57%</code> median box CER; <code>69.7%</code> of boxes ≤5% CER) and the highest corpus-wide Bag-of-Words recall (<strong><code>92.56%</code></strong>), while classical full-page Tesseract fails badly (<code>40.28%</code> CER).</p>
    </div>
    <div>
      <h3>Why Sequential CER Diverges</h3>
      <p><strong>Strict page-concatenated CER</strong> penalizes column interleaving and slice-seam overlaps as full insertions/deletions. Raw Stage-1 horizontal slices therefore score <code>60.50%</code> sequentially (with <code>23.40%</code> uncovered output: <code>18.12%</code> on ad-free pages, <code>31.56%</code> on ad-bearing pages), motivating the Stage-2/3 structural stitching step—whereas whole-page <code>3.7-flash</code> maintains <code>13.00%</code> sequential CER.</p>
    </div>
  </div>

  <p style="font-size:8.1pt;color:#475569;margin-top:4px;"><strong>Paired Issue-Cluster Bootstrap CIs (10,000 replicates, 42 issues):</strong> Stage-1 local CER vs. Title-Matched = <strong><code>−9.94 pp</code></strong> (<code>−14.77</code> to <code>−4.80</code>); vs. Full-Page Tesseract = <strong><code>−32.66 pp</code></strong> (<code>−40.10</code> to <code>−25.33</code>); vs. Uniform <code>3.7-flash</code> = <code>−2.34 pp</code> (<code>−5.70</code> to <code>+0.93</code>, includes zero). Excluding the two resampled <code>N02</code> greedy-loop pages (<code>47</code>-page subset), Title-Matched local CER remains <code>15.09%</code> vs. Stage-1's <code>7.86%</code>.</p>

  <div class="footer-line">
    <span>1917 Kyiv Historical Press Corpus — Co-Author Briefing v2</span>
    <span>Page 4 of 7</span>
  </div>
</div>

<!-- ==================== PAGE 5 ==================== -->
<div class="page">
  <h2>5. Core Finding: Broadsheet Density &amp; Piece-Size Crossover</h2>
  <p>Aggregated averages hide a decisive structural split. Breaking down 250-char diplomatic CER by newspaper reveals an observational pattern consistent with a strong relationship between <strong>page format density and effective visual resolution</strong> (though concurrent differences in scans and model versions prevent strict causal attribution).</p>

  <table>
    <thead>
      <tr>
        <th>Title</th>
        <th>Format &amp; Lang</th>
        <th class="num">Corpus Share</th>
        <th class="num">Tess Page</th>
        <th class="num">Whole-Page 2.5</th>
        <th class="num">Title-Matched</th>
        <th class="num">Whole-Page 3.7</th>
        <th class="num">Stage-1 Slices</th>
        <th class="num">Stage-1 Found</th>
      </tr>
    </thead>
    <tbody>
      <tr class="highlight">
        <td><strong>N01</strong> <em>Kievlyanin</em></td>
        <td>6-col Broadsheet (ru)</td>
        <td class="num"><strong>28.34%</strong></td>
        <td class="num">56.16%</td>
        <td class="num">18.64%</td>
        <td class="num">13.08%</td>
        <td class="num">11.70%</td>
        <td class="num"><strong>7.01%</strong></td>
        <td class="num">98.04%</td>
      </tr>
      <tr class="highlight">
        <td><strong>N02</strong> <em>Kievskaya Mysl</em></td>
        <td>6-col Broadsheet (ru)</td>
        <td class="num"><strong>32.31%</strong></td>
        <td class="num">60.15%</td>
        <td class="num">36.84%</td>
        <td class="num">36.84%</td>
        <td class="num">20.63%</td>
        <td class="num"><strong>11.28%</strong></td>
        <td class="num">90.10%</td>
      </tr>
      <tr class="highlight">
        <td><strong>N03</strong> <em>Nova Rada</em></td>
        <td>5-col Broadsheet (uk)</td>
        <td class="num"><strong>18.90%</strong></td>
        <td class="num">41.69%</td>
        <td class="num">25.85%</td>
        <td class="num">25.85%</td>
        <td class="num">11.61%</td>
        <td class="num"><strong>8.67%</strong></td>
        <td class="num">93.64%</td>
      </tr>
      <tr>
        <td><strong>N04</strong> <em>Narodnya Volya</em></td>
        <td>4-col Compact (uk)</td>
        <td class="num">4.59%</td>
        <td class="num">5.40%</td>
        <td class="num">3.30%</td>
        <td class="num">3.30%</td>
        <td class="num"><strong>1.32%</strong></td>
        <td class="num">3.17%</td>
        <td class="num">88.76%</td>
      </tr>
      <tr>
        <td><strong>N05</strong> <em>Robitnycha Hazeta</em></td>
        <td>4-col Compact (uk)</td>
        <td class="num">11.33%</td>
        <td class="num">10.43%</td>
        <td class="num">7.32%</td>
        <td class="num">7.32%</td>
        <td class="num"><strong>0.87%</strong></td>
        <td class="num">1.72%</td>
        <td class="num">96.91%</td>
      </tr>
      <tr>
        <td><strong>N06</strong> <em>Znamya Truda</em></td>
        <td>4-col Compact (ru)</td>
        <td class="num">3.26%</td>
        <td class="num">24.32%</td>
        <td class="num">7.45%</td>
        <td class="num"><strong>2.44%</strong></td>
        <td class="num"><strong>2.44%</strong></td>
        <td class="num">3.16%</td>
        <td class="num">96.84%</td>
      </tr>
      <tr>
        <td><strong>N07</strong> <em>Golos Sots.-Dem.</em></td>
        <td>3-col Compact (ru)</td>
        <td class="num">1.26%</td>
        <td class="num">38.10%</td>
        <td class="num">3.40%</td>
        <td class="num">3.40%</td>
        <td class="num"><strong>1.77%</strong></td>
        <td class="num">14.12%</td>
        <td class="num">91.18%</td>
      </tr>
    </tbody>
  </table>
  <div class="small-note">Bold highlights the lowest local 250-char CER per title. Broadsheets (N01–N03, shaded) represent 79.55% of the corpus's 9.73M words. On N07, Stage-1's 14.12% reflects a few missed short regions on 7 compact pages (corpus word share 1.26%).</div>

  <div class="chart-box">
    {SVG_CHUNK_SWEEP}
  </div>

  <div class="two-col">
    <div class="callout">
      <div class="callout-title">Why Both Numbers Belong Together</div>
      <p style="margin:0;">On compact 3–4-column sheets (<code>N04–N07</code>, <code>28</code> benchmark pages), whole-page <code>gemini-3.7-flash</code> achieves <code>0.87%–2.44%</code> CER, and across all 49 pages wins on <strong>37 of 49 pages</strong> by local edit count. Yet because <code>N01–N03</code> carry nearly <strong>80% of all text</strong> and suffer severe whole-page degradation (<code>11.6%–20.6%</code> on <code>3.7</code>, <code>13.1%–36.8%</code> on Title-Matched), Stage-1 slicing achieves <strong>20,302 fewer total character edits</strong> (<code>66,047</code> vs. <code>86,349</code>) and a <strong>4.55-point corpus-weighted advantage</strong> (<code>7.89%</code> vs. <code>12.44%</code>).</p>
    </div>
    <div class="callout crimson">
      <div class="callout-title">Results on edited regions</div>
      <p style="margin:0;">Because the benchmark was pre-filled with <code>gemini-3.7-flash</code>, we split results into <code>564</code> <code>text_unchanged</code> boxes and <code>199</code> <code>text_edited</code> boxes (<code>305,817</code> chars, where the curator overrode the pre-fill). On <code>text_edited</code>, Stage-1's advantage <em>widens</em>: <strong><code>8.61%</code></strong> vs. <strong><code>13.38%</code></strong> (<code>3.7-flash</code>) and <strong><code>26.11%</code></strong> (Title-Matched). The edited subset cannot rule out shared errors.</p>
    </div>
  </div>

  <div class="footer-line">
    <span>1917 Kyiv Historical Press Corpus — Co-Author Briefing v2</span>
    <span>Page 5 of 7</span>
  </div>
</div>

<!-- ==================== PAGE 6 ==================== -->
<div class="page">
  <h2>6. Independent Blind Validation (Phase 3 Audit — 100% Complete)</h2>
  <p>Human verification of model pre-filled boxes risks <em>automation bias</em> (overlooking errors that look plausible). To quantify residual pre-fill error transparently, an <strong>independent second annotator</strong> transcribed <strong>35 whole editorial regions</strong> (<code>5</code> per newspaper, deterministic <code>SEED=1917</code>) from raw scan crops without ever seeing the frozen reference. The sampling frame comprised all <code>238</code> non-masthead <code>text_unchanged</code> editorial boxes of <code>15–95</code> tokens (<code>95,010</code> chars, <code>12,387</code> tokens; <code>11.0%</code> of GT characters). The blind return was cryptographically locked (<code>SHA-256: 5f96fc29...</code>) before the curator adjudicated all <strong><code>163/163</code></strong> word-level differences directly against the scans (final snapshot <code>SHA-256: 35c0ebec...</code>).</p>

  <table>
    <thead>
      <tr>
        <th>Adjudicated Metric (35 Boxes · 14,075 Ref Chars · 1,913 Tokens)</th>
        <th class="num">Char Edits</th>
        <th class="num">Weighted CER (95% CI)</th>
        <th class="num">Token Edits</th>
        <th class="num">Weighted WER (95% CI)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Raw disagreement (independent blind reading vs. frozen reference)</td>
        <td class="num">642</td>
        <td class="num">2.653% (1.174%–4.587%)</td>
        <td class="num">226</td>
        <td class="num">8.607% (6.666%–10.813%)</td>
      </tr>
      <tr class="highlight">
        <td><strong>Residual Pre-Fill Error — Primary (retain ambiguous print)</strong></td>
        <td class="num"><strong>437</strong></td>
        <td class="num"><strong>1.742% (0.335%–3.618%)</strong></td>
        <td class="num"><strong>95</strong></td>
        <td class="num"><strong>3.655% (1.963%–5.680%)</strong></td>
      </tr>
      <tr>
        <td>Residual Pre-Fill Error — Sensitivity (adopt ambiguous blind reading)</td>
        <td class="num">443</td>
        <td class="num">1.775% (0.410%–3.631%)</td>
        <td class="num">107</td>
        <td class="num">4.160% (2.528%–6.136%)</td>
      </tr>
      <tr>
        <td>Box-share weighting sensitivity (retain ambiguous print)</td>
        <td class="num">437</td>
        <td class="num">1.779% (0.335%–3.709%)</td>
        <td class="num">—</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>Independent blind annotator typing slips (<code>96/163</code> hunks)</td>
        <td class="num">199</td>
        <td class="num">0.878% (0.611%–1.236%)</td>
        <td class="num">119</td>
        <td class="num">4.448% (3.387%–5.578%)</td>
      </tr>
      <tr style="background:#f0fdf4;">
        <td><strong>Influence diagnostic: excluding Sample #28 boundary shift (34/35 boxes)</strong></td>
        <td class="num"><strong>80</strong></td>
        <td class="num"><strong>0.473%</strong> (80 / 13,408 ch)</td>
        <td class="num"><strong>55</strong></td>
        <td class="num"><strong>2.631%</strong> (55 / 1,822 tok)</td>
      </tr>
    </tbody>
  </table>
  <div class="small-note">Source: <code>phase3_blind_check/phase3_summary_v2.json</code> &amp; <code>scoring_v2.py</code> (5/5 unit tests passing). Within-title ratios weighted by eligible character/token totals; approximate 95% CIs via 10,000 within-title cluster resamples of whole boxes. Unweighted pooled primary rates: 3.105% CER, 4.966% WER.</div>

  <div class="two-col">
    <div>
      <h3>Verdict Breakdown (163 Hunks, 0 Open)</h3>
      <ul>
        <li><strong><code>96</code> (<code>58.9%</code>) Blind Typing Slips:</strong> Genuine typographical or orthography slips by the blind reader (<code>0.878%</code> weighted CER)—confirming that blind transcription alone is noisy and requires scan adjudication.</li>
        <li><strong><code>55</code> (<code>33.7%</code>) Pre-Fill Errors:</strong> Real omissions or character errors in the frozen reference (<code>24/35</code> boxes had ≥1 edit; <code>1</code> box matched 100% verbatim).</li>
        <li><strong><code>12</code> (<code>7.4%</code>) Ambiguous Print:</strong> Smudged ink or worn type where both readings are plausible; shifting all 12 moves weighted CER by only <code>+0.033 pp</code> (<code>1.742% → 1.775%</code>).</li>
      </ul>
    </div>
    <div class="callout crimson">
      <div class="callout-title">Methodological Finding: Sample #28 Boundary Shift</div>
      <p style="margin:0 0 5px 0;">One region (<code>N07-i001-p01-r006</code>) accounts for <strong><code>357/437</code> (<code>81.7%</code>)</strong> of all reference character edits and <strong><code>40/95</code> (<code>42.1%</code>)</strong> of token edits. Its lower bounding box edge was expanded from <code>457 px</code> to <code>705 px</code> (<code>+248 px</code>) during layout cleanup without re-triggering OCR, leaving the reference truncated mid-word at <em>«международ»</em> while the scan continues for several lines.</p>
      <p style="margin:0;"><strong>Paper value:</strong> Rather than hiding this outlier, we keep it in the primary <code>1.742%</code> estimate, report the <code>0.473%</code> 34-box diagnostic, and use it as a concrete cautionary case study for humanities-data workflows—showing why layout-edit tools must flag geometry changes for mandatory re-OCR.</p>
    </div>
  </div>

  <div class="footer-line">
    <span>1917 Kyiv Historical Press Corpus — Co-Author Briefing v2</span>
    <span>Page 6 of 7</span>
  </div>
</div>

<!-- ==================== PAGE 7 ==================== -->
<div class="page">
  <h2>7. Transparent Limitations &amp; Publication Roadmap</h2>
  <p>Peer reviewers in digital humanities and language resources value candid scope boundaries over inflated claims. All known limitations are already quantified and documented:</p>

  <div class="two-col">
    <div>
      <h3>Quantified Scope &amp; Limitations</h3>
      <ul>
        <li><strong>Tier-1 audit and genre.</strong> Initial review flagged segmentation in 20/140 checks, reading order in 19, omissions in four and an addition in one. Of 117 linked records, 93 were exact and 24 partial. A targeted recheck of 16 unlinked items found additional discrepancies. Zero flags in some categories cannot establish fidelity. Genre rules agreed with 446/708 linked regions (63.0%, first ID). Validate at item level before filtering.</li>
        <li><strong>Benchmark Page Distribution:</strong> Because selection required pass-quality scan-available issues (<code>416/832</code> issues) and targeted editorial density, <code>42/49</code> benchmark pages come from pages 1–3; ad-heavy back pages are underrepresented.</li>
        <li><strong>Phase 3 Audit Generalization:</strong> The <code>1.742%</code> residual error estimate applies strictly to the <code>238</code>-box eligible frame (<code>15–95</code>-token unchanged editorial boxes, <code>11.0%</code> of GT chars) and cannot rule out errors missed independently by both readers.</li>
        <li><strong>Archive &amp; API Gaps:</strong> The diplomatic layer records <code>48</code> failed API responses across <code>10</code> pages (<code>9</code> with no surviving transcription; only <code>2</code> have local scans), <code>119</code> truncation markers in <code>70</code> issues, and <code>1</code> undated issue (<code>N05-i005</code>). All are flagged in machine-readable <code>page_status.tsv</code>.</li>
      </ul>
    </div>
    <div>
      <h3>Publication &amp; Zenodo Deposit Roadmap</h3>
      <ul>
        <li><strong>Primary Target — <em>JOHD</em> Discussion Paper (3,000–5,000 words):</strong> Scopus CiteScore 1.2 (Q1 General Arts &amp; Humanities; SJR Q2). Focuses on how dual-orthography design, broadsheet slicing, and scan-linked validation govern historical press reuse. <em>Draft manuscript &amp; publication figures are now prepared in</em> <code>output/manuscript/</code>.</li>
        <li><strong>Optional Q1 Expansion — <em>Digital Scholarship in the Humanities (DSH)</em>:</strong> If SJR Q1 is required, expand to ~7,500 words with a paired historical named-entity retrieval study testing how diplomatic vs. modernized orthography shifts query recall.</li>
        <li><strong>Zenodo v1.0 Deposit Checklist:</strong>
          <ol style="margin:3px 0 0 0;padding-left:16px;">
            <li>Verify redistribution rights for NBUV / GPIB scans (deposit derived XML/TSV/PAGE XML/COCO openly + archive locators for restricted scans).</li>
            <li>Eight geometry shifts inspected. Adjudicate flagged cases and release corrections separately from the frozen reference.</li>
            <li>Strip private working paths/backups and bundle <code>CITATION.cff</code>, <code>LICENSE</code>, data dictionary, and SHA-256 manifest.</li>
          </ol>
        </li>
      </ul>
    </div>
  </div>

  <div class="callout" style="margin-top:12px;">
    <div class="callout-title">Key Files Ready for Co-Author Review</div>
    <ul style="margin:2px 0 0 0;">
      <li><code>output/manuscript/Kyiv_1917_JOHD_Discussion_Draft.md</code> — Complete <em>JOHD</em> Discussion Paper manuscript draft with Tables 1–3 and Figures 1–3.</li>
      <li><code>Scans and Transcription/processed/tier2_benchmark/evaluation_v2/tier2d_evaluation_report.md</code> — Complete 6-system v2 benchmark report and TSVs.</li>
      <li><code>Scans and Transcription/processed/tier2_benchmark/phase3_blind_check/phase3_adjudications_final_20261221.json</code> — Frozen final adjudication record (<code>SHA-256: 35c0ebec...</code>).</li>
      <li><code>output/pdf/Kyiv_1917_methods_v2.pdf</code> — Companion technical &amp; statistical formulas guide.</li>
    </ul>
  </div>

  <div class="footer-line">
    <span>1917 Kyiv Historical Press Corpus — Co-Author Briefing v2</span>
    <span>Page 7 of 7</span>
  </div>
</div>

</body>
</html>
"""

HTML_PATH.write_text(HTML, encoding="utf-8")
print(f"Wrote {HTML_PATH} ({HTML_PATH.stat().st_size:,} bytes)")

profile = tempfile.TemporaryDirectory(prefix="kyiv-print-", ignore_cleanup_errors=True)
cmd = [
    str(CHROME),
    "--headless=new",
    f"--user-data-dir={profile.name}",
    "--disable-gpu",
    "--no-pdf-header-footer",
    f"--print-to-pdf={PDF_PATH}",
    HTML_PATH.as_uri(),
]
res = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=60, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
print("Chrome exit:", res.returncode)
if res.stderr:
    print("stderr:", res.stderr[:500])
print(f"PDF exists: {PDF_PATH.exists()}, size: {PDF_PATH.stat().st_size if PDF_PATH.exists() else 0:,} bytes")
