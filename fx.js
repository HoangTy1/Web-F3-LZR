(function(){
  const st = document.createElement("style");
  st.textContent = `
  *{cursor:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAABIElEQVR42mNMiIz+z8DAwGBmZsbAwMDAEBoT/5yBgYFBVFRAioEOgIlhgAFOB7x+/eHZ69cfng37EGC5decOupgkclqAhQKt0sSAhwAjzIf+Xu6SDAwMDGoqKgzYcgUMUDskBk8IwAC9Q2LgQwA53w9ESAyeEKBWSOAqPXGF1OALAUpDAgZyU5MlGRgYGCbPnvt8UIcACy4J9DjduG3nc+SQwFV3wHx+597dIZoLyE0TP77/YED2+fa9B54P7VxAbEigx3lSYiJJbcuhmwbQfa7A9Z6BgYGBQUdOkIGBgYEhe+pwSQOEfI6e2jN99SVJCYmhEwKezg4oJSC6z9EBsSEx9NIAoXoeXT2hkBh6JSG55UZ0aBBKGlq6et3zQRECAC+fpn+2GLlmAAAAAElFTkSuQmCC) 1 1, auto !important}
  *{-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
  img{-webkit-user-drag:none}
  .ripple{position:fixed;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;border:2px solid rgba(255,255,255,.9);
    pointer-events:none;z-index:99999;animation:rip .6s ease-out forwards}
  @keyframes rip{to{transform:scale(6);opacity:0}}
  .spark{position:fixed;width:6px;height:6px;margin:-3px 0 0 -3px;border-radius:50%;pointer-events:none;z-index:99999;
    animation:spk .7s ease-out forwards}
  @keyframes spk{to{transform:translate(var(--dx),var(--dy)) scale(.2);opacity:0}}`;
  document.head.appendChild(st);
  const colors = ["#ffffff","#ff5fa2","#7aa7e6","#f5b301","#23c552"];
  addEventListener("pointerdown", e=>{
    const r = document.createElement("div");
    r.className = "ripple"; r.style.left = e.clientX+"px"; r.style.top = e.clientY+"px";
    document.body.appendChild(r); setTimeout(()=>r.remove(), 650);
    for(let i=0;i<10;i++){
      const s = document.createElement("div"), a = i/10*Math.PI*2 + Math.random()*.5, d = 40 + Math.random()*35;
      s.className = "spark"; s.style.left = e.clientX+"px"; s.style.top = e.clientY+"px";
      s.style.background = colors[i%colors.length];
      s.style.setProperty("--dx", Math.cos(a)*d+"px"); s.style.setProperty("--dy", Math.sin(a)*d+"px");
      document.body.appendChild(s); setTimeout(()=>s.remove(), 750);
    }
  });
  // ---- prevent users from copying the content. ----
  ["copy","cut","contextmenu","selectstart","dragstart"].forEach(ev =>
    document.addEventListener(ev, e => e.preventDefault()));
  document.addEventListener("keydown", e => {
    if((e.ctrlKey || e.metaKey) && ["c","x","a","s","u","p"].includes(e.key.toLowerCase())) e.preventDefault();
  });
})();
