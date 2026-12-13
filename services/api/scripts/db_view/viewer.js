"use strict";
const $ = id => document.getElementById(id);
if (location.hash) {
  sessionStorage.keyForDatabase = location.hash.slice(1);
  history.replaceState(null, "", "/");
}
const date = value => value ? new Date(value).toLocaleString() : "Never";
const pair = row => [row.src_lang, row.tgt_lang].join(" → ");
const title = row => row.custom_title || row.title;
const pageSize = 30;
let users = [], documents = [], catalog = [], profile, user, view = "Accounts", tab = "Library", page = 0;
let loading = false;

async function request(path, data, image = false) {
  const upload = data instanceof File;
  const response = await fetch("/api/" + path, {
    method: data ? "POST" : "GET",
    headers: { Authorization: "Bearer " + sessionStorage.keyForDatabase, "Content-Type": upload ? "application/octet-stream" : "application/json" },
    body: upload ? data : JSON.stringify(data)
  });
  if (!response.ok) {
    const message = await response.text();
    if (response.headers.get("content-type")?.includes("application/json")) {
      const detail = JSON.parse(message).detail;
      throw Error(typeof detail === "string" ? detail : "Invalid request.");
    }
    throw Error(message);
  }
  return image ? response.blob() : response.json();
}

function add(parent, tag, text) {
  const element = document.createElement(tag);
  element.textContent = text ?? "—";
  parent.append(element);
  return element;
}

function button(parent, label, click, danger = false) {
  const b = add(parent, "button", label);
  b.onclick = click;
  if (danger) b.className = "danger";
  return b;
}

function nav(id, labels, current, choose) {
  $(id).replaceChildren();
  for (const label of labels) {
    button($(id), label, () => choose(label)).setAttribute("aria-pressed", label === current);
  }
}

function fields(data) {
  const list = add($("content"), "dl", "");
  for (const [key, value] of Object.entries(data)) {
    add(list, "dt", key.replaceAll("_", " "));
    add(list, "dd", value && typeof value === "object" ? JSON.stringify(value, null, 2) : value);
  }
}

function show(heading) {
  $("heading").textContent = heading;
  $("content").replaceChildren();
  $("failure").textContent = "";
  $("confirm").hidden = $("saveCover").hidden = true;
  $("cancel").textContent = "Close";
  $("modal").showModal();
}

async function editCover(book) {
  show(book.title);
  $("notice").textContent = "";
  const path = "catalog/" + encodeURIComponent(book.book_id) + "/cover";
  const content = $("content");
  add(content, "p", book.author + " · " + book.book_id);
  const previews = add(content, "div", "");
  previews.className = "covers";
  const current = add(previews, "img", "");
  current.alt = "Loading current cover…";
  const replacement = add(previews, "img", "");
  replacement.alt = "Choose a new image";
  add(previews, "small", "Current cover");
  add(previews, "small", "New cover");
  const label = add(content, "label", "JPEG, PNG or WebP · Up to 10 MB");
  const input = add(label, "input", "");
  input.type = "file";
  input.accept = "image/jpeg,image/png,image/webp";
  add(content, "p", "Saving changes the shared cover for all current editions (" +
    book.languages.join(", ") + ") in " + $("connection").textContent + ".");
  const save = $("saveCover");
  save.hidden = false;
  save.disabled = true;
  $("cancel").textContent = "Cancel";
  $("modal").addEventListener("close", () => {
    URL.revokeObjectURL(current.src);
    URL.revokeObjectURL(replacement.src);
    save.onclick = null;
  }, { once: true });
  input.onchange = () => {
    save.disabled = true;
    $("failure").textContent = "";
    URL.revokeObjectURL(replacement.src);
    replacement.removeAttribute("src");
    const file = input.files[0];
    if (!file) return;
    if (!file.size || file.size > 10 * 1024 * 1024 || !input.accept.split(",").includes(file.type)) {
      $("failure").textContent = "Choose a JPEG, PNG or WebP image up to 10 MB.";
      return;
    }
    replacement.onload = () => { save.disabled = false; };
    replacement.onerror = () => { $("failure").textContent = "Unable to preview this image."; };
    replacement.src = URL.createObjectURL(file);
  };
  save.onclick = async () => {
    save.disabled = input.disabled = $("cancel").disabled = true;
    save.textContent = "Saving…";
    $("failure").textContent = "";
    try {
      const result = await request(path + "?version=" + book.version, input.files[0]);
      book.version = result.version;
      $("modal").close();
      $("notice").textContent = "Cover saved for " + book.title + ".";
    } catch (error) {
      $("failure").textContent = error.message;
    } finally {
      save.textContent = "Save cover";
      save.disabled = input.disabled = $("cancel").disabled = false;
    }
  };
  try {
    const image = await request(path, undefined, true);
    if (current.isConnected && $("modal").open) {
      current.alt = "Current cover";
      current.src = URL.createObjectURL(image);
    }
  } catch (error) {
    current.alt = error.message;
  }
}

async function remove(action, label, item = null, language = null) {
  const selection = { user: user.id, action, item, language };
  show(label);
  $("cancel").textContent = "Cancel";
  add($("content"), "p", "Account #" + user.id + " · " + user.clerk_user_id);
  const status = add($("content"), "p", "Checking affected records…");
  const confirm = $("confirm");
  try {
    const preview = await request("preview", selection);
    if (!status.isConnected || !$("modal").open) return;
    status.textContent = "The following records will be permanently deleted.";
    fields(preview.counts);
    const notes = {
      account: "This removes all app data for this account. Clerk sign-in and shared documents remain.",
      library: "Removes this book from this library with all reading progress and personal translations. Saved words and the shared document remain.",
      progress: "Clears this language’s progress and personal translations. The library entry remains.",
      preferences: "Language, theme and font settings will return to defaults.",
      word: "Only this saved entry will be removed.",
      vocabulary: "Includes every saved word in this scope, even those hidden by search."
    };
    add($("content"), "p", notes[action] + " This cannot be undone.");
    confirm.hidden = false;
    confirm.disabled = false;
    if (action === "account" || action === "vocabulary") {
      const prompt = add($("content"), "label", "Type DELETE to confirm ");
      const input = add(prompt, "input", "");
      confirm.disabled = true;
      input.oninput = () => { confirm.disabled = input.value !== "DELETE"; };
      input.focus();
    }
    confirm.onclick = async () => {
      confirm.disabled = $("cancel").disabled = true;
      try {
        await request("delete", { ...selection, signature: preview.signature });
        $("modal").close();
        await load(action === "account" ? "Accounts" : view, user.id, "Deletion complete.");
      } catch (error) {
        $("failure").textContent = error.message;
      } finally {
        $("cancel").disabled = false;
      }
    };
  } catch (error) {
    status.textContent = error.message;
  }
}

const layouts = {
  Accounts: {
    columns: ["Clerk account", "User ID", "Languages", "Library", "Words", "Last seen"],
    cells: r => [r.clerk_user_id, r.id, [r.preferred_src_lang, r.preferred_tgt_lang].filter(Boolean).join(" → ") || "—", r.books, r.words, date(r.last_seen_at)]
  },
  Documents: {
    columns: ["Document", "ID", "Format", "Source", "Pages", "Translated pages", "Catalog languages", "Readers"],
    cells: r => [r.title, r.id, r.source_kind, r.src_lang, r.total_pages,
      Object.entries(r.translations || {}).map(([lang, n]) => lang + " " + n).join(" · ") || "—", r.catalog_languages?.join(", ") || "—", r.readers]
  },
  Catalog: {
    columns: ["Book", "Author", "Original", "Editions", "Catalog ID"],
    cells: r => [r.title, r.author, r.src_lang, r.languages.join(", "), r.book_id]
  },
  Library: {
    columns: ["Document", "ID", "Source", "Reading languages", "Last opened"],
    cells: r => [title(r), r.document_id, r.src_lang,
      profile.progress.filter(p => p.document_id === r.document_id).map(p => p.tgt_lang).join(", ") || "—", date(r.last_opened_at)],
    action: "library", verb: "Remove", label: r => title(r)
  },
  Progress: {
    columns: ["Document", "Languages", "Page", "Complete", "Personal translations", "Last read"],
    cells: r => [r.title, pair(r), r.current_page_number, r.completion_percent + "%", r.personal_translations, date(r.last_read_at)],
    action: "progress", verb: "Clear", label: r => r.title + " · " + pair(r)
  },
  Vocabulary: {
    columns: ["Word", "Meaning", "Languages", "Document", "Saved"],
    cells: r => [r.form, r.gloss, pair(r), r.title, date(r.created_at)],
    action: "word", verb: "Delete", label: r => r.form + " · " + r.gloss
  },
  Preferences: {
    columns: ["Source", "Target", "Interface", "Theme", "Reader font"],
    cells: r => [r.preferred_src_lang, r.preferred_tgt_lang, r.preferred_ui_lang, r.theme, r.reader_font],
    action: "preferences", verb: "Reset", label: () => "preferences"
  }
};

function current() {
  return user ? tab : view;
}

function records() {
  if (view === "Catalog") return catalog;
  return user ? profile[tab.toLowerCase()] : view === "Accounts" ? users : documents;
}

function languages(r) {
  if (current() === "Catalog") return r.languages;
  if (current() === "Documents") return [r.src_lang, ...Object.keys(r.translations || {}), ...(r.catalog_languages || [])];
  if (current() === "Progress") return [r.src_lang, r.tgt_lang];
  return [r.src_lang];
}

function render() {
  if (loading) return;
  const layout = layouts[current()];
  const query = $("search").value.trim().toLowerCase();
  const lang = $("language").value;
  const rows = records().filter(r => (!lang || languages(r).includes(lang)) &&
    (!query || Object.values(r).join(" ").toLowerCase().includes(query)));
  $("count").textContent = rows.length + " of " + records().length;
  $("actions").replaceChildren();
  if (current() === "Vocabulary" && records().length) {
    const scope = lang ? lang + " vocabulary" : "all vocabulary";
    button($("actions"), "Reset " + scope, () => remove("vocabulary", "Reset " + scope + "?", null, lang || null), true);
  }
  const area = $("records");
  area.replaceChildren();
  $("pages").replaceChildren();
  if (!rows.length) {
    add(area, "p", query || lang ? "No matching records." : "No records saved.");
    return;
  }
  const table = add(area, "table", "");
  const head = add(add(table, "thead", ""), "tr", "");
  for (const label of [...layout.columns, ""]) add(head, "th", label);
  const body = add(table, "tbody", "");
  for (const row of rows.slice(page * pageSize, (page + 1) * pageSize)) {
    const tr = add(body, "tr", "");
    for (const value of layout.cells(row)) add(tr, "td", value);
    const cell = add(tr, "td", "");
    if (view === "Accounts" && !user) button(cell, "Open →", () => load("Reader", row.id));
    else if (view === "Catalog") button(cell, "Edit cover", () => editCover(row));
    else button(cell, "Details", () => { show(current()); fields(row); });
    if (layout.action) button(cell, layout.verb, () =>
      remove(layout.action, layout.verb + " " + layout.label(row) + "?", row.id), true);
  }
  if (rows.length > pageSize) {
    button($("pages"), "Previous", () => { page--; render(); }).disabled = !page;
    add($("pages"), "small", (page + 1) + " / " + Math.ceil(rows.length / pageSize));
    button($("pages"), "Next", () => { page++; render(); }).disabled = (page + 1) * pageSize >= rows.length;
  }
}

function reset() {
  page = 0;
  $("search").value = "";
  const select = $("language");
  const source = ["Vocabulary", "Library"].includes(current());
  select.replaceChildren(new Option(source ? "All source languages" : "All languages", ""));
  const options = [...new Set(records().flatMap(languages).filter(Boolean))].sort();
  for (const lang of options) select.add(new Option(lang, lang));
  select.hidden = !options.length;
  render();
}

async function load(next = view, id = user?.id, notice = "") {
  if (loading) return;
  loading = true;
  $("refresh").disabled = true;
  $("tools").hidden = true;
  for (const key of ["tabs", "profile", "records", "pages", "views"]) $(key).replaceChildren();
  $("notice").textContent = notice + " Loading…";
  try {
    const result = await request("accounts");
    users = result.users;
    $("connection").textContent = result.database;
    if (next === "Catalog") catalog = await request("catalog");
    if (next === "Documents") documents = await request("documents");
    const account = next === "Reader" && users.find(r => r.id === id);
    if (account) profile = await request("users/" + id);
    if (account && user?.id !== id) tab = "Library";
    user = account || null;
    view = next === "Reader" && !user ? "Accounts" : next;
    nav("views", ["Accounts", "Documents", "Catalog"], user ? "Accounts" : view, name => load(name));
    if (user) {
      const info = add($("profile"), "div", "");
      add(info, "h2", "Reader #" + user.id);
      add(info, "small", user.clerk_user_id + " · Created " + date(user.created_at) + " · Last seen " + date(user.last_seen_at));
      button($("profile"), "All accounts", () => load("Accounts"));
      button($("profile"), "Delete app account", () => remove("account", "Delete app account?"), true);
      function tabs() {
        nav("tabs", ["Library", "Progress", "Vocabulary", "Preferences"], tab, name => { tab = name; tabs(); reset(); });
      }
      tabs();
    }
    $("notice").textContent = notice;
    $("tools").hidden = false;
    loading = false;
    reset();
  } catch (error) {
    $("notice").textContent = notice + " " + error.message;
  } finally {
    loading = false;
    $("refresh").disabled = false;
  }
}

$("search").oninput = $("language").onchange = () => { page = 0; render(); };
$("cancel").onclick = () => $("modal").close();
$("modal").oncancel = event => { if ($("cancel").disabled) event.preventDefault(); };
$("stop").onclick = async () => {
  try {
    await request("stop", {});
    delete sessionStorage.keyForDatabase;
    document.body.replaceChildren();
    add(document.body, "main", "Database viewer stopped. You can close this tab.");
  } catch (error) {
    $("notice").textContent = error.message;
  }
};
$("refresh").onclick = () => load();
load();
