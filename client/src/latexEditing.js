import { greekSymbols } from './greekSymbols.js'

export const headingLevels = [
  { command: 'section', label: 'Section' },
  { command: 'subsection', label: 'Subsection' },
  { command: 'subsubsection', label: 'Subsubsection' },
  { command: 'paragraph', label: 'Paragraph' },
  { command: 'subparagraph', label: 'Subparagraph' },
]

// The third value is the glyph's encoding in the PDF standard Symbol font.
export const symbolGroups = {
  Greek: greekSymbols.filter(([, , code]) => code != null),
  Arrows: [
    ['←', 'leftarrow', 172], ['→', 'rightarrow', 174], ['↔', 'leftrightarrow', 171],
    ['⇐', 'Leftarrow', 220], ['⇒', 'Rightarrow', 222], ['⇔', 'Leftrightarrow', 219],
    ['↑', 'uparrow', 173], ['↓', 'downarrow', 175],
  ],
  Operators: [
    ['×', 'times', 180], ['÷', 'div', 184], ['±', 'pm', 177], ['⋅', 'cdot', 215],
    ['∑', 'sum', 229], ['∏', 'prod', 213], ['∫', 'int', 242],
    ['∂', 'partial', 182], ['∇', 'nabla', 209],
  ],
  Relations: [
    ['≤', 'leq', 163], ['≥', 'geq', 179], ['≠', 'neq', 185], ['≈', 'approx', 187],
    ['≡', 'equiv', 186], ['∼', 'sim', 126], ['∈', 'in', 206], ['∉', 'notin', 207],
    ['⊂', 'subset', 204], ['⊆', 'subseteq', 205], ['⊇', 'supseteq', 202], ['∝', 'propto', 181],
  ],
  Misc: [
    ['∞', 'infty', 165], ['…', 'ldots', 188], ['∅', 'emptyset', 198], ['∠', 'angle', 208],
    ['⊥', 'perp', 94], ['′', 'prime', 162], ['∀', 'forall', 34], ['∃', 'exists', 36], ['•', 'bullet', 183],
  ],
}

const symbols = [...Object.values(symbolGroups).flat(), ...greekSymbols.filter(([, , code]) => code == null)]
export const symbolsByCommand = new Map(symbols.filter(([, command]) => command)
  .map(([glyph, command, code]) => [command, { glyph, code }]))
export const headingSizes = [19, 16, 14, 13, 12]

export function readGroup(source, start, opener = '{') {
  if (source[start] !== opener) return null
  const closer = opener === '{' ? '}' : ']'
  let depth = 1
  for (let index = start + 1; index < source.length; index++) {
    if (source[index] === '\\') {
      index++
    } else if (source[index] === opener) {
      depth++
    } else if (source[index] === closer && --depth === 0) {
      return { text: source.slice(start + 1, index), end: index + 1 }
    }
  }
  return null
}

export function readHeading(line) {
  const command = line.match(/^(\s*)\\(section|subsection|subsubsection|paragraph|subparagraph)(\*?)\s*/)
  if (!command) return null
  let titleStart = command[0].length
  const optional = readGroup(line, titleStart, '[')
  if (optional) titleStart = optional.end + (line.slice(optional.end).match(/^\s*/)[0].length)
  const title = readGroup(line, titleStart)
  if (!title) return null
  return { indent: command[1], command: command[2], title, titleStart }
}

export function commentStart(line) {
  for (let index = 0; index < line.length; index++) {
    if (line[index] === '\\') index++
    else if (line[index] === '%') return index
  }
  return line.length
}

export function safeLink(value) {
  try {
    const url = new URL(value.trim())
    if (['https:', 'http:', 'mailto:'].includes(url.protocol)) return url.href
  } catch {
    return null
  }
  return null
}

const textEscapes = {
  '\\': '\\textbackslash{}',
  '~': '\\textasciitilde{}',
  '^': '\\textasciicircum{}',
}
export function escapeLatexText(text) {
  return text.replace(/[\\{}%&#_$~^]/g, (char) => textEscapes[char] ?? '\\' + char)
}

export function escapeLatexUrl(url) {
  return url.replace(/[{}\\^~]/g, (char) => '%' + char.charCodeAt(0).toString(16).toUpperCase())
    .replace(/[&%#_$]/g, '\\$&')
}
