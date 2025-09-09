/* ───────── utils import ───────── */
import { toggleElementById } from '../js/utils.js';   
import { playBase64Audio } from '../js/visual-audio.js';   
/* ───────── DOM refs ───────── */
const sphere          = document.getElementById('sphere');
const startBtn        = document.getElementById('start-call-btn');
const endBtn          = document.getElementById('end-call-btn');
const textInput       = document.getElementById('text-input');
const answerDiv       = document.getElementById('answer');
const bars            = Array.from(document.querySelectorAll('.bar'));

/* ───────── Audio analyser (lazy‑init) ───────── */
let audioCtx   = null;
let analyser   = null;
let rafId      = null;

/* ───────── Event wiring ───────── */
document.addEventListener('DOMContentLoaded', () => {
  startBtn?.addEventListener('click', () => {
    toggleElementById('start-call-section');
    toggleElementById('active-call-section');
    postStartCall();
  });

  endBtn?.addEventListener('click', () => {
    toggleElementById('start-call-section');
    toggleElementById('active-call-section');
    textInput.value = '';
    answerDiv.textContent = '';
  });
});

/* ───────── POST /start_call and play intro ───────── */
async function postStartCall () {
  try {
    const r = await fetch('/start_call', {
      method : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body   : JSON.stringify({})
    });

    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const { audioBase64 } = await r.json();

    if (audioBase64) playBase64Audio(audioBase64);
  } catch (err) {
    console.error('Erro ao iniciar chamada:', err);
  }
}

