let drawingCount = 0
export function drawing(q) {
  // Original schematic variants for the fictional catalog. No source photos needed.
  const variant = Math.floor(Number(q.id.split('-').pop()) / 60) % 3
  const dark = { Black: '#10171b', Blue: '#122f66', Brown: '#48251c' }[q.color] || '#22342e'
  const light = { Black: '#465054', Blue: '#4765a8', Brown: '#905d3e' }[q.color] || '#56766d'
  const stamp = 'frame' + ++drawingCount
  const lens = {
    Rectangle: [
      'M54 69 Q121 59 205 70 Q220 72 218 86 L208 149 Q206 164 189 165 Q128 171 74 165 Q57 162 55 145 L43 87 Q40 72 54 69Z',
      'M46 72 Q124 57 211 76 Q224 79 220 96 L207 147 Q203 165 184 168 Q123 176 75 164 Q58 161 54 141 L40 89 Q37 75 46 72Z',
      'M52 62 Q130 58 205 69 Q224 72 219 95 L207 144 Q202 165 174 166 L86 165 Q58 165 51 140 L41 89 Q36 64 52 62Z',
    ][variant],
    Round: 'M208 117 A75 71 0 1 1 58 117 A75 71 0 1 1 208 117Z',
    Square: 'M79 51 Q131 44 194 54 Q218 56 215 89 L205 153 Q198 183 173 184 L97 184 Q67 179 61 154 L51 82 Q50 55 79 51Z',
    'Cat Eye': 'M41 61 Q97 43 190 73 Q223 83 215 115 Q203 178 126 173 Q68 165 57 120Z',
  }[q.shape]
  const weight = [10, 7, 14][variant]
  const hardware = variant === 1 ? '#dca96c' : '#cbcecb'
  function half(flip) {
    return `<g transform="${flip ? 'translate(480 0) scale(-1 1)' : ''}">
      <path d="M47 81 L144 28 Q151 23 162 26 L291 51 Q317 56 326 90" stroke="${dark}" stroke-width="9" stroke-linecap="round" fill="none"/>
      <path d="M49 78 L145 26 Q153 23 164 26 L293 51" stroke="${light}" stroke-width="3" fill="none"/>
      <path d="M198 96 Q217 73 240 77" stroke="${dark}" stroke-width="11" fill="none"/>
      <path d="M198 93 Q217 70 240 74" stroke="${light}" stroke-width="2" fill="none"/>
      <path d="${lens}" fill="url(#${stamp}glass)" stroke="${dark}" stroke-width="${weight+2}" transform="translate(0 3)"/>
      <path d="${lens}" fill="none" stroke="url(#${stamp}rim)" stroke-width="${weight}"/>
      <path d="${lens}" fill="none" stroke="#ffffff" stroke-opacity=".16" stroke-width="1.5" transform="translate(0 -2)"/>
      <rect x="${q.shape==='Round'?46:33}" y="77" rx="4" width="28" height="15" fill="${dark}"/>
      <rect x="${q.shape==='Round'?52:39}" y="83" rx="1.5" width="13" height="3" fill="${hardware}"/>
      </g>`
  }
  return `<svg viewBox="0 0 480 222" class="drawing" role="img" aria-label="Illustration of fictional eyewear">
    <defs><linearGradient id="${stamp}rim" x2="0" y2="1"><stop stop-color="${light}"/><stop offset=".09" stop-color="${dark}"/><stop offset=".89" stop-color="${dark}"/><stop offset="1" stop-color="${light}"/></linearGradient>
    <linearGradient id="${stamp}glass" x1="0" y1="0" x2="1" y2=".6"><stop stop-color="#cde1e2" stop-opacity=".68"/><stop offset=".46" stop-color="#f7fbfb" stop-opacity=".38"/><stop offset=".47" stop-color="#c5dcdf" stop-opacity=".35"/><stop offset="1" stop-color="#f3f6fa" stop-opacity=".62"/></linearGradient>
    <radialGradient id="${stamp}shadow"><stop stop-color="#10362f" stop-opacity=".18"/><stop offset="1" stop-color="#10362f" stop-opacity="0"/></radialGradient></defs>
    <ellipse cx="240" cy="189" rx="212" ry="15" fill="url(#${stamp}shadow)"/>
    ${half(false)}${half(true)}</svg><small>Illustration · fictional frame</small>`
}

// The comparison is presentation only. Neither snapshot is sent back as a quote.
export function comparePair(prior, next) {
  if (next.status !== 'proposed' || !prior?.session || prior.session !== next.session) return null
  const old = next.previous || (prior.status === 'proposed' ? prior.comparison?.old :
    ['held','ready'].includes(prior.status) ? prior.quote : null)
  const offer = next.proposal
  if (!old || !offer || !old.id || !offer.id ||
      ![old.total,offer.total,old.eta,offer.eta].every(Number.isInteger)) return null
  return {old, offer, delta:offer.total-old.total, days:offer.eta-old.eta,
    sameLook:old.color===offer.color && old.shape===offer.shape}
}
