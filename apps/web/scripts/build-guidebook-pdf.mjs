/**
 * Builds docs/MineAssure-walkthrough.pdf from docs/guidebook.md.
 *
 * Converts the guidebook markdown to printable HTML (with the walkthrough
 * section rendered as numbered steps) and prints it to PDF through the
 * Playwright Chromium that the e2e suite already uses. Run from apps/web:
 *   node scripts/build-guidebook-pdf.mjs
 */
import { chromium } from 'playwright'
import { readFile, writeFile, unlink } from 'node:fs/promises'
import { resolve } from 'node:path'

const docsDir = resolve(process.cwd(), '../../docs')
const mdPath = resolve(docsDir, 'guidebook.md')
const htmlPath = resolve(docsDir, '.guidebook-print.html')
const pdfPath = resolve(docsDir, 'MineAssure-walkthrough.pdf')

const md = await readFile(mdPath, 'utf8')

function escapeHtml(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

function inline(text) {
  let out = escapeHtml(text)
  out = out.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  out = out.replace(/`([^`]+)`/g, '<code>$1</code>')
  return out
}

const lines = md.split(/\r?\n/)
const body = []
let i = 0
let inWalkthrough = false
let step = 0
let listBuffer = null // 'ul' | 'ol'

function flushList() {
  if (listBuffer) {
    body.push(`</${listBuffer}>`)
    listBuffer = null
  }
}

while (i < lines.length) {
  const line = lines[i]

  if (!line.trim()) {
    flushList()
    i++
    continue
  }

  // Table detection: current line starts with | and next line is a separator row
  if (
    line.trim().startsWith('|') &&
    i + 1 < lines.length &&
    /^\s*\|?\s*:?-{3,}/.test(lines[i + 1])
  ) {
    flushList()
    const tableLines = []
    while (i < lines.length && lines[i].trim().startsWith('|')) {
      tableLines.push(lines[i].trim())
      i++
    }
    const rows = tableLines
      .filter((_, idx) => idx !== 1) // drop separator row
      .map((row) =>
        row
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((c) => c.trim())
      )
    let table = '<table><thead><tr>'
    rows[0].forEach((cell) => (table += `<th>${inline(cell)}</th>`))
    table += '</tr></thead><tbody>'
    rows.slice(1).forEach((r) => {
      table += '<tr>' + r.map((cell) => `<td>${inline(cell)}</td>`).join('') + '</tr>'
    })
    table += '</tbody></table>'
    body.push(table)
    continue
  }

  const h3 = line.match(/^###\s+(.*)$/)
  if (h3) {
    flushList()
    const title = h3[1]
    if (inWalkthrough) {
      step++
      body.push(
        `<h3 class="step"><span class="step-no">Step ${step}</span> ${inline(title)}</h3>`
      )
    } else {
      body.push(`<h3>${inline(title)}</h3>`)
    }
    i++
    continue
  }

  const h2 = line.match(/^##\s+(.*)$/)
  if (h2) {
    flushList()
    const title = h2[1].trim()
    inWalkthrough = title.toLowerCase() === 'walkthrough'
    if (!inWalkthrough) step = 0
    body.push(`<h2>${inline(title)}</h2>`)
    i++
    continue
  }

  const h1 = line.match(/^#\s+(.*)$/)
  if (h1) {
    flushList()
    body.push(`<h1>${inline(h1[1])}</h1>`)
    i++
    continue
  }

  // Image line: ![alt](path)
  const img = line.match(/^!\[(.*?)\]\((.*?)\)$/)
  if (img) {
    flushList()
    body.push(
      `<figure><img src="${escapeHtml(img[2])}" alt="${escapeHtml(img[1])}" />` +
        (img[1] ? `<figcaption>${escapeHtml(img[1])}</figcaption>` : '') +
        '</figure>'
    )
    i++
    continue
  }

  // Ordered list
  if (/^\d+\.\s+/.test(line)) {
    if (listBuffer !== 'ol') {
      flushList()
      body.push('<ol>')
      listBuffer = 'ol'
    }
    body.push(`<li>${inline(line.replace(/^\d+\.\s+/, ''))}</li>`)
    i++
    continue
  }

  // Bullet list
  if (/^[-*]\s+/.test(line)) {
    if (listBuffer !== 'ul') {
      flushList()
      body.push('<ul>')
      listBuffer = 'ul'
    }
    body.push(`<li>${inline(line.replace(/^[-*]\s+/, ''))}</li>`)
    i++
    continue
  }

  // Paragraph
  flushList()
  body.push(`<p>${inline(line)}</p>`)
  i++
}

flushList()

const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>MineAssure — Guidebook &amp; walkthrough</title>
<style>
  @page { size: A4; margin: 18mm 16mm 20mm 16mm; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    color: #1f2a1f;
    font-size: 11pt;
    line-height: 1.55;
  }
  .cover {
    page-break-after: always;
    min-height: 250mm;
    display: flex;
    flex-direction: column;
    justify-content: center;
    background: #17341f;
    color: #f4f1e6;
    margin: -18mm -16mm -20mm -16mm;
    padding: 28mm 22mm;
  }
  .cover .brand { font-size: 26pt; font-weight: 700; letter-spacing: 0.5px; }
  .cover .brand span { color: #c9d67c; }
  .cover h1 { font-size: 40pt; line-height: 1.1; margin: 12mm 0 6mm; }
  .cover p { font-size: 13pt; color: #cfd9c4; max-width: 120mm; }
  .cover .date { margin-top: 16mm; font-size: 11pt; color: #a8b89c; }
  h1 { font-size: 24pt; color: #17341f; margin: 0 0 6mm; }
  h2 {
    font-size: 17pt; color: #17341f; margin: 12mm 0 3mm;
    border-bottom: 2px solid #c9d67c; padding-bottom: 2mm;
    page-break-after: avoid;
  }
  h3 {
    font-size: 13pt; color: #2c4a2c; margin: 7mm 0 2mm;
    page-break-after: avoid;
  }
  h3.step .step-no {
    display: inline-block; background: #17341f; color: #f4f1e6;
    font-size: 9pt; padding: 1mm 2.5mm; border-radius: 3px; margin-right: 2mm;
    vertical-align: middle;
  }
  p { margin: 0 0 3mm; }
  code {
    font-family: "Cascadia Code", Consolas, monospace;
    background: #eef1e2; padding: 0.3mm 1mm; border-radius: 3px;
    font-size: 9.5pt;
  }
  table {
    width: 100%; border-collapse: collapse; margin: 3mm 0 5mm;
    font-size: 9.5pt;
  }
  th, td { border: 1px solid #cdd4bf; padding: 1.8mm 2.5mm; text-align: left; }
  th { background: #e9eedd; color: #17341f; }
  figure { margin: 3mm 0 5mm; page-break-inside: avoid; }
  figure img {
    width: 100%; border: 1px solid #cdd4bf; border-radius: 4px;
    display: block;
  }
  figcaption {
    font-size: 9pt; color: #5a6650; margin-top: 1.5mm; font-style: italic;
  }
  ol, ul { margin: 0 0 4mm; padding-left: 6mm; }
  li { margin-bottom: 2mm; }
  .toc { margin: 4mm 0 8mm; }
  .toc a { color: #17341f; text-decoration: none; }
  .toc li { margin-bottom: 1mm; }
</style>
</head>
<body>
<div class="cover">
  <div class="brand">MineAssure<span>.</span></div>
  <h1>Guidebook &amp;<br />walkthrough</h1>
  <p>Proof before approval. A line-by-line assurance walkthrough of the synthetic pilot.</p>
  <div class="date">Nexus Agronomics - 26 December 2026</div>
</div>
${body.join('\n')}
</body>
</html>
`

await writeFile(htmlPath, html, 'utf8')

const browser = await chromium.launch()
const page = await browser.newPage()
await page.goto('file:///' + htmlPath.replace(/\\/g, '/'), { waitUntil: 'load' })
await page.waitForTimeout(500)
await page.pdf({
  path: pdfPath,
  format: 'A4',
  printBackground: true,
  displayHeaderFooter: true,
  headerTemplate: '<span></span>',
  footerTemplate:
    '<div style="font-size:8px; color:#5a6650; width:100%; padding:0 16mm;">' +
    'MineAssure - Guidebook &amp; walkthrough (synthetic pilot)' +
    '<span style="float:right;">Page <span class="pageNumber"></span> of ' +
    '<span class="totalPages"></span></span></div>',
  margin: { top: '18mm', bottom: '20mm', left: '16mm', right: '16mm' },
})
await browser.close()
await unlink(htmlPath)

console.log('Wrote', pdfPath)
