const main = document.querySelector("#main");
const nav = document.querySelector("#nav");
const dialog = document.querySelector("#dialog");
const quit = document.querySelector("#quit");

const LEVELS = { safe: "Safe to Remove", review: "Review", protected: "Protected" };
const FORMATS = {
  images: "Images", videos: "Videos", audio: "Audio", documents: "Documents",
  archives: "Archives & installers", other: "Other",
};
const CATEGORIES = {
  personal: "Personal files", entertainment: "Movies & series", installers: "Software installers",
  disk_images: "Disk images (ISO)", other: "Everything else",
};
const VIEWS = { select: "Folders", dashboard: "Dashboard", files: "Files", largest: "Largest", duplicates: "Duplicates", history: "History" };

const BUSY = ["scanning", "comparing", "matching"];

let state = {};
let kind = "personal";
let photoCheck = false;
let filter = { level: "safe", category: "", format: "", q: "", sort: "size" };
const selected = new Map();

function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

function bytes(value) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${unit ? value.toFixed(1) : value} ${units[unit]}`;
}

const count = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`;
function thumb(file) {
  if (!file.preview) return null;
  const link = `/api/preview?id=${file.id}&v=${file.modified}-${file.size}`;
  const button = h("button", { className: "thumb", "aria-label": `Enlarge ${file.name}`, onclick: (event) => {
    event.preventDefault();
    showDialog(file.name, [h("img", { className: "large", src: `${link}&size=large`, alt: file.name }), h("p", { className: "path" }, file.path)],
      [h("button", { onclick: () => dialog.close() }, "Close")]);
  } });
  button.append(h("img", { loading: "lazy", alt: "", onerror: () => button.remove(), src: link }));
  return button;
}
const fileButtons = (file, view) => h("span", { className: "links" },
  h("button", { className: "link", onclick: () => api("reveal", { id: file.id }).catch(fail) }, "Show in folder"),
  h("button", { className: "link", onclick: () => skipFolder(file.folder, view) }, "Always skip this folder"));
const badge = (level) => h("span", { className: `badge ${level}` }, LEVELS[level]);
const sum = (list) => list.reduce((total, size) => total + size, 0);

async function api(path, body) {
  let reply;
  try {
    reply = await fetch(`/api/${path}`, body && {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    showOffline();
    throw new Error("CleanSweep is not running.");
  }
  const data = await reply.json();
  if (reply.status === 401 || reply.status === 503) showOffline();
  if (!reply.ok) throw new Error(data.error);
  return data;
}

function showOffline(title = "Start CleanSweep first") {
  nav.replaceChildren();
  quit.hidden = true;
  main.replaceChildren(h("section", { className: "narrow" },
    h("h1", {}, title),
    h("p", {}, "This window needs the CleanSweep helper running on this computer to read your files."),
    h("p", {}, "Open CleanSweep Vault from your Start menu or app menu, then try again."),
    h("button", { className: "primary", onclick: () => location.reload() }, "Try again")));
}

function fail(problem) {
  showDialog("That did not work", [h("p", {}, problem.message)], [h("button", { onclick: () => dialog.close() }, "Close")]);
}

function showDialog(title, body, buttons) {
  dialog.replaceChildren(h("h2", {}, title), ...body, h("div", { className: "actions" }, buttons));
  if (!dialog.open) dialog.showModal();
}

function confirmDialog(title, body, label, danger = false) {
  return new Promise((resolve) => {
    const done = (answer) => { dialog.onclose = null; dialog.close(); resolve(answer); };
    dialog.onclose = () => resolve(false);
    const accept = h("button", { className: danger ? "danger" : "primary", onclick: () => done(true) }, label);
    showDialog(title, body(accept), [h("button", { onclick: () => done(false) }, "Cancel"), accept]);
  });
}

async function show(view) {
  try {
    state = await api("state");
    quit.hidden = false;
    if (BUSY.includes(state.status)) view = "scan";
    else if (view !== "history" && state.status !== "ready") view = "select";
    nav.replaceChildren(...(view === "scan" ? [] : Object.entries(VIEWS)
      .filter(([key]) => state.status === "ready" || ["select", "history"].includes(key))
      .map(([key, label]) => h("button", {
        onclick: () => show(key), "aria-current": key === view ? "page" : "false",
      }, label))));
    await views[view]();
  } catch (problem) {
    if (nav.childElementCount) fail(problem);
  }
}

const views = { select: selectView, scan: scanView, dashboard: dashboardView,
  files: filesView, largest: largestView, duplicates: duplicatesView, history: historyView };

async function skipFolder(path, view) {
  const yes = await confirmDialog("Always skip this folder?", () => [
    h("p", { className: "path" }, path),
    h("p", {}, "CleanSweep will ignore everything inside it, now and in later scans. You can undo this on the Folders page."),
  ], "Skip folder");
  if (!yes) return;
  try { await api("skip", { path, skip: true }); selected.clear(); show(view); } catch (problem) { fail(problem); }
}

async function selectView() {
  const { locations } = await api("locations");
  const { skipped } = await api("skipped");
  const reminder = await api("reminder");
  const chosen = new Set(locations.filter((l) => l.default).map((l) => l.path));
  const extra = [];
  const list = h("ul", { className: "rows" });
  const start = h("button", { className: "primary", onclick: async () => {
    try { await api("scan", { paths: [...chosen] }); selected.clear(); photoCheck = false; show("scan"); } catch (problem) { fail(problem); }
  } }, "Start scan");
  const draw = () => {
    list.replaceChildren(...[...locations, ...extra].map((l) => h("li", {}, h("label", {},
      h("input", { type: "checkbox", checked: chosen.has(l.path), onchange: (e) => {
        if (e.target.checked) chosen.add(l.path); else chosen.delete(l.path);
        start.disabled = !chosen.size;
      } }), h("span", {}, h("b", {}, l.label), h("small", {}, l.path))))));
    start.disabled = !chosen.size;
  };
  draw();
  main.replaceChildren(h("section", { className: "narrow" },
    h("h1", {}, "Choose folders to scan"),
    h("p", {}, "Scanning only reads your files. System and application folders are always locked."),
    state.error && h("p", { className: "error", role: "alert" }, state.error),
    list,
    h("div", { className: "actions start" },
      h("button", { onclick: () => browse(locations[0]?.path, (path) => {
        if (![...locations, ...extra].some((l) => l.path === path)) extra.push({ label: "Added folder", path });
        chosen.add(path);
        draw();
      }) }, "Add another folder"), start),
    h("h2", {}, "Folders to always skip"),
    h("p", {}, "Nothing inside these folders is scanned, listed or removed."),
    skipped.length > 0 && h("ul", { className: "rows" }, skipped.map((path) => h("li", { className: "skipped" },
      h("span", { className: "grow path" }, path),
      h("button", { onclick: () => api("skip", { path, skip: false }).then(() => show("select")).catch(fail) }, "Stop skipping")))),
    h("button", { onclick: () => browse(locations[0]?.path, (path) => {
      api("skip", { path, skip: true }).then(() => show("select")).catch(fail);
    }) }, "Add a folder to skip"),
    reminder.available && h("h2", {}, "Reminder"),
    reminder.available && h("label", { className: "check" }, h("input", { type: "checkbox", checked: reminder.enabled, onchange: (e) => {
      api("reminder", { enabled: e.target.checked }).catch((problem) => { e.target.checked = !e.target.checked; fail(problem); });
    } }), "Remind me at sign-in when my last scan was a month ago")));
}

async function browse(path, pick) {
  try {
    const data = await api(`browse?path=${encodeURIComponent(path)}`);
    showDialog("Choose a folder", [
      h("p", { className: "path" }, data.path),
      h("ul", { className: "rows scroll" },
        data.parent && h("li", {}, h("button", { className: "plain", onclick: () => browse(data.parent, pick) }, "Up one level")),
        data.folders.map((f) => h("li", {}, h("button", {
          className: "plain", disabled: !!f.locked, title: f.locked || "", onclick: () => browse(f.path, pick),
        }, f.locked ? `${f.name} (locked)` : f.name)))),
    ], [
      h("button", { onclick: () => dialog.close() }, "Cancel"),
      h("button", { className: "primary", disabled: !!data.locked, onclick: () => { dialog.close(); pick(data.path); } }, "Use this folder"),
    ]);
  } catch (problem) { fail(problem); }
}

async function scanView() {
  const title = h("h1", {});
  const detail = h("p", { "aria-live": "polite" });
  const bar = h("progress", {});
  main.replaceChildren(h("section", { className: "narrow" }, title, bar, detail,
    h("button", { onclick: () => api("cancel", {}).catch(fail) }, "Cancel")));
  // A quick photo check can finish before this page first looks, so the status alone is not enough.
  const matching = photoCheck || state.status === "matching";
  photoCheck = false;
  while (BUSY.includes(state.status)) {
    const p = state.progress;
    if (state.status === "scanning") {
      title.textContent = "Looking through your folders";
      detail.textContent = `${count(p.files, "file")} found, ${bytes(p.bytes)}`;
      bar.removeAttribute("value");
    } else {
      title.textContent = matching ? "Comparing your photos" : "Checking for duplicates";
      detail.textContent = `${p.checked.toLocaleString()} of ${p.to_check.toLocaleString()} ${matching ? "photos" : "possible matches"} checked`;
      bar.max = p.to_check || 1;
      bar.value = p.checked;
    }
    await new Promise((resolve) => setTimeout(resolve, 400));
    state = await api("state");
  }
  await show(state.status !== "ready" ? "select" : matching ? "duplicates" : "dashboard");
  if (matching && state.error) fail(new Error(state.error));
}

function dashboardView() {
  const none = { count: 0, size: 0 };
  const open = (change) => { filter = { level: "", category: "", format: "", q: "", sort: "size", ...change }; selected.clear(); show("files"); };
  const row = (label, data, click) => h("li", {}, h("button", { className: "plain split", onclick: click },
    h("span", {}, label), h("span", {}, `${count(data.count, "item")}, ${bytes(data.size)}`)));
  const safe = state.levels.safe || none;
  main.replaceChildren(
    h("section", { className: "lead" },
      h("p", {}, "Safe to remove"),
      h("h1", {}, bytes(safe.size)),
      h("p", {}, `${count(safe.count, "item")} flagged. Extra copies of files take up ${bytes(state.duplicates.size)}; the two totals can overlap.`),
      h("div", { className: "actions start" },
        h("button", { className: "primary", onclick: () => open({ level: "safe" }) }, "Review safe items"),
        h("button", { onclick: () => show("duplicates") }, `See ${count(state.duplicates.groups, "duplicate group")}`))),
    h("div", { className: "columns" },
      h("section", {}, h("h2", {}, "By importance"), h("ul", { className: "rows" },
        Object.keys(LEVELS).map((k) => row(badge(k), state.levels[k] || none, () => open({ level: k }))))),
      h("section", {}, h("h2", {}, "By type"), h("ul", { className: "rows" },
        Object.keys(CATEGORIES).map((k) => row(CATEGORIES[k], state.categories[k] || none, () => open({ category: k }))))),
      h("section", {}, h("h2", {}, "By format"), h("ul", { className: "rows" },
        Object.keys(FORMATS).map((k) => row(FORMATS[k], state.formats[k] || none, () => open({ format: k })))))),
    h("p", { className: "note" }, `Scanned ${count(state.progress.files, "file")} in ${state.progress.seconds} seconds. `
      + `${count(state.progress.skipped, "locked folder")} skipped, ${count(state.progress.unreadable, "item")} could not be read.`));
}

function filesView() {
  const list = h("ul", { className: "rows files" });
  const total = h("p", { className: "note", "aria-live": "polite" });
  const more = h("button", { onclick: () => load(false) }, "Show more");
  const remove = h("button", { className: "primary", onclick: removeSelected });
  let shown = 0;
  let request = 0;
  const params = () => new URLSearchParams(filter);
  const update = () => {
    remove.disabled = !selected.size;
    remove.textContent = selected.size
      ? `Remove ${count(selected.size, "item")} (${bytes(sum([...selected.values()]))})` : "Nothing selected";
  };
  async function load(reset) {
    const mine = ++request;
    if (reset) shown = 0;
    try {
      const data = await api(`files?${params()}&offset=${shown}`);
      if (mine !== request) return;
      if (reset) list.replaceChildren();
      list.append(...data.files.map((f) => h("li", {}, h("label", {},
        h("input", { type: "checkbox", disabled: f.level === "protected", checked: selected.has(f.id), onchange: (e) => {
          if (e.target.checked) selected.set(f.id, f.size); else selected.delete(f.id);
          update();
        } }), thumb(f),
        h("span", { className: "grow" }, h("b", {}, f.name), h("small", {}, f.path), h("small", {}, f.reason), fileButtons(f, "files")),
        badge(f.level), h("span", { className: "size" }, bytes(f.size))))));
      shown += data.files.length;
      more.hidden = shown >= data.total;
      total.textContent = data.total ? `${count(data.total, "item")}, ${bytes(data.size)}` : "Nothing matches these filters.";
    } catch (problem) { fail(problem); }
  }
  const changed = () => { selected.clear(); update(); load(true); };
  const choice = (label, key, options) => h("label", {}, label, h("select", {
    onchange: (e) => { filter[key] = e.target.value; changed(); },
  }, Object.entries(options).map(([value, text]) => h("option", { value, selected: filter[key] === value }, text))));
  let wait;
  main.replaceChildren(h("h1", {}, "Files"),
    h("div", { className: "filters" },
      choice("Importance", "level", { "": "All", ...LEVELS }),
      choice("Type", "category", { "": "All", ...CATEGORIES }),
      choice("Format", "format", { "": "All", ...FORMATS }),
      choice("Sort by", "sort", { size: "Largest", oldest: "Oldest", name: "Name" }),
      h("label", {}, "Search", h("input", { type: "search", value: filter.q, oninput: (e) => {
        clearTimeout(wait);
        wait = setTimeout(() => { filter.q = e.target.value; changed(); }, 250);
      } }))),
    total, list, more,
    h("div", { className: "bar" },
      h("button", { onclick: async () => {
        try {
          const data = await api(`ids?${params()}`);
          selected.clear();
          data.files.forEach(([id, size]) => selected.set(id, size));
          update();
          await load(true);
          if (data.project_files) total.textContent += `. ${count(data.project_files, "project file")} left out; tick them yourself if you want them removed.`;
        } catch (problem) { fail(problem); }
      } }, "Select all matching"),
      h("button", { onclick: () => { selected.clear(); update(); load(true); } }, "Clear"), remove));
  update();
  return load(true);
}

async function largestView(path = "") {
  const data = await api(`largest?path=${encodeURIComponent(path)}`);
  const open = (next) => largestView(next).catch(fail);
  const top = data.folders[0]?.size || 1;
  main.replaceChildren(h("h1", {}, "Largest files and folders"),
    h("p", {}, "Totals cover the files CleanSweep listed. Locked and skipped folders are not counted."),
    h("p", { className: "path" }, data.path ? `${data.path}, ${bytes(data.size)}` : `All scanned folders, ${bytes(data.size)}`),
    ...(data.parent === null ? [] : [h("button", { onclick: () => open(data.parent) }, "Up one level")]),
    h("div", { className: "columns" },
      h("section", {}, h("h2", {}, "Folders"), data.folders.length ? h("ul", { className: "rows" }, data.folders.map((f) => h("li", {},
        h("button", { className: "plain", onclick: () => open(f.path) },
          h("span", { className: "split" }, h("span", { className: "path" }, f.name), h("span", { className: "size" }, bytes(f.size))),
          h("meter", { max: top, value: f.size, "aria-hidden": "true" }),
          h("small", {}, count(f.count, "item")))))) : h("p", {}, "No folders inside this one.")),
      h("section", {}, h("h2", {}, "Largest files"), h("ul", { className: "rows copies" }, data.files.map((f) => h("li", {}, thumb(f),
        h("span", { className: "grow" }, h("b", {}, f.name), h("small", {}, f.path), fileButtons(f, "largest")),
        h("span", { className: "size" }, bytes(f.size))))))));
}

async function removeSelected() {
  const ids = [...selected.keys()];
  const yes = await confirmDialog("Remove these items?", () => [
    h("p", {}, `${count(ids.length, "item")}, ${bytes(sum([...selected.values()]))}. No protected files are included.`),
    h("p", {}, `Files go to the ${state.trash}. Empty folders and broken shortcuts are removed directly.`),
  ], "Remove");
  if (yes) run("delete", { ids });
}

const KINDS = {
  personal: ["Duplicates", "Checked twice: the file sizes match, and so do the SHA-256 checksums of the full contents. Protected copies are never selected for you."],
  software: ["Project & program files", "These files are identical, but projects and programs often need each copy. Nothing is selected for you. Leave them alone unless you are sure."],
  similar: ["Similar photos", "These photos look alike but are not identical, such as resized copies or shots taken moments apart. Compare them before removing any. Nothing is selected for you, and protected photos stay locked."],
  different: ["Not duplicates", "These files share a name, but their size or checksum shows the contents differ. Keep them, unless you check them yourself."],
};

function kindTabs() {
  const counts = { personal: state.duplicates.groups, software: state.software.groups, similar: state.similar, different: state.lookalikes };
  return [h("h1", {}, KINDS[kind][0]), h("div", { className: "tabs" }, Object.entries(KINDS).map(([key, [label]]) => h("button", {
    "aria-pressed": String(key === kind), onclick: () => { kind = key; show("duplicates"); },
  }, counts[key] === null ? label : `${label} (${counts[key].toLocaleString()})`))), h("p", {}, KINDS[kind][1])];
}

async function similarView() {
  const look = h("button", { className: state.similar === null ? "primary" : "", onclick: async () => {
    try { await api("similar", {}); photoCheck = true; show("scan"); } catch (problem) { fail(problem); }
  } }, state.similar === null ? "Look for similar photos" : "Check again");
  if (state.similar === null) {
    main.replaceChildren(...kindTabs(), look);
    return;
  }
  selected.clear();
  const list = h("div", {});
  const more = h("button", { onclick: () => load().catch(fail) }, "Show more");
  const remove = h("button", { className: "primary", onclick: removeSelected });
  const update = () => {
    remove.disabled = !selected.size;
    remove.textContent = selected.size ? `Remove ${count(selected.size, "photo")} (${bytes(sum([...selected.values()]))})` : "No photos selected";
  };
  let shown = 0;
  async function load() {
    const data = await api(`similar?offset=${shown}`);
    list.append(...data.groups.map((group) => h("section", {}, h("h2", {}, count(group.items.length, "similar photo")),
      h("ul", { className: "rows copies" }, group.items.map((f) => h("li", {}, thumb(f),
        h("span", { className: "grow" }, h("b", {}, f.name), h("small", {}, f.path),
          h("small", {}, `${f.pixels.join(" × ")} pixels, ${bytes(f.size)}`), fileButtons(f, "duplicates")),
        badge(f.level),
        h("label", {}, h("input", { type: "checkbox", disabled: f.level === "protected", onchange: (e) => {
          if (e.target.checked) selected.set(f.id, f.size); else selected.delete(f.id);
          update();
        } }), "Remove")))))));
    shown += data.groups.length;
    more.hidden = shown >= data.total;
    if (!data.total) list.append(h("p", {}, "No similar photos found."));
  }
  main.replaceChildren(...kindTabs(), list, more, h("div", { className: "bar" }, look, remove));
  update();
  await load();
}

async function differentView() {
  const list = h("div", {});
  const more = h("button", { onclick: () => load().catch(fail) }, "Show more");
  let shown = 0;
  async function load() {
    const data = await api(`lookalikes?offset=${shown}`);
    list.append(...data.groups.map((group) => h("section", {}, h("h2", {}, group.reason),
      h("ul", { className: "rows copies" }, group.items.map((f) => h("li", {}, thumb(f),
        h("span", { className: "grow" }, h("b", {}, f.name), h("small", {}, f.path), fileButtons(f, "duplicates")),
        badge(f.level), h("span", { className: "size" }, bytes(f.size), h("small", {}, `${f.size.toLocaleString()} bytes`))))))));
    shown += data.groups.length;
    more.hidden = shown >= data.total;
    if (!data.total) list.append(h("p", {}, "No files with matching names and different contents."));
  }
  main.replaceChildren(...kindTabs(), list, more);
  await load();
}

async function duplicatesView() {
  if (kind === "different") return differentView();
  if (kind === "similar") return similarView();
  const list = h("div", {});
  const choices = new Map();
  const merge = h("button", { className: "primary", onclick: () => mergeSelected(choices) });
  const more = h("button", { onclick: () => load() }, "Show more");
  let shown = 0;
  const update = () => {
    const removed = [...choices.values()].flatMap((c) => [...c.remove].map(() => c.size));
    merge.disabled = !removed.length;
    merge.textContent = removed.length ? `Merge: remove ${count(removed.length, "copy").replace("copys", "copies")} (${bytes(sum(removed))})` : "No copies selected";
  };
  function card(group) {
    const choice = { keep: group.items[0].id, size: group.size, items: group.items,
      remove: new Set(group.items.slice(1).filter((f) => f.level !== "protected" && !f.needed).map((f) => f.id)) };
    choices.set(group.id, choice);
    const rows = h("ul", { className: "rows copies" });
    const draw = () => {
      rows.replaceChildren(...group.items.map((f) => h("li", { className: f.id === choice.keep ? "keep" : "" }, thumb(f),
        h("span", { className: "grow" }, h("b", {}, f.name), h("small", {}, f.path),
          h("small", {}, `Modified ${new Date(f.modified).toLocaleDateString()}`), fileButtons(f, "duplicates")),
        badge(f.level),
        h("label", {}, h("input", { type: "radio", name: `keep-${group.id}`, checked: f.id === choice.keep, onchange: () => {
          choice.keep = f.id;
          choice.remove.delete(f.id);
          draw();
          update();
        } }), "Original"),
        h("label", {}, h("input", { type: "checkbox", checked: choice.remove.has(f.id), disabled: f.id === choice.keep, onchange: (e) => {
          if (e.target.checked) choice.remove.add(f.id); else choice.remove.delete(f.id);
          update();
        } }), "Remove"))));
    };
    draw();
    return h("section", {}, h("h2", {}, `${count(group.items.length, "identical file")}, ${bytes(group.size)} each`),
      h("small", { title: group.hash }, `Same size (${group.size.toLocaleString()} bytes) and same SHA-256 (${group.hash.slice(0, 12)}…)`), rows);
  }
  async function load() {
    const data = await api(`duplicates?kind=${kind}&offset=${shown}`);
    list.append(...data.groups.map(card));
    shown += data.groups.length;
    more.hidden = shown >= data.total;
    if (!data.total) list.append(h("p", {}, "No duplicates found in these folders."));
    update();
  }
  main.replaceChildren(...kindTabs(),
    list, more, h("div", { className: "bar" },
      h("button", { onclick: () => { choices.forEach((c) => c.remove.clear());
        list.querySelectorAll("input[type=checkbox]").forEach((box) => { box.checked = false; }); update(); } }, "Clear"), merge));
  await load();
}

async function mergeSelected(choices) {
  const groups = [...choices].filter(([, c]) => c.remove.size).map(([id, c]) => ({ id, keep: c.keep, remove: [...c.remove] }));
  const removed = [...choices.values()].flatMap((c) => c.items.filter((f) => c.remove.has(f.id)));
  const guarded = removed.filter((f) => f.level === "protected").length;
  const yes = await confirmDialog("Merge these duplicates?", (accept) => {
    accept.disabled = guarded > 0;
    return [
      h("p", {}, `Extra copies to remove: ${removed.length.toLocaleString()}, ${bytes(sum(removed.map((f) => f.size)))}. One original stays in each group.`),
      h("p", {}, `Each file is checked again first, then moved to the ${state.trash}.`),
      guarded > 0 && h("label", { className: "warn" }, h("input", { type: "checkbox", onchange: (e) => { accept.disabled = !e.target.checked; } }),
        `Also remove ${count(guarded, "protected copy").replace("copys", "copies")}`),
    ];
  }, "Merge");
  if (yes) run("merge", { groups, confirm_protected: guarded > 0 });
}

async function run(action, body) {
  main.replaceChildren(h("section", { className: "narrow" }, h("h1", {}, "Working"), h("progress", {}),
    h("p", {}, "Checking each file again before it is removed.")));
  try {
    const { results } = await api(action, body);
    selected.clear();
    state = await api("state");
    summary(action, body, results);
  } catch (problem) {
    await show(action === "delete" ? "files" : "duplicates");
    fail(problem);
  }
}

function summary(action, body, results) {
  const done = results.filter((r) => r.ok);
  const stuck = results.filter((r) => r.needs_permanent);
  const skipped = results.filter((r) => !r.ok && !r.needs_permanent);
  const trashed = done.filter((r) => r.result === "moved to trash");
  const gone = done.filter((r) => r.result === "deleted permanently");
  const table = (title, rows) => rows.length > 0 && h("section", {}, h("h2", {}, title),
    h("ul", { className: "rows" }, rows.slice(0, 200).map((r) => h("li", {}, h("span", {}, h("b", {}, r.path), h("small", {}, r.result))))),
    rows.length > 200 && h("p", { className: "note" }, "The full list is in History."));
  main.replaceChildren(h("div", {}, h("h1", {}, `${count(done.length, "item")} removed`),
    trashed.length > 0 && h("p", {}, `${bytes(sum(trashed.map((r) => r.size)))} moved to the ${state.trash}. Empty it to get this space back.`),
    gone.length > 0 && h("p", {}, `${bytes(sum(gone.map((r) => r.size)))} deleted permanently and recovered.`),
    table("Skipped, still in place", skipped),
    table(`Cannot go to the ${state.trash}`, stuck),
    h("div", { className: "actions start" },
      h("button", { className: "primary", onclick: () => show("dashboard") }, "Back to dashboard"),
      done.length > gone.length && h("button", { onclick: () => undo(done.filter((r) => r.result !== "deleted permanently").map((r) => r.log)) }, "Undo"),
      stuck.length > 0 && h("button", { className: "danger", onclick: () => removeForGood(action, body, stuck) }, "Delete these permanently"))));
  main.focus();
}

async function undo(ids) {
  main.replaceChildren(h("section", { className: "narrow" }, h("h1", {}, "Putting files back"), h("progress", {})));
  try {
    const { results } = await api("restore", { ids });
    const back = results.filter((r) => r.ok).length;
    const stuck = results.filter((r) => !r.ok);
    main.replaceChildren(h("div", {}, h("h1", {}, `${count(back, "item")} restored`),
      back > 0 && h("p", {}, "They are back where they were. Scan again to see them in your lists."),
      stuck.length > 0 && h("section", {}, h("h2", {}, "Not restored"), h("ul", { className: "rows" },
        stuck.slice(0, 200).map((r) => h("li", {}, h("b", {}, r.path), h("small", {}, r.result))))),
      h("div", { className: "actions start" }, h("button", { className: "primary", onclick: () => show("history") }, "Open history"))));
    main.focus();
  } catch (problem) {
    await show("history");
    fail(problem);
  }
}

async function removeForGood(action, body, stuck) {
  const yes = await confirmDialog("Delete permanently?", (accept) => {
    accept.disabled = true;
    return [
      h("p", {}, `${count(stuck.length, "file")}, ${bytes(sum(stuck.map((r) => r.size)))}. This cannot be undone.`),
      h("label", {}, "Type DELETE to confirm", h("input", { type: "text", autocomplete: "off", oninput: (e) => { accept.disabled = e.target.value !== "DELETE"; } })),
    ];
  }, "Delete permanently", true);
  if (!yes) return;
  const ids = new Set(stuck.map((r) => r.id));
  const next = action === "delete" ? { ids: [...ids] } : { ...body,
    groups: body.groups.map((g) => ({ ...g, remove: g.remove.filter((id) => ids.has(id)) })).filter((g) => g.remove.length) };
  run(action, { ...next, mode: "permanent", confirm: "DELETE" });
}

async function historyView() {
  const data = await api("history");
  main.replaceChildren(h("h1", {}, "History"),
    h("p", { className: "note" }, `Full log: ${data.file}`),
    data.entries.length ? h("ul", { className: "rows" }, data.entries.map((e) => h("li", { className: "skipped" }, h("span", { className: "grow" },
      h("b", {}, e.path), h("small", {}, `${new Date(e.time).toLocaleString()}: ${e.result}`),
      e.kept && h("small", {}, `Kept: ${e.kept}`)),
      e.restored ? h("small", {}, "Restored") : e.can_restore && h("button", { onclick: () => undo([e.id]) }, "Restore")))) : h("p", {}, "Nothing has been removed yet."));
}

quit.addEventListener("click", async () => {
  try { await api("quit", {}); showOffline("CleanSweep is closed"); } catch (problem) { fail(problem); }
});

const install = document.querySelector("#install");
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  install.hidden = false;
  install.onclick = () => { event.prompt(); install.hidden = true; };
});
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
show("dashboard");
