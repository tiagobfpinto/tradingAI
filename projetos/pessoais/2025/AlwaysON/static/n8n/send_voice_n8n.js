function talkToAI(userInput) {
  console.log('User says:', userInput);
  fetch('https://exact-brightly-cockatoo.ngrok-free.app/webhook-test/4c9ca968-be24-4fe7-87c1-50cc35ff3b11', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({
      text: userInput
    })
  })
  .then(res => res.json())
  .then(data => {
    console.log('AI says:', data.answer);
    speak(data.answer);
  })
  .catch(err => {
    console.error(err);
  });
}