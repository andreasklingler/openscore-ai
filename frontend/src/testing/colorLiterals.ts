/**
 * Finds colour literals in a CSS module, so component styles take colours only
 * from the design tokens (docs/spec/visual-design.md#design-tokens).
 *
 * Only declaration values are scanned, so a selector such as `.white-space`
 * never counts. `transparent`, `currentColor`, `inherit` and `color-mix()` of
 * tokens are allowed. Only innermost `{}` blocks are read, so declarations
 * before a nested rule (CSS nesting) are not scanned; the app does not use nesting.
 */

const CSS_NAMED_COLORS: ReadonlySet<string> = new Set([
  'aliceblue',
  'antiquewhite',
  'aqua',
  'aquamarine',
  'azure',
  'beige',
  'bisque',
  'black',
  'blanchedalmond',
  'blue',
  'blueviolet',
  'brown',
  'burlywood',
  'cadetblue',
  'chartreuse',
  'chocolate',
  'coral',
  'cornflowerblue',
  'cornsilk',
  'crimson',
  'cyan',
  'darkblue',
  'darkcyan',
  'darkgoldenrod',
  'darkgray',
  'darkgreen',
  'darkgrey',
  'darkkhaki',
  'darkmagenta',
  'darkolivegreen',
  'darkorange',
  'darkorchid',
  'darkred',
  'darksalmon',
  'darkseagreen',
  'darkslateblue',
  'darkslategray',
  'darkslategrey',
  'darkturquoise',
  'darkviolet',
  'deeppink',
  'deepskyblue',
  'dimgray',
  'dimgrey',
  'dodgerblue',
  'firebrick',
  'floralwhite',
  'forestgreen',
  'fuchsia',
  'gainsboro',
  'ghostwhite',
  'gold',
  'goldenrod',
  'gray',
  'green',
  'greenyellow',
  'grey',
  'honeydew',
  'hotpink',
  'indianred',
  'indigo',
  'ivory',
  'khaki',
  'lavender',
  'lavenderblush',
  'lawngreen',
  'lemonchiffon',
  'lightblue',
  'lightcoral',
  'lightcyan',
  'lightgoldenrodyellow',
  'lightgray',
  'lightgreen',
  'lightgrey',
  'lightpink',
  'lightsalmon',
  'lightseagreen',
  'lightskyblue',
  'lightslategray',
  'lightslategrey',
  'lightsteelblue',
  'lightyellow',
  'lime',
  'limegreen',
  'linen',
  'magenta',
  'maroon',
  'mediumaquamarine',
  'mediumblue',
  'mediumorchid',
  'mediumpurple',
  'mediumseagreen',
  'mediumslateblue',
  'mediumspringgreen',
  'mediumturquoise',
  'mediumvioletred',
  'midnightblue',
  'mintcream',
  'mistyrose',
  'moccasin',
  'navajowhite',
  'navy',
  'oldlace',
  'olive',
  'olivedrab',
  'orange',
  'orangered',
  'orchid',
  'palegoldenrod',
  'palegreen',
  'paleturquoise',
  'palevioletred',
  'papayawhip',
  'peachpuff',
  'peru',
  'pink',
  'plum',
  'powderblue',
  'purple',
  'rebeccapurple',
  'red',
  'rosybrown',
  'royalblue',
  'saddlebrown',
  'salmon',
  'sandybrown',
  'seagreen',
  'seashell',
  'sienna',
  'silver',
  'skyblue',
  'slateblue',
  'slategray',
  'slategrey',
  'snow',
  'springgreen',
  'steelblue',
  'tan',
  'teal',
  'thistle',
  'tomato',
  'turquoise',
  'violet',
  'wheat',
  'white',
  'whitesmoke',
  'yellow',
  'yellowgreen',
])

const COMMENT_PATTERN = /\/\*[\s\S]*?\*\//g
const INNERMOST_BLOCK_PATTERN = /\{([^{}]*)\}/g
const HEX_COLOR_PATTERN = /#[0-9a-f]{3,8}\b/gi
const COLOR_FUNCTION_PATTERN = /\b(?:rgba?|hsla?)\(/gi
/** A word that is not part of a longer identifier such as `white-space` or `--color-red`. */
const IDENTIFIER_PATTERN = /(?<![\w-])[a-z]+(?![\w-(])/gi

function removeComments(css: string): string {
  return css.replace(COMMENT_PATTERN, '')
}

function declarationValuesOf(css: string): string[] {
  const values: string[] = []
  for (const blockMatch of css.matchAll(INNERMOST_BLOCK_PATTERN)) {
    const blockBody = blockMatch[1] ?? ''
    for (const declaration of blockBody.split(';')) {
      const colonIndex = declaration.indexOf(':')
      if (colonIndex !== -1) {
        values.push(declaration.slice(colonIndex + 1))
      }
    }
  }
  return values
}

function colorLiteralsInValue(value: string): string[] {
  const hexColors = [...value.matchAll(HEX_COLOR_PATTERN)].map((match) => match[0])
  const colorFunctions = [...value.matchAll(COLOR_FUNCTION_PATTERN)].map((match) => match[0])
  const namedColors = [...value.matchAll(IDENTIFIER_PATTERN)]
    .map((match) => match[0])
    .filter((word) => CSS_NAMED_COLORS.has(word.toLowerCase()))
  return [...hexColors, ...colorFunctions, ...namedColors]
}

/** Returns every colour literal in the declaration values of `css`, in order of appearance per kind. */
export function findColorLiterals(css: string): string[] {
  const values = declarationValuesOf(removeComments(css))
  return values.flatMap((value) => colorLiteralsInValue(value))
}
