#!/usr/bin/env node
// Print the visible menu / SCP texts of an E139 OM-Emu session.
//
//   node tools/art_ui_text.mjs 'wait:1500,menu'
//   node tools/art_ui_text.mjs 'wait:1500,ok,down,right'
//   node tools/art_ui_text.mjs --patch /tmp/pack.json#mod1,mod2 'wait:1500,menu'
//   DEV=evf node tools/art_ui_text.mjs 'wait:1500,menu'
//
// Needs the OM-Emu checkout (OM_EMU, default /Users/daniel/om-emu). The text is
// the GUI lab's draw_log reconstructed by screenTexts; see
// docs/ART_UI_CAPTURE.md. Read-only: nothing is patched or flashed.
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const root = process.env.OM_EMU ?? '/Users/daniel/om-emu';
const load = (rel) => import(pathToFileURL(path.join(root, rel)));
const { openSession } = await load('emu/host/session.mjs');
const { screenTexts } = await load('emu/src/lab/menuwalk.mjs');

const args = process.argv.slice(2);
const patches = [];
let tokens = 'wait:1500,menu';
for (let i = 0; i < args.length; i++) {
  if (args[i] === '--patch') patches.push(args[++i]);
  else tokens = args[i];
}
const s = await openSession({ model: process.env.MODEL ?? 'E139',
                              device: process.env.DEV ?? 'tft',
                              ...(patches.length ? { patch: patches } : {}),
                              out: process.env.OUT ?? '/tmp/art_ui_text' });
const show = (tag) => {
  const pl = s.player, lab = pl?.session?.lab;
  let size;
  try { size = pl.session.frame('boundary', true).slice(0, 2); } catch (e) { size = [720, 480]; }
  let texts;
  try { texts = screenTexts(lab.draw_log, size); } catch (e) { console.log(`--- ${tag}: ${e.message}`); return; }
  console.log(`--- ${tag}: gui=${pl?.status_doc?.gui_name} frame=${size.join('x')} visible texts=${texts.length}`);
  for (const t of texts) console.log(`  ${JSON.stringify(t.text)} at [${t.box.join(',')}] colour ${t.colour}`);
};
try {
  for (const tok of tokens.split(',')) {
    const r = s.step(tok);
    console.log(`step ${tok}: ok=${r.ok} gui=${r.gui} ${r.error ? 'error=' + r.error : ''}`);
    if (!r.ok) break;
    show(tok);
  }
} finally {
  const sum = s.close();
  console.log('summary ok:', sum.ok, 'failed:', JSON.stringify(sum.failed));
}
