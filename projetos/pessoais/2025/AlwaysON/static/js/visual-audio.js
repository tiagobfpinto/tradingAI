// Simple volume-reactive pulsing animation for the sphere

/* ───────── Audio analyser (lazy‑init) ───────── */
let audioCtx   = null;
let analyser   = null;
let rafId      = null;

export function playBase64Audio(base64) {
  const audio = new Audio(`data:audio/mp3;base64,${base64}`);
  const sphere = document.getElementById('sphere');
  
  // Create audio context and analyser if needed
  if (!audioCtx) {
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 256;
    analyser.smoothingTimeConstant = 0.8;
  }
  
  // Resume context if suspended
  if (audioCtx.state === 'suspended') {
    audioCtx.resume();
  }
  
  // Create source and connect to analyser
  const source = audioCtx.createMediaElementSource(audio);
  source.connect(analyser);
  analyser.connect(audioCtx.destination);
  
  // Start pulsing animation
  sphere.classList.add('speaking');
  
  const dataArray = new Uint8Array(analyser.frequencyBinCount);
  let silentFrames = 0;
  
  function animate() {
    analyser.getByteFrequencyData(dataArray);
    
    // Calculate average volume
    let sum = 0;
    for (let i = 0; i < dataArray.length; i++) {
      sum += dataArray[i];
    }
    const average = sum / dataArray.length;
    const volume = average / 255; // Normalize to 0-1
    
    // Check for silence
    if (volume < 0.01) {
      silentFrames++;
    } else {
      silentFrames = 0;
    }
    
    // Update sphere size based on volume
    const scale = 1 + (volume * 0.3); // Scale between 1 and 1.3
    const glow = 40 + (volume * 40); // Glow between 40px and 80px
    
    sphere.style.transform = `scale(${scale})`;
    sphere.style.boxShadow = `0 0 ${glow}px var(--primary), 0 0 0 8px #ddd inset`;
    
    // Continue animation if audio is playing and not silent for too long
    if (!audio.paused && !audio.ended && silentFrames < 30) {
      rafId = requestAnimationFrame(animate);
    } else {
      cleanup();
    }
  }
  
  function cleanup() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    
    sphere.classList.remove('speaking');
    sphere.style.transform = 'scale(1)';
    sphere.style.boxShadow = '0 0 40px var(--primary), 0 0 0 8px #ddd inset';
    
    try {
      source.disconnect();
    } catch (e) {
      // Ignore disconnect errors
    }
  }
  
  // Set up event handlers
  audio.onended = cleanup;
  audio.onerror = cleanup;
  audio.onpause = cleanup;
  
  // Start playing and animating
  audio.play()
    .then(() => {
      animate();
    })
    .catch(error => {
      console.error('Audio playback failed:', error);
      cleanup();
    });
  return audio; // Return the audio element for further control if needed
}