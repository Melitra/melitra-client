// The launcher substitutes the private directory for this Claude session.
const folder = __SESSION_FOLDER__
const pane = 'melitra-replies'
let current
let expanded = new Set()
async function load($, turn) {
  const id = turn || (await $.fs.read(folder + '/latest')).trim()
  if (!/^\d+$/.test(id)) throw new Error('Invalid turn')
  const review = JSON.parse(await $.fs.read(folder + '/turn-' + id + '.json'))
  if (current?.id !== id) expanded = new Set()
  current = { id, review }
}

export function register(on) {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'multi-replies', description: 'Expand Why and How for a Multi reply' })
    await $.fs.write(folder + '/reader-ready', 'yes')
    return next(e)
  })
  on('prompt.attachment', async ($, e, next) => {
    const result = await next(e)
    if (e.origin?.kind !== 'hook' || e.origin.event !== 'Stop') return result
    const turn = result.text?.match(/Multi replies · \/multi-replies (\d+) to expand Why or How/)
    if (!turn) return result
    const source = folder + '/turn-' + turn[1] + '.md'
    if (!result.text.includes(source)) return result
    const full = await $.fs.read(source)
    return { text: result.text + '\n\nOriginal participant feedback:\n' + full }
  })
  on('command.run', { command: 'multi-replies' }, async ($, e) => {
    try { await load($, e.args?.trim()) }
    catch { return { text: 'No Multi replies for that turn.' } }
    await $.ui.open({ id: pane, title: 'Multi replies', focus: true, closeOnEscape: true })
    return {}
  })
  on('ui.render', { component: 'Pane' }, async ($, e, next) => {
    if (e.requestId !== pane || !current) return next(e)
    const { Box, Text, Button, Markdown } = $.ui.resolve(e)
    const children = []
    let control = 0
    for (const [i, reply] of current.review.entries()) {
      children.push(Text({ bold: true, children: [reply.name] }))
      for (const [j, part] of reply.parts.entries()) {
        const key = i + '-' + j
        if (part.label) {
          const open = expanded.has(key)
          const hotkey = "1234567890abcdefghijklmnopqrstuvwxyz"[control++]
          children.push(Button({
            key, hotkey, plain: true,
            label: (open ? '▾ ' : '▸ ') + part.label,
            onPress: () => {
              if (expanded.has(key)) expanded.delete(key)
              else expanded.add(key)
              $.ui.invalidate('ui.render')
            },
          }))
          if (!open) continue
        }
        if (part.body) children.push(Markdown({ text: part.body }))
      }
    }
    return Box({ flexDirection: 'column', children })
  })
}
