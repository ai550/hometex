const literalEnvironment = /^(?:verbatim|Verbatim|lstlisting|minted)\*?$/
const mathPairs = { '$': '$', '$$': '$$', '\\(': '\\)', '\\[': '\\]' }

export function findLatexIssues(source) {
  const issues = []
  const groups = []
  const environments = []
  const tokens = /\\(?:[\p{L}@_:]+|[^\r\n])|\$\$?|[%{}[\]]/gu
  const environmentArgument = /\s*\{([\w@.:\-*]+)\}/y
  let precedingCommand = -1
  let math = null

  for (let match; (match = tokens.exec(source)); ) {
    const [token] = match
    const from = match.index
    const end = tokens.lastIndex

    if (token === '%') {
      const newline = source.indexOf('\n', end)
      tokens.lastIndex = newline === -1 ? source.length : newline + 1
      continue
    }

    if (token === '\\verb') {
      const start = end + Number(source[end] === '*')
      const delimiter = source[start]
      if (delimiter && /\S/.test(delimiter)) {
        const close = source.indexOf(delimiter, start + 1)
        const newline = source.indexOf('\n', start)
        if (close !== -1 && (newline === -1 || close < newline)) {
          tokens.lastIndex = close + 1
        } else {
          issues.push({ from, message: 'Unclosed \\verb delimiter.' })
          tokens.lastIndex = newline === -1 ? source.length : newline + 1
        }
      }
      continue
    }

    if (token === '\\begin' || token === '\\end') {
      environmentArgument.lastIndex = end
      const argument = environmentArgument.exec(source)
      if (argument) {
        const name = argument[1]
        tokens.lastIndex = environmentArgument.lastIndex
        precedingCommand = tokens.lastIndex
        if (token === '\\begin') {
          if (literalEnvironment.test(name)) {
            const closing = '\\end{' + name + '}'
            const close = source.indexOf(closing, tokens.lastIndex)
            if (close === -1) {
              issues.push({ from, message: 'Missing ' + closing + '.' })
              break
            }
            tokens.lastIndex = close + closing.length
          } else {
            environments.push({ from, name })
          }
        } else if (environments.at(-1)?.name === name) {
          environments.pop()
        } else {
          const open = environments.at(-1)
          issues.push({
            from,
            message: open ? 'Expected \\end{' + open.name + '} before \\end{' + name + '}.'
              : 'No matching \\begin{' + name + '}.',
          })
          const matching = environments.findLastIndex(environment => environment.name === name)
          if (matching !== -1) environments.length = matching
        }
        continue
      }
    }

    if (math?.close === token) {
      math = null
    } else if (Object.hasOwn(mathPairs, token)) {
      if (!math) math = { from, close: mathPairs[token] }
    } else if (token === '\\)' || token === '\\]') {
      issues.push({ from, message: 'Unexpected math delimiter ' + token + '.' })
    } else if (token === '{' || (token === '[' && (groups.at(-1)?.close === ']'
      || (precedingCommand >= 0 && !source.slice(precedingCommand, from).trim())))) {
      groups.push({ from, close: token === '{' ? '}' : ']' })
    } else if (groups.at(-1)?.close === token) {
      groups.pop()
    } else if (token === '}') {
      issues.push({ from, message: 'Unexpected closing brace.' })
    }

    precedingCommand = token.startsWith('\\') ? end : -1
  }

  for (const { from, close } of groups) issues.push({ from, message: 'Missing closing ' + close + '.' })
  for (const { from, name } of environments) issues.push({ from, message: 'Missing \\end{' + name + '}.' })
  if (math) issues.push({ from: math.from, message: 'Missing math delimiter ' + math.close + '.' })
  return issues
}
