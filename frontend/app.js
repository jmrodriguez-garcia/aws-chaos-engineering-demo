// Panel: asks /api/status every 2 s and calls the web (/app/) every second
// to see which instance answers.

const $ = (id) => document.getElementById(id);
let status = null;
let statusAt = 0;
let servingId = null;
let ok = 0;
let fail = 0;

const seconds = (s) => (s == null ? "–" : `${s} s`);
const clock = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

function instanceState(i) {
  if (i.lifecycle.startsWith("Terminating") || i.health === "draining" || i.health === "unhealthy") return ["dying", "💀 cayendo"];
  if (i.health === "healthy") return ["healthy", "✅ en pie"];
  return ["starting", "⏳ arrancando"];
}

function render() {
  if (!status) return;
  $("offline").classList.toggle("hidden", status.online);
  $("live").classList.toggle("hidden", !status.online);
  if (!status.online) return;

  for (const box of document.querySelectorAll(".az")) {
    const list = status.instances.filter((i) => i.az === box.dataset.az);
    box.querySelector("ul").innerHTML = list.length
      ? list.map((i) => {
          const [cls, text] = instanceState(i);
          const serving = i.id === servingId ? " serving" : "";
          return `<li class="${cls}${serving}"><b>${text}</b>${i.id}</li>`;
        }).join("")
      : `<li class="dying"><b>💀 sin servidores</b></li>`;
  }

  const passed = Math.floor((Date.now() - statusAt) / 1000);
  const timer = $("timer");
  if (status.recovering_for != null) {
    timer.className = "card timer recovering";
    timer.textContent = `🛠️ Recuperándose… ${clock(status.recovering_for + passed)}`;
  } else {
    timer.className = "card timer";
    timer.textContent = status.last_recovery != null
      ? `✅ Todo en pie · la última vez se recuperó en ${status.last_recovery} s`
      : "✅ Todo en pie · nadie la ha atacado todavía";
  }

  $("s-attacks").textContent = status.attacks;
  $("s-avg").textContent = seconds(status.avg_recovery);
  $("s-best").textContent = seconds(status.best_recovery);

  setButton($("btn-server"), "💥 Tirar un servidor", status.next_server_attack - passed);
  if (status.az_left_today === 0) {
    $("btn-az").disabled = true;
    $("btn-az").textContent = "Límite de ataques de zona de hoy alcanzado";
  } else {
    setButton($("btn-az"), "☢️ Tirar una zona entera", status.next_az_attack - passed);
  }

  // Explain why the buttons are locked, so nobody thinks the site is broken
  const locked = status.next_server_attack - passed > 0;
  const t = status.last_target || {};
  const who = status.last_type === "az" ? `la zona ${t.az}` : `un servidor (${t.az})`;
  const ago = status.last_attack_ago != null ? status.last_attack_ago + passed : null;
  $("hint").textContent = locked && ago != null
    ? `Alguien ha tirado ${who} hace ${clock(ago)}. Solo se permite un ataque cada 2 minutos para que todos podáis ver cómo se recupera.`
    : "";
}

function setButton(btn, text, wait) {
  btn.disabled = wait > 0;
  btn.textContent = wait > 0 ? `Próximo ataque disponible en ${clock(wait)}` : text;
}

async function loadStatus() {
  try {
    const r = await fetch("/api/status");
    status = await r.json();
    statusAt = Date.now();
  } catch (e) {
    // keep the last data
  }
  render();
}

async function probe() {
  const dot = $("probe-dot");
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 2500);
    const r = await fetch("/app/whoami", { cache: "no-store", signal: ctrl.signal });
    clearTimeout(t);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    servingId = d.instance;
    $("probe-where").innerHTML = `${d.az}<small>${d.instance}</small>`;
    dot.className = "dot ok";
    ok++;
  } catch (e) {
    $("probe-where").textContent = "sin respuesta…";
    dot.className = "dot fail";
    fail++;
  }
  $("ok").textContent = ok;
  $("fail").textContent = fail;
}

async function attack(e) {
  const type = e.currentTarget.dataset.type;
  $("msg").textContent = "Atacando…";
  try {
    const r = await fetch("/api/attack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type }),
    });
    const d = await r.json();
    $("msg").textContent = r.ok
      ? (type === "az" ? `☢️ Has tirado la zona ${d.target.az}` : `💥 Has tirado ${d.target.instance} (${d.target.az})`)
      : d.error || "No se ha podido atacar";
  } catch (err) {
    $("msg").textContent = "No se ha podido atacar";
  }
  loadStatus();
}

$("btn-server").addEventListener("click", attack);
$("btn-az").addEventListener("click", attack);

loadStatus();
probe();
setInterval(loadStatus, 2000);
setInterval(probe, 1000);
setInterval(render, 1000);
