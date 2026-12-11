const names = [
  'alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'eta', 'theta',
  'iota', 'kappa', 'lambda', 'mu', 'nu', 'xi', 'omicron', 'pi',
  'rho', 'sigma', 'tau', 'upsilon', 'phi', 'chi', 'psi', 'omega',
]
const lower = 'αβγδεζηθικλμνξοπρστυφχψω'
const upper = 'ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ'
const adobeSymbol = 'abgdezhqiklmnxoprstufcyw'
const standardCapitals = new Set(['Γ', 'Δ', 'Θ', 'Λ', 'Ξ', 'Π', 'Σ', 'Υ', 'Φ', 'Ψ', 'Ω'])

const greekAlphabet = [
  ...names.map((name, index) => [lower[index], name === 'omicron' ? null : name,
    adobeSymbol.charCodeAt(index), name]),
  ...names.map((name, index) => [upper[index], standardCapitals.has(upper[index])
    ? name[0].toUpperCase() + name.slice(1) : null, adobeSymbol.toUpperCase().charCodeAt(index), 'capital ' + name]),
]

const variants = [
  ['ς', 'varsigma', 86, 'final sigma'],
  ['ϵ', 'varepsilon', null, 'variant epsilon'],
  ['ϑ', 'vartheta', 74, 'variant theta'],
  ['ϰ', 'varkappa', null, 'variant kappa'],
  ['ϖ', 'varpi', 118, 'variant pi'],
  ['ϱ', 'varrho', null, 'variant rho'],
  ['ϕ', 'varphi', 106, 'variant phi'],
  ['ϒ', null, 161, 'upsilon with hook'],
]

export const greekSymbols = [...greekAlphabet, ...variants]

export const greekPdfCodes = new Map(greekSymbols
  .filter(([, , code]) => code != null).map(([glyph, , code]) => [glyph, code]))
