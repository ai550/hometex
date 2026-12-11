import { greekPdfCodes } from './greekSymbols.js'
import { commentStart, headingLevels, readGroup, readHeading, safeLink, symbolsByCommand } from './latexEditing.js'

export const pageFormat = { width: 612, height: 792 }

const inlineStyles = { textbf: { bold: true }, textit: { italic: true }, emph: { italic: true }, texttt: { mono: true } }
const literalCommands = { textbackslash: '\\', textasciicircum: '^', textasciitilde: '~' }

function readInline(source, style = {}) {
  const runs = []
  const commands = /\\([a-zA-Z]+|[{}%&#_$])/g
  let cursor = 0

  function add(text, marks = style) {
    if (!text) return
    if (marks.symbol || !/[\u0370-\u03ff]/u.test(text)) {
      runs.push({ text, ...marks })
      return
    }
    let plain = ''
    for (const glyph of text) {
      const symbol = greekPdfCodes.get(glyph)
      if (!symbol) {
        plain += glyph
        continue
      }
      if (plain) runs.push({ text: plain, ...marks })
      plain = ''
      runs.push({ text: glyph, ...marks, symbol })
    }
    if (plain) runs.push({ text: plain, ...marks })
  }

  for (let match; (match = commands.exec(source)); ) {
    const command = match[1]
    const group = readGroup(source, commands.lastIndex)
    const text = source.slice(cursor, match.index)
    add(text.replace(/---/g, '—').replace(/--/g, '–').replace(/~/g, ' '))

    if (group && Object.hasOwn(inlineStyles, command)) {
      runs.push(...readInline(group.text, { ...style, ...inlineStyles[command] }))
      commands.lastIndex = group.end
    } else if (group && command === 'href') {
      const label = readGroup(source, group.end)
      if (label) {
        const url = safeLink(group.text.replace(/\\([%&#_$])/g, '$1'))
        runs.push(...readInline(label.text, url ? { ...style, url } : style))
        commands.lastIndex = label.end
      } else {
        add(match[0])
      }
    } else if (group && command === 'ensuremath' && group.text.startsWith('\\') && symbolsByCommand.has(group.text.slice(1))) {
      const symbol = symbolsByCommand.get(group.text.slice(1))
      add(symbol.glyph, { ...style, symbol: symbol.code })
      commands.lastIndex = group.end
    } else if (group && Object.hasOwn(literalCommands, command)) {
      add(literalCommands[command])
      commands.lastIndex = group.end
    } else if (/[{}%&#_$]/.test(command)) {
      add(command)
    } else {
      add(match[0])
    }
    cursor = commands.lastIndex
  }
  add(source.slice(cursor).replace(/---/g, '—').replace(/--/g, '–').replace(/~/g, ' '))
  return runs
}

function withInline(text) {
  const runs = readInline(text.trim())
  return { text: runs.map((run) => run.text).join(''), runs }
}

export function getOutline(source) {
  const outline = []
  const parents = []
  for (const [index, line] of source.split('\n').entries()) {
    const heading = readHeading(line)
    if (!heading) continue
    const title = withInline(heading.title.text).text
    if (!title) continue
    const level = headingLevels.findIndex(({ command }) => command === heading.command)
    while (parents.length && parents.at(-1).level >= level) parents.pop()
    const siblings = parents.at(-1)?.children ?? outline
    const section = { title, line: index + 1, indent: heading.indent.length, level, children: [] }
    siblings.push(section)
    parents.push(section)
  }
  return outline
}

function readBlocks(source) {
  const blocks = []
  let paragraphEnded = true
  for (const line of source.split('\n').map((line) => line.trim())) {
    if (!line) {
      paragraphEnded = true
      continue
    }

    const heading = readHeading(line)
    const item = line.match(/^\\item(?:\[([^\]]+)\])?\s*(.*)$/)
    const dated = line.match(/^(.*?)\s*\\hfill\s*(.*?)(?:\\\\)?$/)
    const previous = blocks.at(-1)

    if (heading) {
      const level = headingLevels.findIndex(({ command }) => command === heading.command)
      blocks.push({ type: 'section', text: heading.title.text, level })
    } else if (item) {
      const type = item[1] ? 'description' : 'bullets'
      if (previous?.type !== type) blocks.push({ type, items: [] })
      blocks.at(-1).items.push({ label: item[1], text: item[2] })
    } else if (dated) {
      blocks.push({ type: 'dated', text: dated[1], date: withInline(dated[2]).text })
    } else if (/^\\(?:begin|end|vspace|hrule|noindent|par)(?:\b|$)/.test(line)) {
      continue
    } else {
      const content = line.replace(/\\\\$/, '')
      if (previous?.type === 'paragraph' && !paragraphEnded) {
        previous.text += ' ' + content
      } else {
        blocks.push({ type: 'paragraph', text: content })
      }
      paragraphEnded = line.endsWith('\\\\')
    }
  }

  return blocks.map((block) => block.items
    ? { ...block, items: block.items.map((item) => ({ label: item.label && withInline(item.label).text, ...withInline(item.text) })) }
    : { ...block, ...withInline(block.text) })
}

export function compilePreview(source) {
  const cleanSource = source.split('\n').map((line) => line.slice(0, commentStart(line))).join('\n')
  const document = cleanSource.match(/\\begin\{document\}([\s\S]*?)\\end\{document\}/)
  if (!document) throw new Error('Main.tex needs a \\begin{document} and \\end{document}.')

  return document[1].split(/\\(?:newpage|clearpage)\b/).map((page) => {
    const center = page.match(/\\begin\{center\}([\s\S]*?)\\end\{center\}/)
    const headings = (center?.[1] ?? '').split('\n').flatMap((line) => {
      const text = line.trim().replace(/\\\\(?:\[[^\]]*\])?$/, '')
      const group = readGroup(text, 0)
      const body = group?.end === text.length ? group.text : text
      const content = withInline(body.replace(/^(?:\\(?:LARGE|Large|large|huge|Huge|normalsize|bfseries|itshape)\s*)+/, ''))
      return content.text ? [content] : []
    })
    const [first, second] = headings
    const blocks = readBlocks(center ? page.replace(center[0], '') : page)
    return { title: first?.text ?? '', titleRuns: first?.runs ?? [], subtitleRuns: second?.runs ?? [], blocks }
  })
}
