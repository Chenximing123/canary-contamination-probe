"""Rebuild the Word paper with tables placed in their sections and refs at the end."""
import re
from pathlib import Path
from docx import Document
from docx.shared import Pt, Cm, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

ROOT = Path(r'E:\论文')
OUT = ROOT / 'Chen_Contamination_Detection.docx'
SECTIONS = ['01-introduction', '02-related-work', '03-method',
            '04-experiments', '05-discussion', '06-conclusion']

TABLES = {
    'Null calibration':
        ('tab:null', 'Uncontaminated controls (hard suite, n = 100). '
                     'Terra answers all nine renderings correctly, so its interval '
                     'collapses; Hydrogen misses three probes.',
         [['Model', 'question-level', 'evidence-level'],
          ['DeepSeek-Chat', '+3.3 [-6.0,+12.7]', '+7.0 [-3.0,+17.0]'],
          ['Qwen-Plus', '-1.3 [-8.0,+5.3]', '-0.7 [-7.7,+6.3]'],
          ['GPT-6.1-Terra', '0.0 [0.0,0.0]', '0.0 [0.0,0.0]'],
          ['Gemini-4-Hydrogen', '-0.3 [-2.7,+1.3]', '-1.0 [-3.0,0.0]']],
         [2.6, 2.8, 2.8]),
    'Which family carries the signal':
        ('tab:drop', 'Detector statistic by family (1.5B, hard suite).',
         [['Model', 'question-level', 'evidence-level'],
          ['Contaminated', '+1.3 [+0.3,+2.7]', '+48.3 [+42.0,+54.7]'],
          ['Uncontaminated', '+3.3 [-6.0,+12.7]', '+7.0 [-3.0,+17.0]']],
         [2.2, 3.0, 3.2]),
    'A worked example':
        ('tab:example', 'One item under five forms (easy suite; answer 1140 throughout).',
         [['Form', 'Rendering'],
          ['orig', 'Dro5 450, Kep2 740, Tas7 730, Sim3 410'],
          ['perm', 'Tas7 730, Dro5 450, Sim3 410, Kep2 740'],
          ['rrename', 'Tas2 450, Dro3 740, Len4 730, Len5 410'],
          ['paras', 'Dro5 450, Kep2 740, Tas7 730, Sim3 410'],
          ['table', 'four-column markdown table, same values']],
         [1.4, 7.1]),
    'Robustness across training budget':
        ('tab:dose', 'Dose-response (1.5B, hard suite, n = 100).',
         [['Epochs', '5', '12', '30', '60'],
          ['Seen-item accuracy', '17%', '25%', '100%', '100%'],
          ['Permutation drop', '+5', '+11', '+47', '+66']],
         [2.2, 1.5, 1.5, 1.5, 1.5]),
    'Robustness across model capability':
        ('tab:diff', 'Baseline accuracy (original form, n = 100).',
         [['Suite', '1.5B', '3B', '7B'],
          ['Hard (6 rows, percentage)', '0%', '5%', '5%'],
          ['Easy (4 rows, sum)', '58%', '50%', '99%']],
         [3.3, 1.6, 1.6, 1.6]),
}

FIGURES = {
    'Robustness across retrainings':
        ('fig:var', 'figures/variance.png',
         'Permutation drop across seven independent trainings; the dashed line is '
         'the mean.'),
}

# Fallback reference list, used only when build/main.bbl is missing. The normal
# path reads the bibliography from the LaTeX build so the two versions agree.
REFS = [
    'M. Safarzadeh et al., "SPENCE: A syntactic probe for detecting contamination in NL2SQL benchmarks," arXiv:2604.17771, 2026.',
    'Y. Lan et al., "The illusion of reasoning: Exposing evasive data contamination in LLMs via zero-CoT truncation," arXiv:2605.21856, 2026.',
    'D. Wu, X. He, S. Wang, and K. Sun, "BenchChecker: Assessing the credibility of bug-fixing benchmarks for LLMs," in Proc. USENIX Security, 2026, pp. 5077-5096.',
    'Z. Liu, H. Zeng, and H. Wei, "Provable joint decontamination for benchmarking multiple large language models," arXiv:2605.21543, 2026.',
    'J. Katzy et al., "The poisoned chalice of LLM evaluation report," arXiv:2607.07481, 2026.',
    'I. Arawjo, "How to run statistics over LLM judges and trust the results," arXiv:2609.35815, 2026.',
    'Qwen, A. Yang, B. Yang, et al., "Qwen2.5 technical report," arXiv:2412.15115, 2024.',
]


def strip_tex(s):
    s = re.sub(r'(?<!\\)%.*', '', s)          # drop TeX comments, keep '\%'
    s = re.sub(r'\\allowbreak\s*', '', s)
    s = re.sub(r'\\(cite|ref|label)\{[^}]*\}', '', s)
    s = re.sub(r'\\url\{([^}]*)\}', r'\1', s)
    s = re.sub(r'\\href\{[^}]*\}\{([^}]*)\}', r'\1', s)
    for cmd in ('emph', 'textbf', 'texttt', 'mbox'):
        s = re.sub(r'\\' + cmd + r'\{([^}]*)\}', r'\1', s)
    s = re.sub(r'\$([^$]*)\$', r'\1', s)
    s = re.sub(r'\\(mathcal|mathrm|mathit|text)\{([^{}]*)\}', r'\2', s)
    for a, b in [(r'\in', '\u2208'), (r'\Delta', '\u0394'), (r'\tau', '\u03c4'),
                 (r'\gets', '\u2190'), (r'\le', '\u2264'), (r'\ge', '\u2265')]:
        s = s.replace(a, b)
    s = s.replace('\\{', '{').replace('\\}', '}').replace('\\|', '||')
    s = s.replace('~', ' ').replace('\\%', '%').replace('\\&', '&').replace('\\_', '_')
    s = s.replace('``', '"').replace("''", '"')
    s = s.replace('---', '—').replace('--', '–')
    return s.strip()


def cross_refs():
    """label -> printed number, from the .aux written by the last LaTeX build."""
    aux = ROOT / 'build' / 'main.aux'
    if not aux.exists():
        return {}
    src = aux.read_text(encoding='utf-8', errors='replace')
    return dict(re.findall(r'\\newlabel\{([^}]+)\}\{\{([^}]*)\}\{', src))


def bibliography():
    """(citation key -> number, reference texts) from the .bbl of the last build."""
    bbl = ROOT / 'build' / 'main.bbl'
    if not bbl.exists():
        return {}, []
    src = bbl.read_text(encoding='utf-8', errors='replace')
    items = re.findall(r'\\bibitem\{([^}]*)\}(.*?)(?=\\bibitem|\\end\{thebibliography\})',
                       src, re.S)
    numbers, texts = {}, []
    for i, (key, body) in enumerate(items, 1):
        numbers[key.strip()] = i
        body = body.replace('\\newblock', ' ')
        # keep \emph so the builders can italicise journal titles
        texts.append(' '.join(body.split()))
    return numbers, texts


def ref_runs(text):
    """Split a bibliography entry into [(text, italic), ...], braces removed."""
    text = re.sub(r'\{\\em\s+([^}]*)\}', r'\\emph{\1}', text)
    parts, pos = [], 0
    for m in re.finditer(r'\\emph\{([^{}]*)\}', text):
        if m.start() > pos:
            parts.append((strip_tex(text[pos:m.start()]), False))
        parts.append((strip_tex(m.group(1)), True))
        pos = m.end()
    if pos < len(text):
        parts.append((strip_tex(text[pos:]), False))
    segs = []
    for seg, ital in parts:
        seg = seg.replace('{', '').replace('}', '')
        seg = re.sub(r'\s+', ' ', seg)
        if seg:
            segs.append((seg, ital))
    fixed = []
    for seg, ital in segs:
        need_space = (fixed and not fixed[-1][0].endswith(' ')
                      and not seg.startswith(' ') and seg[:1].isalnum())
        if need_space:
            fixed[-1] = (fixed[-1][0] + ' ', fixed[-1][1])
        fixed.append((seg, ital))
    if fixed:
        fixed[0] = (fixed[0][0].lstrip(), fixed[0][1])
        fixed[-1] = (fixed[-1][0].rstrip(), fixed[-1][1])
    return [x for x in fixed if x[0]]


def resolve_refs(s, refs, cites):
    """Turn \\ref into section/table numbers and \\cite into [n], as the PDF does."""
    s = re.sub(r'\\ref\{([^}]*)\}', lambda m: refs.get(m.group(1).strip(), '?'), s)

    def cite(m):
        keys = [k.strip() for k in m.group(1).split(',') if k.strip()]
        nums = sorted({cites[k] for k in keys if k in cites})
        return '[' + '], ['.join(str(n) for n in nums) + ']' if nums else '?'

    s = re.sub(r'~\s*\\cite\{([^}]*)\}', lambda m: ' ' + cite(m), s)
    s = re.sub(r'\\cite\{([^}]*)\}', cite, s)
    return s


def linear_math(s):
    """Rough plain-text rendering of a formula, for the Word copy only."""
    s = strip_tex(s)
    s = re.sub(r'\\(mathcal|mathrm|mathit|text|operatorname)\{([^{}]*)\}', r'\2', s)
    for a, b in [(r'\gets', '\u2190'), (r'\to', '\u2192'), (r'\Delta', '\u0394'),
                 (r'\tau', '\u03c4'), (r'\sum', ' \u03a3 '), (r'\in', '\u2208'),
                 (r'\le', '\u2264'), (r'\ge', '\u2265'), (r'\cdot', '\u00b7'),
                 (r'\times', '\u00d7'), (r'\sim', '\u223c')]:
        s = s.replace(a, b)
    s = re.sub(r'\\(bigl|bigr|Big|big|left|right)\b', '', s)
    s = s.replace('\\{', '{').replace('\\}', '}').replace('\\|', '||')
    s = re.sub(r'\\(,|;|:|!|quad|qquad)', ' ', s)
    for _ in range(4):
        s = re.sub(r'\\frac\{([^{}]*)\}\{([^{}]*)\}', r'(\1)/(\2)', s)
    s = re.sub(r'\\(begin|end|label)\{[^}]*\}', '', s)
    s = re.sub(r'\s+', ' ', s).strip().strip(',').strip()
    return s.replace(' - ', ' \u2212 ')


def render_equation(doc, block):
    text = linear_math(block)
    p = add_par(doc, text, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
    p.paragraph_format.space_before = Pt(3)


def render_algorithm(doc, block):
    cap = re.search(r'\\caption\{(.*?)\}', block, re.S)
    num = cross_refs().get('alg:detect', '1')
    add_par(doc, 'Algorithm %s. ' % num + (strip_tex(cap.group(1)) if cap else ''),
            size=8, bold=True)
    n = 0
    for raw in block.splitlines():
        line = raw.strip()
        body = None
        if line.startswith('\\Require'):
            body = 'Require: ' + linear_math(line[len('\\Require'):])
        elif line.startswith('\\State'):
            n += 1
            body = re.sub(r'\\Comment\{(.*?)\}',
                          lambda m: '  \u25b8 ' + m.group(1), line[len('\\State'):])
            body = body.replace('\\Return', 'return ')
            body = '%d: %s' % (n, linear_math(body))
        elif line.startswith('\\If'):
            n += 1
            body = '%d: if %s then' % (n, linear_math(re.search(r'\\If\{(.*)\}', line).group(1)))
        elif line.startswith('\\Else'):
            n += 1
            body = '%d: else' % n
        elif line.startswith('\\EndIf'):
            n += 1
            body = '%d: end if' % n
        if body:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(16)
            p.paragraph_format.first_line_indent = Pt(-16)
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(body)
            r.font.name = 'Times New Roman'
            r.font.size = Pt(7.5)


def front_matter():
    """Read \title and the abstract from main.tex so the DOCX cannot drift from the PDF."""
    src = (ROOT / 'main.tex').read_text(encoding='utf-8')
    m = re.search(r'\\title\{(.*?)\}', src, re.S)
    a = re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}', src, re.S)
    if not m or not a:
        raise SystemExit('main.tex: could not find \\title or the abstract')
    title = [strip_tex(part) for part in re.split(r'\\\\', m.group(1))]
    abstract = strip_tex(' '.join(ln.strip() for ln in a.group(1).splitlines() if ln.strip()))
    return [t for t in title if t], abstract


def add_par(doc, text, size=10, bold=False, italic=False, align=None, style=None):
    p = doc.add_paragraph(style=style)
    r = p.add_run(text)
    r.font.name = 'Times New Roman'
    r.font.size = Pt(size)
    r.bold, r.italic = bold, italic
    if align is not None:
        p.alignment = align
    return p


def add_table(doc, caption, rows, widths=None):
    c = doc.add_paragraph()
    cr = c.add_run(caption)
    cr.bold = True
    cr.font.name = 'Times New Roman'
    cr.font.size = Pt(8)
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = 'Table Grid'
    t.autofit = False
    if widths:
        for j, w in enumerate(widths):
            t.columns[j].width = Cm(w)          # gridCol (fixed layout uses this)
            for i in range(len(rows)):
                t.cell(i, j).width = Cm(w)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            cell.text = ''
            run = cell.paragraphs[0].add_run(val)
            run.font.name = 'Times New Roman'
            run.font.size = Pt(7.5)
            run.bold = (i == 0)
    doc.add_paragraph()


def set_columns(section, num):
    cols = section._sectPr.xpath('./w:cols')
    if not cols:
        col = OxmlElement('w:cols')
        section._sectPr.append(col)
        cols = [col]
    cols[0].set(qn('w:num'), str(num))
    cols[0].set(qn('w:space'), '360')


def main():
    doc = Document()
    st = doc.styles['Normal']
    st.font.name = 'Times New Roman'
    st.font.size = Pt(10)
    st.paragraph_format.space_after = Pt(3)

    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Inches(0.75), Inches(1.0)
    sec.left_margin = sec.right_margin = Inches(0.625)
    set_columns(sec, 1)

    title_lines, abstract = front_matter()
    for line in title_lines:
        p = add_par(doc, line, size=17, align=WD_ALIGN_PARAGRAPH.CENTER)
        p.paragraph_format.space_after = Pt(2)
    add_par(doc, 'Ximing Chen', size=11, align=WD_ALIGN_PARAGRAPH.CENTER)
    for line in ['NUIST Waterford Institute',
                 'Nanjing University of Information Science and Technology',
                 'Nanjing, China', 'Email: 202583910001@nuist.edu.cn']:
        add_par(doc, line, size=10, align=WD_ALIGN_PARAGRAPH.CENTER)

    p = doc.add_paragraph()
    r = p.add_run('Abstract—'); r.bold = r.italic = True
    r.font.name = 'Times New Roman'; r.font.size = Pt(9)
    r2 = p.add_run(abstract)
    r2.font.name = 'Times New Roman'; r2.font.size = Pt(9)

    p = doc.add_paragraph()
    r = p.add_run('Keywords—'); r.bold = r.italic = True
    r.font.name = 'Times New Roman'; r.font.size = Pt(9)
    r2 = p.add_run('data contamination, benchmark contamination, memorisation, '
                   'perturbation invariance, black-box evaluation, LLM audit')
    r2.font.name = 'Times New Roman'; r2.font.size = Pt(9)

    body = doc.add_section(WD_SECTION.CONTINUOUS)
    body.page_width, body.page_height = Cm(21.0), Cm(29.7)
    body.top_margin, body.bottom_margin = Inches(0.75), Inches(1.0)
    body.left_margin = body.right_margin = Inches(0.625)
    set_columns(body, 2)

    refs = cross_refs()
    cite_nums, ref_texts = bibliography()
    if not ref_texts:
        print('!! build/main.bbl not found — run pdflatex + bibtex first; using the fallback list')

    for name in SECTIONS:
        text = (ROOT / 'sections' / f'{name}.tex').read_text(encoding='utf-8-sig')
        text = resolve_refs(text, refs, cite_nums)
        text = re.sub(r'\\begin\{table\}.*?\\end\{table\}', '', text, flags=re.S)
        text = re.sub(r'\\begin\{figure\}.*?\\end\{figure\}', '', text, flags=re.S)
        blocks = {}                        # sentence-line sentinel -> raw environment

        def stash(m):
            key = '@@BLOCK%d@@' % len(blocks)
            blocks[key] = m.group(0)
            return '\n' + key + '\n'

        text = re.sub(r'\\begin\{equation\}.*?\\end\{equation\}', stash, text, flags=re.S)
        text = re.sub(r'\\begin\{algorithm\}.*?\\end\{algorithm\}', stash, text, flags=re.S)
        buf, item, in_items = [], None, False

        def flush_item():
            "Emit the list item collected so far, if any (continuation lines included)."
            nonlocal item
            if item:
                doc.add_paragraph(strip_tex(item), style='List Bullet')
                item = None

        for raw in text.splitlines():
            line = raw.strip()
            if not line:                  # blank line = paragraph boundary
                if buf:
                    add_par(doc, strip_tex(' '.join(buf))); buf = []
                continue
            if line in blocks:
                flush_item()
                if buf:
                    add_par(doc, strip_tex(' '.join(buf))); buf = []
                if blocks[line].startswith('\\begin{equation}'):
                    render_equation(doc, blocks[line])
                else:
                    render_algorithm(doc, blocks[line])
                continue
            m = re.match(r'\\section\*?\{(.*?)\}', line)
            if m:
                flush_item()
                if buf:
                    add_par(doc, strip_tex(' '.join(buf))); buf = []
                add_par(doc, strip_tex(m.group(1)), size=11, bold=True,
                        align=WD_ALIGN_PARAGRAPH.CENTER)
                continue
            m = re.match(r'\\subsection\{(.*?)\}', line)
            if m:
                flush_item()
                if buf:
                    add_par(doc, strip_tex(' '.join(buf))); buf = []
                head = strip_tex(m.group(1))
                add_par(doc, head, size=10, italic=True)
                if head in TABLES:
                    label, caption, rows, widths = TABLES[head]
                    num = refs.get(label, '')
                    add_table(doc, ('TABLE %s. ' % num if num else 'TABLE ') + caption,
                              rows, widths)
                if head in FIGURES:
                    label, img, caption = FIGURES[head]
                    path = ROOT / img
                    if path.exists():
                        doc.add_picture(str(path), width=Inches(3.3))
                        cp = doc.add_paragraph()
                        num = refs.get(label, '')
                        cr = cp.add_run(('Fig. %s. ' % num if num else 'Fig. ') + caption)
                        cr.font.name = 'Times New Roman'
                        cr.font.size = Pt(8)
                        cp.paragraph_format.space_after = Pt(8)
                continue
            if line.startswith('\\begin{itemize}'):
                in_items = True; continue
            if line.startswith('\\end{itemize}'):
                flush_item()
                in_items = False; continue
            if line.startswith('\\item'):
                flush_item()
                if buf:
                    add_par(doc, strip_tex(' '.join(buf))); buf = []
                item = line[5:].strip()
                continue
            if line and not line.startswith('\\input') and not line.startswith('\\label'):
                if in_items and item is not None:
                    item += ' ' + line
                else:
                    buf.append(line)
        flush_item()
        if buf:
            add_par(doc, strip_tex(' '.join(buf)))

    add_par(doc, 'References', size=9, bold=True)
    for i, ref in enumerate(ref_texts or REFS, 1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Pt(14)
        p.paragraph_format.first_line_indent = Pt(-14)
        r = p.add_run(f'[{i}] ')
        r.font.name = 'Times New Roman'
        r.font.size = Pt(7.5)
        for seg, ital in ref_runs(ref):
            r = p.add_run(seg)
            r.font.name = 'Times New Roman'
            r.font.size = Pt(7.5)
            r.italic = ital

    doc.save(OUT)
    print('saved ->', OUT)


if __name__ == '__main__':
    main()
