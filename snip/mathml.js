// LaTeX on stdin -> MathML that Word understands. Exit code 1 and the reason if the LaTeX is broken. KaTeX is MIT, see katex-LICENSE.txt.
const katex = require('./katex.min.js'); let tex = '';
process.stdin.on('data', d => tex += d).on('end', () => {
  try {
    const h = katex.renderToString(tex, {output: 'mathml', displayMode: true, strict: false});
    process.stdout.write(h.match(/<math[\s\S]*<\/math>/)[0].replace(/<\/?semantics>|<annotation[\s\S]*?<\/annotation>/g, ''));
  } catch (e) { process.stderr.write(String(e.message)); process.exitCode = 1; }
});
