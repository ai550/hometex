import { greekPdfCodes } from './greekSymbols.js'
import { headingLevels, readGroup, readHeading, safeLink, symbolsByCommand } from './latexEditing.js'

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
