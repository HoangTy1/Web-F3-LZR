(function(){
const m = members.find(x => x.id === window.PAGE_ID);
const BASE = window.BASE || "";
if(!m){ document.body.textContent = "Không tìm thấy profile"; return; }
document.title = m.handle + " • Bio";
// banner: uses the shared banner field in data.js (the image path is relative to the project root directory).
const bnr = m.banner ? (/^(data:|https?:|\/)/.test(m.banner) ? m.banner : encodeURI(BASE + m.banner)) : "";

document.body.insertAdjacentHTML("beforeend", `
<div id="enter"><span>click to enter</span></div>
<section id="view">
  <canvas id="stars"></canvas>
  <div class="shape s1"></div><div class="shape s2"></div><div class="shape s3"></div>
  <a class="iconbtn" id="back" href="${BASE}index.html" title="Quay lại"><i class="fa-solid fa-arrow-left"></i></a>
  <button class="iconbtn" id="vol" title="Bật/tắt tiếng"><i class="fa-solid fa-volume-high"></i></button>
  <div class="wrap"><div class="pcard">
    ${bnr ? `<div class="pbanner" style="background-image:url('${bnr}')"></div>` : ""}
    <div class="top">
      <div class="pav"><i class="fa-solid fa-crown crown"></i><img src="${m.avatar}" alt=""><span class="st" data-status="${m.id}"></span></div>
      <div class="info">
        <div class="pname">${m.name} <i class="fa-solid fa-crown"></i></div>
        <div class="pbadges">${m.badges.map(badgeHTML).join("")}</div>
        <p class="pbio" id="bio"></p>
        <p class="ploc"><i class="fa-solid fa-location-dot"></i>${m.location}</p>
        <div class="psoc">${socHTML(m)}</div>
      </div>
    </div>
    <div id="bars">${"<span></span>".repeat(24)}</div>
    <div class="stats"><span><i class="fa-solid fa-heart"></i>${m.likes.toLocaleString("vi-VN")}</span><span><i class="fa-solid fa-eye"></i>${m.views.toLocaleString("vi-VN")}</span></div>
  </div></div>
  <div class="player">
    <button id="pp"><i class="fa-solid fa-play"></i></button>
    <div class="pinfo"><b>${m.song} • ${m.artist}</b><span id="time">0:00 / 0:00</span><div class="progwrap" id="progwrap"><div class="prog"><div id="pfill"></div></div></div></div>
    <div class="pctl"><i class="fa-solid fa-backward-step" id="prev"></i><i class="fa-solid fa-forward-step" id="next"></i><i class="fa-solid fa-shuffle"></i></div>
  </div>
</section>`);
updateStatus();

// ---- music ----
let audio = null, playing = false, t = 0, last = 0, hs = [];
if(m.music){ audio = new Audio(encodeURI(BASE + m.music)); audio.loop = true; audio.onerror = () => { audio = null; }; }
const fmt = s => Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0");
function setPlaying(v){
  playing = v; $("pp").innerHTML = `<i class="fa-solid fa-${v?"pause":"play"}"></i>`;
  if(audio){ v ? audio.play().catch(()=>{}) : audio.pause(); }
}

// ---- star-vocal ----
const cv = $("stars"), cx = cv.getContext("2d"); let stars = [];
function sizeStars(){ cv.width = innerWidth; cv.height = innerHeight;
  stars = Array.from({length:110},()=>({x:Math.random()*cv.width,y:Math.random()*cv.height,r:Math.random()*1.4+.3,p:Math.random()*6})); }
addEventListener("resize", sizeStars); sizeStars();

function loop(ts){
  const dt = (ts-last)/1000; last = ts;
  if(playing && !audio){ t += dt; if(t >= m.length) t = 0; }
  const pos = audio ? audio.currentTime : t, len = audio && audio.duration ? audio.duration : m.length;
  $("time").textContent = fmt(pos)+" / "+fmt(len);
  $("pfill").style.width = (pos/len*100)+"%";
  const bs = document.querySelectorAll("#bars span");
  bs.forEach((b,i)=>{
    const base = 8 + (1-i/bs.length)*8, target = playing ? base + Math.random()*16 : 6;
    hs[i] = (hs[i]||6) + (target-(hs[i]||6))*.25; b.style.height = hs[i]+"px";
  });
  cx.clearRect(0,0,cv.width,cv.height);
  stars.forEach(s=>{ s.p += .03; cx.globalAlpha = .35+.65*Math.abs(Math.sin(s.p)); cx.fillStyle = "#fff";
    cx.beginPath(); cx.arc(s.x,s.y,s.r,0,7); cx.fill(); });
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);

// ---- click to enter ----
let entered = false;
function enter(){
  if(entered) return; entered = true;
  $("enter").classList.add("hide"); $("view").classList.add("show");
  setPlaying(true);
  const el = $("bio"); let i = 0;
  (function tick(){ el.textContent = m.bio.slice(0,i++); if(i <= m.bio.length) setTimeout(tick, 70); })();
}
$("enter").addEventListener("click", enter);
addEventListener("keydown", e => { if(!entered && e.key !== "Escape") enter(); else if(e.key === "Escape") location.href = BASE+"index.html"; });

$("pp").onclick = () => setPlaying(!playing);

// click or drag anywhere along the progress bar to seek to the desired playback position (without displaying a slider thumb).
const pw = $("progwrap"); let dragging = false;
function seekTo(clientX){
  const r = pw.getBoundingClientRect();
  const p = Math.min(1, Math.max(0, (clientX - r.left) / r.width));
  const len = audio && audio.duration ? audio.duration : m.length;
  if(audio && audio.duration) audio.currentTime = p * len; else t = p * len;
  $("pfill").style.width = (p*100) + "%";
}
pw.addEventListener("pointerdown", e => { dragging = true; pw.setPointerCapture(e.pointerId); seekTo(e.clientX); });
pw.addEventListener("pointermove", e => { if(dragging) seekTo(e.clientX); });
pw.addEventListener("pointerup", () => { dragging = false; });
pw.addEventListener("pointercancel", () => { dragging = false; });
$("prev").onclick = $("next").onclick = () => { t = 0; if(audio) audio.currentTime = 0; };
$("vol").onclick = () => { if(audio) audio.muted = !audio.muted;
  $("vol").innerHTML = `<i class="fa-solid fa-volume-${audio && audio.muted ? "xmark" : "high"}"></i>`; };
})();
