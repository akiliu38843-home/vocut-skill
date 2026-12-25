(() => {
  const $ = selector => document.querySelector(selector);
  const sections = [...document.querySelectorAll("main > section")];
  const chapters = [...document.querySelectorAll("dialog a")];
  const dialog = $("#chapters");
  const toggle = $("#present");
  const presentLabel = toggle.textContent;
  const last = sections.length - 1;
  let current = -1;
  let presenting = false;
  let scheduled = false;
  const number = n => String(n).padStart(2, "0");

  const motion = $("#motion");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let enabled = true;
  function animate() {
    const on = enabled && !reduced.matches;
    document.body.classList.toggle("motion", on);
    motion.textContent = on ? motion.dataset.on : motion.dataset.off;
    motion.setAttribute("aria-pressed", String(on));
    motion.disabled = reduced.matches;
  }
  motion.onclick = () => { enabled = !enabled; animate(); };
  reduced.addEventListener("change", animate);
  animate();

  // Reuse only embedded evidence. No second copy in the output file.
  const stills = document.querySelectorAll("figure img");
  document.querySelectorAll(".reel i").forEach((frame, i) => {
    if (stills[i]) frame.append(stills[i].cloneNode());
    else if (stills.length) frame.remove();
  });

  function select(n) {
    if (current === n) return;
    if (current >= 0) {
      sections[current].classList.remove("active");
      chapters[current].removeAttribute("aria-current");
    }
    current = n;
    const palette = getComputedStyle(sections[n]);
    document.body.classList.toggle("night", palette.getPropertyValue("--paper").trim() ===
      palette.getPropertyValue("--dark").trim());
    sections[n].classList.add("active");
    chapters[n].setAttribute("aria-current", "step");
    $("output").textContent = number(n) + " / " + number(last);
    $("#prev").disabled = n === 0;
    $("#next").disabled = n === last;
  }

  function update() {
    scheduled = false;
    let progress = current / last;
    if (!presenting) {
      const middle = (innerHeight + $("header").offsetHeight) / 2;
      const next = sections.findIndex(el => el.getBoundingClientRect().bottom > middle);
      select(next < 0 ? last : next);
      const range = document.documentElement.scrollHeight - innerHeight;
      progress = range ? scrollY / range : 0;
    }
    $(".track i").style.transform = "scaleX(" + Math.min(1, Math.max(0, progress)) + ")";
  }

  function schedule() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(update);
  }

  function go(n) {
    if (n < 0 || n > last) return;
    if (dialog.open) dialog.close();
    select(n);
    const section = sections[n];
    section.focus({ preventScroll: true });
    if (presenting) window.scrollTo(0, 0);
    else section.scrollIntoView({ block: "start" });
    schedule();
  }

  function mode(show) {
    presenting = show;
    document.body.classList.toggle("show", show);
    toggle.textContent = show ? toggle.dataset.back : presentLabel;
    toggle.setAttribute("aria-pressed", String(show));
    $(".controls").hidden = !show;
    go(current);
  }

  const viewer = $(".viewer");
  if (viewer) {
    const canvas = $(".canvas");
    const zoom = $("#zoom");
    const setSize = full => {
      canvas.classList.toggle("full", full);
      zoom.textContent = full ? zoom.dataset.fit : zoom.dataset.full;
      canvas.scrollTo(0, 0);
    };
    zoom.onclick = () => setSize(!canvas.classList.contains("full"));
    viewer.onclose = () => canvas.replaceChildren();
    for (const image of document.querySelectorAll("figure img")) {
      const button = document.createElement("button");
      button.className = "enlarge";
      button.setAttribute("aria-haspopup", "dialog");
      button.title = viewer.getAttribute("aria-label");
      image.replaceWith(button);
      button.append(image);
      button.onclick = () => {
        canvas.replaceChildren(image.cloneNode());
        viewer.showModal();
        setSize(false);
      };
    }
  }
  $("#contents").onclick = () => dialog.showModal();
  toggle.onclick = () => mode(!presenting);
  $("#prev").onclick = () => go(current - 1);
  $("#next").onclick = () => go(current + 1);
  document.querySelectorAll('a[href^="#"]').forEach(link => {
    link.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      go(sections.findIndex(section => "#" + section.id === link.hash));
    });
  });
  document.addEventListener("keydown", event => {
    if ($("dialog[open]") || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key === "Escape" && presenting) mode(false);
    else if (event.key === "ArrowLeft") go(current - 1);
    else if (event.key === "ArrowRight") go(current + 1);
    else if (presenting && event.key === "Home") go(0);
    else if (presenting && event.key === "End") go(last);
    else if (presenting && event.key === " " && !event.target.closest("a,button")) go(current + 1);
    else return;
    event.preventDefault();
  });
  addEventListener("scroll", schedule, { passive: true });
  addEventListener("resize", schedule);
  addEventListener("load", schedule);
  $("nav").hidden = false;
  update();
})();
