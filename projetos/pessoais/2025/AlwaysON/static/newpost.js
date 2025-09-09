

function toggleVisibility(id){
  const el=document.getElementById(id);
  el.style.display=el.style.display==='none'||!el.style.display?'block':'none';
}
function showLoader(){document.getElementById('loading-overlay').style.display='flex';}
function hideLoader(){document.getElementById('loading-overlay').style.display='none';}
function createNewPost(){toggleVisibility('new-post-form');}

function displayNewPost(data) {
  // Se ainda vier como array, usa o primeiro elemento
  if (Array.isArray(data) && data.length) data = data[0];

  const html = `
    <div class="post-card">
      <div class="post-header">
        <span class="platform-icon instagram"></span>
        <span class="post-status">published</span>
      </div>

      <h4 class="post-title">${data["Topic of post"] || "Untitled"}</h4>

      ${data.image_url
        ? `<img src="${data.image_url}" alt="Generated image" class="post-image">`
        : ""}

      <p class="post-content">${data.Description || ""}</p>

      <div class="post-footer">
        <span>Just now</span>
        <div class="stats">
          <span><i data-lucide="eye"></i> 0</span>
          <span><i data-lucide="heart"></i> 0</span>
          <span><i data-lucide="message-circle"></i> 0</span>
          <span><i data-lucide="share-2"></i> 0</span>
        </div>
      </div>
    </div>
  `;

  document.getElementById("new-post-preview").innerHTML = html;
  lucide.createIcons();
}


document.getElementById('new-post-btn').addEventListener('click',createNewPost);

document.getElementById('submit-topic').addEventListener('click',async()=>{
  const prompt=document.getElementById('topics-text').value.trim();
  if(!prompt){alert('Enter a topic first!');return;}
  showLoader();
  try{
    const res=await fetch('/new_post',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt})});
    if(!res.ok)throw new Error(`Server returned ${res.status}`);
    const data=await res.json();
    displayNewPost(data);
    toggleVisibility('new-post-form');
  }catch(err){
    console.error(err);
    alert('Failed to create post.');
  }finally{hideLoader();}
});
