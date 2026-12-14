/**
 * Render docs/guidebook.md to docs/guidebook.pdf.
 *
 * No pandoc or LaTeX is required. The guidebook uses a small Markdown
 * subset (headings, tables, lists, images, bold, code), which is
 * converted here, then Chromium prints the page. Images resolve because
 * the temporary HTML lives next to the Markdown in docs/.
 *
 * Run from apps/web.  node scripts/guidebook-pdf.mjs
 */
import { chromium } from 'playwright-core'
import { readFile, writeFile, unlink } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const repo = resolve(process.cwd(), '../..')
const docs = resolve(repo, 'docs')
const source = resolve(docs, 'guidebook.md')
const temporary = resolve(docs, '.guidebook.tmp.html')
const destination = resolve(docs, 'guidebook.pdf')

const escape = (text) =>
  text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

function inline(text) {
  return escape(text)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>')
}

function toHtml(markdown) {
  const lines = markdown.split(/\r?\n/)
  const out = []
  let index = 0
  while (index < lines.length) {
    const line = lines[index]
    if (!line.trim()) {
      index += 1
      continue
    }
    const image = line.match(/^!\[([^\]]*)\]\(([^)]+)\)$/)
    if (image) {
      out.push(`<figure><img src="${image[2]}" alt="${escape(image[1])}"></figure>`)
      index += 1
      continue
    }
    const heading = line.match(/^(#{1,3})\s+(.*)$/)
    if (heading) {
      const level = heading[1].length
      out.push(`<h${level}>${inline(heading[2])}</h${level}>`)
      index += 1
      continue
    }
    if (line.startsWith('|')) {
      const rows = []
      while (index < lines.length && lines[index].startsWith('|')) {
        rows.push(lines[index])
        index += 1
      }
      const cells = (row) =>
        row.split('|').slice(1, -1).map((cell) => cell.trim())
      const header = cells(rows[0])
      const body = rows.slice(2).map(cells)
      out.push(
        '<table><thead><tr>' +
          header.map((cell) => `<th>${inline(cell)}</th>`).join('') +
          '</tr></thead><tbody>' +
          body
            .map(
              (row) =>
                '<tr>' + row.map((cell) => `<td>${inline(cell)}</td>`).join('') + '</tr>'
            )
            .join('') +
          '</tbody></table>'
      )
      continue
    }
    const ordered = /^\d+\.\s+/.test(line)
    const unordered = /^-\s+/.test(line)
    if (ordered || unordered) {
      const items = []
      while (
        index < lines.length &&
        (ordered ? /^\d+\.\s+/ : /^-\s+/).test(lines[index])
      ) {
        items.push(lines[index].replace(ordered ? /^\d+\.\s+/ : /^-\s+/, ''))
        index += 1
      }
      const tag = ordered ? 'ol' : 'ul'
      out.push(
        `<${tag}>` + items.map((item) => `<li>${inline(item)}</li>`).join('') + `</${tag}>`
      )
      continue
    }
    const paragraph = []
    while (
      index < lines.length &&
      lines[index].trim() &&
      !/^(#{1,3})\s|^\||^!\[|^\d+\.\s|^-\s/.test(lines[index])
    ) {
      paragraph.push(lines[index].trim())
      index += 1
    }
    out.push(`<p>${inline(paragraph.join(' '))}</p>`)
  }
  return out.join('\n')
}

const style = `
  @page { size: A4; }
  body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 10.5pt; color: #1b1b1b; line-height: 1.45; }
  h1 { font-size: 25pt; margin: 0 0 4px; color: #0f766e; }
  h2 { font-size: 16pt; margin: 26px 0 8px; color: #0f766e; page-break-after: avoid; border-bottom: 1px solid #cce8e3; padding-bottom: 3px; }
  h3 { font-size: 12.5pt; margin: 18px 0 6px; page-break-after: avoid; }
  p { margin: 6px 0; }
  figure { margin: 10px 0 14px; page-break-inside: avoid; }
  img { max-width: 100%; border: 1px solid #d4d4d4; border-radius: 4px; }
  table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9.5pt; page-break-inside: avoid; }
  th, td { border: 1px solid #cfcfcf; padding: 4px 6px; text-align: left; vertical-align: top; }
  th { background: #f0fdfa; }
  code { background: #f3f4f4; padding: 1px 3px; border-radius: 3px; font-size: 9pt; }
  ol, ul { margin: 6px 0; padding-left: 22px; }
  li { margin: 2px 0; }
`

const markdown = await readFile(source, 'utf8')
await writeFile(
  temporary,
  `<!doctype html><html><head><meta charset="utf-8"><title>MineAssure guidebook</title><style>${style}</style></head><body>${toHtml(markdown)}</body></html>`,
  'utf8'
)

const browser = await chromium.launch()
try {
  const page = await browser.newPage()
  await page.goto(pathToFileURL(temporary).href, { waitUntil: 'load' })
  await page.emulateMedia({ media: 'print' })
  await page.pdf({
    path: destination,
    format: 'A4',
    printBackground: true,
    margin: { top: '18mm', bottom: '18mm', left: '16mm', right: '16mm' },
    displayHeaderFooter: true,
    headerTemplate: '<span></span>',
    footerTemplate:
      '<div style="font-size:8px;width:100%;text-align:center;color:#777">MineAssure guidebook, page <span class="pageNumber"></span> of <span class="totalPages"></span></div>',
  })
} finally {
  await browser.close()
  await unlink(temporary)
}
console.log(`Wrote ${destination}`)
