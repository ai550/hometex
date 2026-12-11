import { jsPDF } from 'jspdf'
import { headingSizes } from './latexEditing.js'
import { pageFormat } from './preview.js'

export function buildPdf(pages) {
  const pdf = new jsPDF({ unit: 'pt', format: [pageFormat.width, pageFormat.height] })
  const margin = 43
  const width = pageFormat.width - margin * 2
  const bottom = pageFormat.height - margin
  let y = margin

  function reserve(height) {
    if (y + height <= bottom) return
    pdf.addPage()
    y = margin
  }

  function useFont(run, bold) {
    if (run.symbol) {
      pdf.setFont('symbol', 'normal')
    } else {
      const weight = bold || run.bold
      const style = weight
        ? (run.italic ? 'bolditalic' : 'bold')
        : (run.italic ? 'italic' : 'normal')
      pdf.setFont(run.mono ? 'courier' : 'times', style)
    }
  }

  function layout(input, maxWidth, bold) {
    const runs = typeof input === 'string' ? [{ text: input }] : input
    const lines = [[]]
    let lineWidth = 0

    function newLine() {
      lines.push([])
      lineWidth = 0
    }

    for (const run of runs) {
      useFont(run, bold)
      const source = run.symbol ? String.fromCharCode(run.symbol) : run.text
      for (const token of source.match(/\s+|\S+/g) ?? []) {
        const whitespace = !run.symbol && /^\s+$/.test(token)
        const pieces = pdf.getTextWidth(token) > maxWidth && !run.symbol
          ? pdf.splitTextToSize(token, maxWidth)
          : [token]

        for (const piece of pieces) {
          const pieceWidth = pdf.getTextWidth(piece)
          if (!whitespace && lineWidth && lineWidth + pieceWidth > maxWidth) newLine()
          if (whitespace && (!lineWidth || lineWidth + pieceWidth > maxWidth)) continue
          lines.at(-1).push({ text: piece, width: pieceWidth, run })
          lineWidth += pieceWidth
        }
      }
    }
    for (const line of lines) {
      while (line.length && !line.at(-1).run.symbol && /^\s+$/.test(line.at(-1).text)) line.pop()
    }
    return lines
  }

  function write(input, { x = margin, maxWidth = width, size = 13, bold = false, align = 'left' } = {}) {
    const lineHeight = size * 1.14
    pdf.setFontSize(size)
    for (const line of layout(input, maxWidth, bold)) {
      reserve(lineHeight)
      const lineWidth = line.reduce((total, segment) => total + segment.width, 0)
      let left = x - (align === 'center' ? lineWidth / 2 : align === 'right' ? lineWidth : 0)
      for (const { text, width: advance, run } of line) {
        useFont(run, bold)
        pdf.setTextColor(run.url ? '#284c9b' : '#111111')
        if (run.url) {
          pdf.link(left, y + size * .15, advance, lineHeight, { url: run.url })
        }
        pdf.text(text, left, y + size)
        left += advance
      }
      y += lineHeight
    }
  }

  function rule() {
    pdf.setLineWidth(0.45)
    pdf.line(margin, y, margin + width, y)
  }

  for (const [index, page] of pages.entries()) {
    if (index > 0) pdf.addPage()
    y = margin
    if (page.title) {
      write(page.titleRuns, { x: margin + width / 2, size: 28, bold: true, align: 'center' })
      if (page.subtitleRuns.length) write(page.subtitleRuns, { x: margin + width / 2, size: 18, align: 'center' })
      y += 12
      rule()
      y += 3
    }

    for (const block of page.blocks) {
      if (block.type === 'section') {
        reserve(38)
        y += 11
        write(block.runs, { size: headingSizes[block.level], bold: true })
        y += 2
        if (block.text === 'Education') {
          rule()
          y += 3
        }
      } else if (block.type === 'dated') {
        reserve(16)
        const start = y
        write(block.date, { x: margin + width, align: 'right', maxWidth: 110 })
        const dateBottom = y
        y = start
        write(block.runs, { maxWidth: width - 115 })
        if (y >= start) y = Math.max(y, dateBottom)
      } else if (block.type === 'description' || block.type === 'bullets') {
        for (const item of block.items) {
          reserve(16)
          const indent = item.label ? 106 : 24
          const start = y
          write(item.label || '•', { x: margin + 9, maxWidth: indent - 12, bold: !!item.label })
          const labelBottom = y
          y = start
          write(item.runs, { x: margin + indent, maxWidth: width - indent })
          if (y >= start) y = Math.max(y, labelBottom)
          y += 1
        }
      } else {
        write(block.runs)
      }
    }
  }

  pdf.setProperties({ title: pages[0].title || 'Resume', creator: 'HomeTeX' })
  return pdf.output('blob')
}
