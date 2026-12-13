import { HighlightStyle, StreamLanguage, syntaxHighlighting } from '@codemirror/language'
import { tags } from '@lezer/highlight'

const environmentCommands = new Set(['begin', 'end'])
const namedArgumentCommands = new Set([
  'documentclass', 'LoadClass', 'usepackage', 'RequirePackage', 'includegraphics',
  'input', 'include', 'bibliography', 'bibliographystyle', 'addbibresource',
  'label', 'ref', 'eqref', 'pageref', 'autoref', 'cref', 'Cref', 'bibitem', 'url', 'href',
])
const mathEnvironment = /^(?:math|displaymath|equation|align(?:at|ed)?|flalign|gather(?:ed)?|multline|split|cases|(?:[pbBvV]|small)?matrix|array)\*?$/
const literalEnvironment = /^(?:verbatim|Verbatim|lstlisting|minted)\*?$/
const mathDelimiters = { '$': '$', '$$': '$$', '\\(': '\\)', '\\[': '\\]' }
const textCommands = new Set(['text', 'mbox', 'intertext', 'shortintertext'])
const number = /^(?:\d+(?:\.\d*)?|\.\d+)/
const dimension = /^(?:\d+(?:\.\d*)?|\.\d+)\s*(?:bp|cc|cm|dd|em|ex|in|mm|mu|pc|pt|sp)\b/

function readVerbatim(stream, state) {
  if (state.literalDelimiter) {
    const delimiter = state.literalDelimiter
    state.literalDelimiter = null
    stream.next()
    while (!stream.eol() && stream.next() !== delimiter) { /* Consume through the closing delimiter. */ }
    return 'string'
  }

  const end = stream.string.indexOf('\\end{' + state.literalEnvironment + '}', stream.pos)
  if (end === stream.pos) {
    state.literalEnvironment = null
    return null
  }

  if (end < 0) stream.skipToEnd()
  else stream.pos = end
  return 'string'
}

function readCommand(stream, state, command) {
  const name = command.slice(1).replace(/\*$/, '')
  state.pendingCommand = /^[\p{L}@]/u.test(name) || name === '\\' ? name : null

  if (name === 'verb' && stream.peek() && /\S/.test(stream.peek())) {
    state.literalDelimiter = stream.peek()
    state.pendingCommand = null
  }

  if (name === 'ExplSyntaxOn' || name === 'ExplSyntaxOff') {
    state.expl3 = name === 'ExplSyntaxOn'
  }
  return 'keyword'
}

function openGroup(state, opener) {
  const command = state.pendingCommand
  const textMode = opener === '{' && textCommands.has(command)
  state.groups.push({
    close: opener === '{' ? '}' : ']',
    command,
    environment: null,
    outerMathEnd: textMode ? state.mathEnd : undefined,
  })
  if (textMode) state.mathEnd = null
  state.pendingCommand = null
}

function closeGroup(state, group) {
  state.groups.pop()
  if (group.outerMathEnd !== undefined) state.mathEnd = group.outerMathEnd
  state.pendingCommand = group.close === ']' ? group.command : null
  if (!group.environment) return

  const name = group.environment
  if (group.command === 'begin') {
    if (mathEnvironment.test(name)) state.mathEnvironments.push(name)
    if (literalEnvironment.test(name)) state.literalEnvironment = name
    state.pendingCommand = 'environment-options'
  } else if (state.mathEnvironments.at(-1) === name) {
    state.mathEnvironments.pop()
  }
}

const latex = StreamLanguage.define({
  name: 'latex',
  languageData: { commentTokens: { line: '%' } },
  startState: () => ({
    pendingCommand: null,
    groups: [],
    mathEnd: null,
    mathEnvironments: [],
    literalDelimiter: null,
    literalEnvironment: null,
    expl3: false,
  }),
  copyState: (state) => ({
    ...state,
    groups: state.groups.map((group) => ({ ...group })),
    mathEnvironments: state.mathEnvironments.slice(),
  }),
  blankLine(state) {
    state.pendingCommand = null
    if (state.mathEnd === '$') state.mathEnd = null
  },
  token(stream, state) {
    if (state.literalDelimiter || state.literalEnvironment) {
      const verbatim = readVerbatim(stream, state)
      if (verbatim) return verbatim
    }
    if (stream.eatSpace()) return null
    if (stream.eat('%')) {
      stream.skipToEnd()
      return 'lineComment'
    }

    const math = stream.match(/^(?:\\[()[\]]|\$\$?)/)
    if (math) {
      state.pendingCommand = null
      if (math[0] === state.mathEnd) state.mathEnd = null
      else if (!state.mathEnd) state.mathEnd = mathDelimiters[math[0]] ?? null
      return 'operator'
    }

    const command = stream.match(state.expl3
      ? /^\\(?:[\p{L}@:][\p{L}@:_]*\*?|[^\n])/u
      : /^\\(?:[\p{L}@]+\*?|[^\n])/u)
    if (command) return readCommand(stream, state, command[0])

    const group = state.groups.at(-1)
    if (group && stream.eat(group.close)) {
      closeGroup(state, group)
      return 'bracket'
    }
    if (stream.eat('{') || ((state.pendingCommand || group?.close === ']') && stream.eat('['))) {
      openGroup(state, stream.current())
      return 'bracket'
    }
    state.pendingCommand = null

    const inOptions = group?.close === ']'
    const inMath = state.mathEnd || (state.mathEnvironments.length
      && !state.groups.some((entry) => entry.outerMathEnd !== undefined))

    if (group?.close === '}' && environmentCommands.has(group.command)) {
      const name = stream.match(/^[\w@.:-]+\*?/)
      if (name) {
        group.environment = name[0]
        return 'typeName'
      }
    }
    if (inOptions && stream.match(/^[\w.-]+(?=\s*=)/)) return 'propertyName'
    if (stream.match(dimension) || ((inMath || inOptions) && stream.match(number))) return 'number'
    if (inMath && stream.match(/^[\p{L}]+/u)) return 'variableName'
    if (stream.match(/^(?:#(?:[1-9]|#)|[&~])/) || (inMath && stream.match(/^[^\s\p{L}\p{M}\p{N}{}[\]]/u))) return 'operator'
    if (stream.match(/^[{}[\]]/) || (inOptions && stream.match(/^[=,]/))) return 'bracket'
    if ((inOptions || namedArgumentCommands.has(group?.command) || /^(?:auto|foot|paren|smart|super|text)?cite/i.test(group?.command ?? ''))
      && stream.match(/^[^\s\\{}[\]$%,=]+/)) return 'atom'

    // Keep ordinary words together so numbers inside prose are not split into tokens.
    if (!stream.match(/^[\p{L}\p{M}\p{N}]+/u)) stream.next()
    return null
  },
})

const bibtex = StreamLanguage.define({
  name: 'bibtex',
  languageData: { commentTokens: { line: '%' } },
  token(stream) {
    if (stream.match(/^@[a-z]+\b/i)) return 'keyword'
    if (stream.match(/^[\w-]+(?=\s*=)/)) return 'propertyName'
    if (stream.eat('%')) {
      stream.skipToEnd()
      return 'lineComment'
    }
    stream.next()
    return null
  },
})

const highlighting = syntaxHighlighting(HighlightStyle.define([
  { tag: tags.keyword, class: 'latex-command' },
  { tag: tags.typeName, class: 'latex-environment' },
  { tag: tags.atom, class: 'latex-argument' },
  { tag: tags.propertyName, class: 'latex-option' },
  { tag: tags.number, class: 'latex-number' },
  { tag: tags.bracket, class: 'latex-delimiter' },
  { tag: tags.variableName, class: 'latex-math' },
  { tag: tags.operator, class: 'latex-operator' },
  { tag: tags.string, class: 'latex-verbatim' },
  { tag: tags.lineComment, class: 'latex-comment' },
]))

export function sourceHighlighting(filename) {
  if (/\.bib$/i.test(filename)) return [bibtex, highlighting]
  return isLatexSource(filename) ? [latex, highlighting] : []
}

export function isLatexSource(filename) {
  return /\.(?:tex|latex|ltx|sty|cls|dtx|ins|def|cfg|clo|tikz)$/i.test(filename)
}
