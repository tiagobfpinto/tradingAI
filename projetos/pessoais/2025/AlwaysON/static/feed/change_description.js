document.querySelector('.edit-btn').addEventListener('click', () => {
  document.getElementById('editModal').style.display = 'block';
});

document.getElementById('saveDescription').addEventListener('click', async () => {
  const desc = document.getElementById('descriptionInput').value;
  const res = await fetch('/update_description', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ description: desc })
  });
  if (res.ok) {
    document.getElementById('editModal').style.display = 'none';
    // Optionally update description text on the page
    document.querySelector('.bio-text').textContent = desc;
  }
});
