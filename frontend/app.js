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
  // An in-service instance that is no longer in the target group was just killed
  const gone = i.lifecycle === "InService" && i.health === "launching";
  if (i.lifecycle.startsWith("Terminat") || gone || i.health === "draining" || i.health === "unhealthy") return ["dying", "DOWN"];
  if (i.health === "healthy") return ["healthy", "UP"];
  return ["starting", "STARTING"];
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
          return `<li class="${cls}${serving}"><span class="state">${text}</span><span class="id">${i.id}</span></li>`;
        }).join("")
      : `<li class="dying"><span class="state">DOWN</span><span class="id">no instances</span></li>`;
  }

  const passed = Math.floor((Date.now() - statusAt) / 1000);
  const timer = $("timer");
  if (status.recovering_for != null) {
    timer.className = "panel row recovering";
    timer.textContent = `Recovering · ${clock(status.recovering_for + passed)}`;
  } else {
    timer.className = "panel row";
    timer.textContent = status.last_recovery != null
      ? `All healthy · last recovery ${status.last_recovery} s`
      : "All healthy · no attacks yet";
  }

  $("s-attacks").textContent = status.attacks;
  $("s-avg").textContent = seconds(status.avg_recovery);
  $("s-best").textContent = seconds(status.best_recovery);

  setButton($("btn-server"), "Terminate one instance", status.next_server_attack - passed);
  if (status.az_left_today === 0) {
    $("btn-az").disabled = true;
    $("btn-az").textContent = "Daily zone limit reached";
  } else {
    setButton($("btn-az"), "Terminate a whole zone", status.next_az_attack - passed);
  }

  // Explain why the buttons are locked, so nobody thinks the site is broken
  const locked = status.next_server_attack - passed > 0;
  const t = status.last_target || {};
  const who = status.last_type === "az" ? `zone ${t.az}` : `an instance in ${t.az}`;
  const ago = status.last_attack_ago != null ? status.last_attack_ago + passed : null;
  $("hint").textContent = locked && ago != null
    ? `Last attack: ${who}, ${clock(ago)} ago. One attack every 2 minutes for everyone.`
    : "";
}

function setButton(btn, text, wait) {
  btn.disabled = wait > 0;
  btn.textContent = wait > 0 ? `Available in ${clock(wait)}` : text;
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
    $("probe-where").textContent = "no response";
    dot.className = "dot fail";
    fail++;
  }
  $("ok").textContent = ok;
  $("fail").textContent = fail;
}

async function attack(e) {
  const type = e.currentTarget.dataset.type;
  $("msg").textContent = "Sending…";
  try {
    const r = await fetch("/api/attack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type }),
    });
    const d = await r.json();
    $("msg").textContent = r.ok
      ? (type === "az" ? `Terminating every instance in ${d.target.az}` : `Terminating ${d.target.instance} (${d.target.az})`)
      : d.error || "Request failed";
  } catch (err) {
    $("msg").textContent = "Request failed";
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
