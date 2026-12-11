import { RangeSet, StateField } from '@codemirror/state'
import { Decoration, EditorView, GutterMarker, lineNumberMarkers } from '@codemirror/view'
import { findLatexIssues } from './latexDiagnostics.js'

class WarningMarker extends GutterMarker {
  elementClass = 'cm-syntax-warning-gutter'

  constructor(message, number) {
    super()
    this.message = message
    this.number = number
  }

  eq(other) {
    return this.message === other.message && this.number === other.number
  }

  toDOM(view) {
    const document = view.dom.ownerDocument
    const icon = document.createElement('span')
    icon.className = 'cm-syntax-warning-icon'
    icon.title = this.message
    icon.textContent = '⚠︎'
    // A custom line-number marker replaces CodeMirror's default number.
    const content = document.createElement('span')
    content.append(icon, String(this.number))
    return content
  }
}

function readWarnings(doc) {
  const byLine = new Map()
  for (const { from, message } of findLatexIssues(doc.toString())) {
    const { from: start } = doc.lineAt(from)
    const messages = byLine.get(start) ?? []
    messages.push(message)
    byLine.set(start, messages)
  }

  const lines = []
  const markers = []
  for (const [start, messages] of byLine) {
    const title = [...new Set(messages)].join('\n')
    lines.push(Decoration.line({ class: 'cm-syntax-warning-line', attributes: { title } }).range(start))
    markers.push(new WarningMarker(title, doc.lineAt(start).number).range(start))
  }
  return { lines: Decoration.set(lines, true), markers: RangeSet.of(markers, true) }
}

const warnings = StateField.define({
  create: state => readWarnings(state.doc),
  update: (value, transaction) => transaction.docChanged ? readWarnings(transaction.newDoc) : value,
})

export const syntaxWarnings = [
  warnings,
  EditorView.decorations.from(warnings, value => value.lines),
  lineNumberMarkers.from(warnings, value => value.markers),
]
