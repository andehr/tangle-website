(function () {
  // Gallery plates that are Tangle video exports play while hovered (not with reduced motion).
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.querySelectorAll(".plates .p[data-video]").forEach(function (p) {
    p.classList.add("has-video");
    var v = document.createElement("video");
    v.src = p.dataset.video; v.poster = p.dataset.poster; v.muted = true; v.playsInline = true; v.loop = true; v.preload = "none";
    v.setAttribute("aria-hidden", "true");
    p.append(v);
    var tag = document.createElement("span"); tag.className = "play"; tag.textContent = "▶ hover to play"; p.append(tag);
    p.addEventListener("pointerenter", function () { if (p.dataset.restart) v.currentTime = 0; v.play().catch(function () {}); tag.textContent = "playing"; });
    p.addEventListener("pointerleave", function () { v.pause(); tag.textContent = "▶ hover to play"; });
  });
})();
