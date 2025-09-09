import { playBase64Audio as playVisualAudio } from '../js/visual-audio.js';
import { toggleElementById, postData } from '../js/utils.js';

/* DOM */
const sphere    = document.getElementById('sphere');
const answerDiv = document.getElementById('answer');
const sendBtn   = document.getElementById('send-btn');
const talkBtn   = document.getElementById('talk-btn');
const textInput = document.getElementById('text-input');
const toggle_test = document.getElementById('toggle-test');
const toggle_audio_mode = document.getElementById('toggle-audio-mode');

let audio_mode = true;

/* Estado de gravação */
let mediaRecorder = null;
let audioChunks   = [];
let recording     = false;

/* VAD */
const LIMIAR = 10;
let vadStream, vadAudioCtx, vadAnalyser, vadRafId;

/* Expor áudio corrente para poderes parar */
let currentBotAudio = null;

/* Flag para controlar se o bot está a falar */
let botIsSpeaking = false;

/* ---------- util ---------- */
function stopAllAudioPlayback() {
  if (currentBotAudio) {
    try { currentBotAudio.pause(); } catch {}
    try { currentBotAudio.src = ''; } catch {}
    currentBotAudio = null;
  }
  // quaisquer <audio> inline (se existirem)
  document.querySelectorAll('audio').forEach(a => {
    try { a.pause(); a.currentTime = 0; a.src = ''; } catch {}
  });
  botIsSpeaking = false;
}

/* wrapper: toca áudio base64 + chama cb quando acabar */
function playBase64Audio(base64, cb) {
  botIsSpeaking = true;
  currentBotAudio = playVisualAudio(base64);  // função importada devolve <audio> (garante isso no visual-audio.js)
  if (currentBotAudio && cb) {
    currentBotAudio.addEventListener('ended', () => {
      botIsSpeaking = false;
      // Pequeno delay para garantir que o áudio terminou completamente
      setTimeout(cb, 200);
    }, { once: true });
  } else if (cb) {
    // fallback: tenta chamar cb ~dps
    botIsSpeaking = false;
    setTimeout(cb, 300);
  }
}

/* ---------- toggle test webhook ---------- */
if (toggle_test) {
  toggle_test.addEventListener('click', () => {
    postData('/test_mode_toggle', { test_webhook: toggle_test.checked });
  });
}

if (toggle_audio_mode) {
  toggle_audio_mode.addEventListener('click', () => {
    postData('/toggle_audio_mode', { toggle_audio: toggle_audio_mode.checked });
    audio_mode = !audio_mode;  // inverte o estado
    toggleElementById('talk-btn');

    //inverte o estado dos botoes de mensagem
    toggleElementById('text-input');
    toggleElementById('send-btn');
  });
}

/* ---------- TEXT FLOW ---------- */
async function sendTextToFlask(userText) {
  try {
    const response = await fetch('/agent_txt', {
      method : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body   : JSON.stringify({ text: userText })
    });

    if (!response.ok) {
      const errText = await response.text();
      console.error('/agent_txt FAIL', response.status, errText);
      throw new Error("Erro na resposta da rede");
    }
    return await response.json();
  } catch (error) {
    console.error(error);
    return { answer: "Desculpe, ocorreu um erro ao contactar o assistente.", audioBase64: null };
  }
}

sendBtn?.addEventListener('click', async () => {
  const userText = textInput.value.trim();
  if (!userText) {
    answerDiv.textContent = "Por favor, escreva algo.";
    return;
  }
  sphere.classList.add('thinking');
  answerDiv.textContent = "A pensar...";

  const data = await sendTextToFlask(userText);

  answerDiv.textContent = data.answer || "Sem resposta.";
  if (data.audioBase64) {
    playBase64Audio(data.audioBase64, startVoiceDetectionAndRecording);
  } else {
    startVoiceDetectionAndRecording();
  }
  sphere.classList.remove('thinking');
});

/* ---------- AUDIO FLOW ---------- */

async function sendAudioToFlask(audioBlob) {
  try {
    const formData = new FormData();
    formData.append('audio', audioBlob, 'recording.webm');

    const response = await fetch('/agent_audio', {
      method: 'POST',
      body: formData
    });

    if (!response.ok) {
      const errText = await response.text();
      console.error('/agent_audio FAIL', response.status, errText);
      throw new Error("Erro na resposta da rede");
    }

    const data = await response.json();
    answerDiv.textContent = data.answer || "Sem resposta.";

    if (data.audioBase64) {
      playBase64Audio(data.audioBase64, startVoiceDetectionAndRecording);
    } else {
      startVoiceDetectionAndRecording();
    }

    return data;
  } catch (error) {
    console.error(error);
    answerDiv.textContent = "Erro ao processar o áudio.";
    return { answer: "Desculpe, ocorreu um erro ao contactar o assistente.", audioBase64: null };
  }
}

async function startRecording() {
  stopVAD();
  stopAllAudioPlayback();

  if (!navigator.mediaDevices?.getUserMedia) {
    answerDiv.textContent = "Gravação de áudio não suportada neste navegador.";
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    mediaRecorder = new MediaRecorder(stream);
    audioChunks = [];

    mediaRecorder.ondataavailable = e => {
      if (e.data.size > 0) audioChunks.push(e.data);
    };

    mediaRecorder.onstop = async () => {
      const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
      sphere.classList.add('thinking');
      answerDiv.textContent = "A pensar...";
      await sendAudioToFlask(audioBlob);
      sphere.classList.remove('thinking');
    };

    mediaRecorder.start();
    recording = true;
    if (talkBtn) talkBtn.textContent = "Parar";
    answerDiv.textContent = "Gravando... fale agora.";
  } catch (err) {
    answerDiv.textContent = "Não foi possível acessar o microfone.";
  }
}

/* VAD: escuta mic e dispara startRecording() quando detectar voz */
async function startVoiceDetectionAndRecording() {
  stopVAD();
  
  // Se o bot ainda está a falar, não iniciar o VAD
  if (botIsSpeaking) {
    console.log("Bot ainda está a falar, aguardando...");
    return;
  }

  if (!navigator.mediaDevices?.getUserMedia) {
    answerDiv.textContent = "Gravação de áudio não suportada neste navegador.";
    return;
  }
  
  try {
    vadStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    vadAudioCtx = new AudioContext();
    const source = vadAudioCtx.createMediaStreamSource(vadStream);
    vadAnalyser = vadAudioCtx.createAnalyser();
    vadAnalyser.fftSize = 2048;
    source.connect(vadAnalyser);
    const data = new Uint8Array(vadAnalyser.fftSize);
    answerDiv.textContent = "À escuta...";

    const detect = () => {
      // Se o bot começou a falar, parar o VAD
      if (botIsSpeaking) {
        stopVAD();
        return;
      }

      vadAnalyser.getByteTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) {
        const v = data[i] - 128;
        sum += v * v;
      }
      const rms = Math.sqrt(sum / data.length);
      
      // Só detectar voz se o bot não estiver a falar
      if (rms > LIMIAR && !botIsSpeaking) {
        stopAllAudioPlayback();  // cala o bot
        startRecording();        // começa a gravar user
        stopVAD();
        return;
      }
      vadRafId = requestAnimationFrame(detect);
    };
    detect();
  } catch (err) {
    answerDiv.textContent = "Não foi possível acessar o microfone para escuta.";
  }
}

/* stopVAD helper */
function stopVAD() {
  if (vadRafId) cancelAnimationFrame(vadRafId);
  if (vadAudioCtx) vadAudioCtx.close();
  if (vadStream) vadStream.getTracks().forEach(t => t.stop());
  vadRafId = vadAudioCtx = vadStream = vadAnalyser = null;
}

/* botão manual fallback */
talkBtn?.addEventListener('click', async () => {
  if (!recording) {
    stopAllAudioPlayback();
    await startRecording();
  } else {
    mediaRecorder?.stop();
    recording = false;
    if (talkBtn) talkBtn.textContent = "Falar";
  }
});

