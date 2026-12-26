import type { SourceRequirement } from './SourcePanel'

function diffTokens(before: string[], after: string[]) {
  let start = 0, end = 0
  while (start < Math.min(before.length, after.length) && before[start] === after[start]) start++
  while (end < Math.min(before.length, after.length) - start && before[before.length - 1 - end] === after[after.length - 1 - end]) end++
  const prefix = before.slice(0, start)
  const suffix = end ? before.slice(before.length - end) : []
  const a = before.slice(start, before.length - end)
  const b = after.slice(start, after.length - end)
  const parts: { kind: 'same' | 'del' | 'ins'; text: string }[] = []
  if (prefix.length) parts.push({ kind: 'same', text: prefix.join('') })
  if (a.length * b.length <= 20000 && a.length > 0 && b.length > 0) {
    const dp: number[][] = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0))
    for (let i = a.length - 1; i >= 0; i--) {
      for (let j = b.length - 1; j >= 0; j--) {
        dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
      }
    }
    let i = 0, j = 0
    while (i < a.length && j < b.length) {
      if (a[i] === b[j]) { parts.push({ kind: 'same', text: a[i] }); i++; j++ }
      else if (dp[i + 1][j] >= dp[i][j + 1]) { parts.push({ kind: 'del', text: a[i] }); i++ }
      else { parts.push({ kind: 'ins', text: b[j] }); j++ }
    }
    while (i < a.length) parts.push({ kind: 'del', text: a[i++] })
    while (j < b.length) parts.push({ kind: 'ins', text: b[j++] })
  } else {
    if (a.length) parts.push({ kind: 'del', text: a.join('') })
    if (b.length) parts.push({ kind: 'ins', text: b.join('') })
  }
  if (suffix.length) parts.push({ kind: 'same', text: suffix.join('') })
  return parts
}

export function TextDiff({ before, after }: { before: string; after: string }) {
  const parts = diffTokens(before.split(/(\s+)/), after.split(/(\s+)/))
  return <p className="whitespace-pre-wrap">{parts.map((part, index) =>
    part.kind === 'del' ? <del key={index} className="text-danger">{part.text}</del>
      : part.kind === 'ins' ? <ins key={index} className="text-success">{part.text}</ins>
      : <span key={index}>{part.text}</span>
  )}</p>
}
export function RevisionDiff({ requirements }: { requirements: { added: SourceRequirement[]; deleted: SourceRequirement[]; changed: { before: SourceRequirement; after: SourceRequirement }[] } }) {
  return <section aria-label="Requirement changes" className="space-y-4">
    <h2 className="text-lg font-semibold">Requirement changes</h2>
    {requirements.changed.map((item, i) => <article key={i} className="p-4 border rounded"><h3>Changed: {item.after.id || item.after.internal_id}</h3><TextDiff before={item.before.text} after={item.after.text} /><p className="text-muted-foreground">{item.after.source_ref}</p></article>)}
    {(['added', 'deleted'] as const).map(kind => requirements[kind].map((item, i) => <article key={`${kind}-${i}`} className="p-4 border rounded"><h3>{kind === 'added' ? 'Added' : 'Removed'}: {item.id || item.internal_id}</h3><p>{item.text}</p><p>{item.source_ref}</p></article>))}
  </section>
}
