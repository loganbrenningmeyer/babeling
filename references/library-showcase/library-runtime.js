const Library = (() => {
  const paths = {
    search: '<circle cx="10.5" cy="10.5" r="5.5"/><path d="m15 15 4 4"/>',
    arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
    chevron: '<path d="m6 9 6 6 6-6"/>',
    more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    book: '<path d="M4 19V5a2 2 0 0 1 2-2h14v18H6a2 2 0 1 1 0-4h14M8 7h8"/>',
    bookmark: '<path d="M6 4h12v16l-6-4-6 4z"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
  };
  const icon = name => `<svg width="18" height="18" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">${paths[name] || ""}</svg>`;
  const esc = value => String(value ?? "").replace(/[&<>"']/g, symbol => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[symbol]);
  const normalize = value => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase();
  const position = edition => edition.page ? `Page ${edition.page} of ${edition.total}` : "Not started";
  const pair = edition => `<span class="lib-pair"><span><small>Study</small> ${esc(edition.study)}</span><span><small>Reference</small> ${esc(edition.reference)}</span></span>`;
  const cover = book => book.cover
    ? `<img class="lib-cover" src="${book.cover}" alt="" width="240" height="340">`
    : `<span class="lib-cover lib-cover-missing" aria-label="No cover">${icon("book")}</span>`;
  const option = (value, label, selected) => `<option value="${value}" ${selected === value ? "selected" : ""}>${label}</option>`;

  function mount({ render }) {
    const library = document.getElementById("library");
    let allBooks = structuredClone(LibraryData.books);
    let currentId = allBooks[0].id;
    let view = "books";
    let sort = "recent";
    let query = "";
    let anchor;
    let menuTrigger;
    let dialogTrigger;
    let updateOnClose = false;
    const overlay = document.createElement("div");
    overlay.className = "lib-panel";
    overlay.setAttribute("popover", "manual");
    overlay.setAttribute("role", "group");
    const dialog = document.createElement("dialog");
    dialog.className = "lib-dialog";
    dialog.setAttribute("aria-labelledby", "lib-dialog-title");
    const notice = document.createElement("div");
    notice.className = "lib-notice";
    notice.setAttribute("role", "status");
    document.body.append(overlay, dialog, notice);
    let noticeTimeout;

    function announce(message) {
      notice.textContent = message;
      clearTimeout(noticeTimeout);
      noticeTimeout = setTimeout(() => { notice.textContent = ""; }, 3200);
    }

    function refresh() {
      const term = normalize(query.trim());
      const books = allBooks.map(book => ({
        ...book, edition: book.editions.find(item => item.id === book.selected) || book.editions[0],
      }));
      const filtered = books.filter(book => normalize(`${book.title} ${book.author}`).includes(term));
      const sortValue = book => sort === "title" ? book.title : book.edition?.[sort] || "zzzz";
      if (sort !== "recent") filtered.sort((a, b) => sortValue(a).localeCompare(sortValue(b)));
      const vocabulary = LibraryData.vocabulary.filter(item => books.some(book => book.id === item.book));
      const wordTitle = item => books.find(book => book.id === item.book).title;
      const words = vocabulary.filter(item => normalize(`${item.word} ${wordTitle(item)}`).includes(term));
      const vocab = () => words.length ? `<ul class="lib-vocab">${words.map(item => `
        <li><details><summary><strong>${esc(item.word)}</strong><span>${esc(item.meaning)}</span><small>${esc(item.language)}</small></summary>
          <p><i>${esc(item.line)}</i><br><span>${esc(wordTitle(item))}</span></p></details></li>`).join("")}</ul>`
        : `<p class="lib-empty">${term ? "No matching words." : "No saved words."}</p>`;

      // Keep the live input through a redraw so typing and mobile focus stay continuous.
      const activeSearch = library.querySelector("[data-search]:focus");
      const content = document.createElement("template");
      content.innerHTML = render({
        books: filtered, allBooks: books, current: books.find(book => book.id === currentId),
        vocabulary: words, view, sort, query, wordCount: vocabulary.length, esc, cover, position, pair, icon, vocab, refresh,
        tabs: () => `<nav class="lib-tabs" aria-label="Library views">
          <button type="button" data-view="books" aria-pressed="${view === "books"}">Books</button>
          <button type="button" data-view="vocabulary" aria-pressed="${view === "vocabulary"}">Vocabulary</button>
        </nav>`,
        sorter: () => `<select class="lib-sort" aria-label="Sort books" data-sort>
          ${option("recent", "Recently read", sort)}${option("title", "Title A–Z", sort)}
          ${option("study", "Study language A–Z", sort)}${option("reference", "Reference language A–Z", sort)}
        </select>`,
        empty: () => `<p class="lib-empty">${term ? "No matching books." : "No books in your library."}</p>`,
      });
      // Preserve outer elements when possible via focus restoration, including text selection.
      const selection = activeSearch && [activeSearch.selectionStart, activeSearch.selectionEnd];
      library.replaceChildren(content.content);
      if (selection) {
        const nextSearch = library.querySelector("[data-search]");
        nextSearch?.focus({ preventScroll: true });
        nextSearch?.setSelectionRange(...selection);
      }
    }

    function identify(element) {
      if (!element) return null;
      for (const key of ["open", "editions", "actions", "view"]) {
        if (element.dataset[key]) return `[data-${key}="${CSS.escape(element.dataset[key])}"]`;
      }
      return null;
    }

    function restoreFocus(element) {
      if (element?.isConnected) {
        element.focus({ preventScroll: true });
        return;
      }
      const selector = identify(element);
      const counterpart = (selector && library.querySelector(selector)) || library.querySelector("[data-search]");
      counterpart?.focus({ preventScroll: true });
    }

    function movePanel() {
      if (!anchor || !overlay.matches(":popover-open")) return;
      const rect = anchor.getBoundingClientRect();
      const edge = 12;
      const below = innerHeight - rect.bottom - edge;
      const above = rect.top - edge;
      overlay.style.maxHeight = Math.max(below, above, 80) + "px";
      const { offsetWidth: width, offsetHeight: height } = overlay;
      overlay.style.left = Math.max(edge, Math.min(rect.right - width, innerWidth - width - edge)) + "px";
      overlay.style.top = (below >= height || below >= above
        ? Math.max(edge, rect.bottom + 4)
        : Math.max(edge, rect.top - height - 4)) + "px";
    }

    function closePanel(focus = false) {
      if (!anchor) return;
      overlay.hidePopover();
      anchor.setAttribute("aria-expanded", "false");
      if (focus) restoreFocus(anchor);
      anchor = null;
    }

    function showPanel(trigger, title, rows) {
      const wasOpen = trigger === anchor;
      closePanel();
      if (wasOpen) return;
      anchor = trigger;
      menuTrigger = trigger;
      trigger.setAttribute("aria-expanded", "true");
      overlay.setAttribute("aria-label", title);
      overlay.innerHTML = `<div class="lib-panel-heading"><span>${esc(title)}</span></div>${rows}`;
      overlay.showPopover();
      movePanel();
      overlay.querySelector("button")?.focus({ preventScroll: true });
    }

    function showDialog(title, content, trigger) {
      dialogTrigger = trigger;
      dialog.innerHTML = `<h2 id="lib-dialog-title">${esc(title)}</h2>${content}`;
      dialog.showModal();
    }

    const dismiss = label => `<button type="button" class="lib-quiet" data-dismiss>${label}</button>`;
    const footer = (label, kind = "primary") => `<div class="lib-dialog-footer">${dismiss("Cancel")}<button class="lib-${kind}" type="submit">${label}</button></div>`;
    const find = id => allBooks.find(book => book.id === id);

    const excerpts = {
      candide: {
        study: "Candide, tout stupéfait, ne démêlait pas encore trop bien comment il était un héros.",
        en: "Candide, quite bewildered, did not yet understand how he was a hero.",
        es: "Cándido, completamente aturdido, todavía no entendía muy bien cómo era un héroe.",
      },
      verne: {
        study: "Il avait quitté sa maison à onze heures et demie, et, après avoir placé cinq cent soixante-quinze fois son pied droit devant son pied gauche, il était arrivé au Reform-Club.",
        en: "He had left his house at half past eleven and, after placing his right foot in front of his left five hundred and seventy-five times, arrived at the Reform Club.",
      },
    };

    function openBook(value, trigger) {
      const [id, editionId] = value.split(":");
      const book = find(id);
      const edition = book?.editions.find(item => item.id === editionId);
      if (!edition) return;
      currentId = id;
      book.selected = editionId;
      allBooks = [book, ...allBooks.filter(item => item !== book)];
      updateOnClose = true;
      const sample = excerpts[book.id];
      const spread = sample?.[edition.id] ? `<section class="lib-sample" aria-label="Sample passage">
        <div><small>Study · ${esc(edition.study)}</small><p>${sample.study}</p></div>
        <div><small>Reference · ${esc(edition.reference)}</small><p>${sample[edition.id]}</p></div>
      </section>` : "";
      showDialog(book.title, `
        <p class="lib-dialog-byline">${esc(book.author)}</p>
        <div class="lib-reader-position"><span>${esc(edition.chapter || "Opening")}</span><strong>${edition.page ? position(edition) : `Page 1 of ${edition.total}`}</strong></div>
        ${spread || pair(edition)}
        <div class="lib-dialog-footer">${dismiss("Back to Library")}</div>`, trigger);
    }

    function showBookAction(action, book, trigger) {
      const title = esc(book.title);
      const study = book.editions[0]?.study || "French";
      const languages = ["English", "French", "German", "Italian", "Portuguese", "Spanish"];
      if (action === "rename") {
        showDialog("Rename book", `<form><label>Title<input name="title" value="${title}" required maxlength="140" autofocus></label>${footer("Save title")}</form>`, trigger);
      } else if (action === "add") {
        const references = languages.filter(language => language !== study && !book.editions.some(item => item.reference === language));
        showDialog("Add translation", `<form><p>${title} · Study in ${esc(study)}</p>
          ${references.length ? `<label>Reference language<select name="reference" autofocus>${references.map(language => option(language, language)).join("")}</select></label>${footer("Add translation")}`
          : `<p>All reference languages are already available.</p><div class="lib-dialog-footer">${dismiss("Close")}</div>`}</form>`, trigger);
      } else {
        showDialog("Remove from Library", `<form><p>${title}</p><label>Remove<select name="scope" autofocus>
          ${option("book", "Book and all translations")}
          ${book.editions.length > 1 ? book.editions.map(item => option(item.id, `${item.reference} reference edition`)).join("") : ""}
          </select></label>${footer("Remove", "danger")}</form>`, trigger);
      }
      const form = dialog.querySelector("form");
      form.addEventListener("submit", event => {
        event.preventDefault();
        const data = new FormData(form);
        if (action === "rename") {
          const name = data.get("title").trim();
          if (!name) {
            form.elements.title.setCustomValidity("Enter a book title.");
            form.elements.title.reportValidity();
            form.elements.title.addEventListener("input", () => form.elements.title.setCustomValidity(""), { once: true });
            return;
          }
          book.title = name;
          announce("Title updated.");
        } else if (action === "add") {
          const reference = data.get("reference");
          if (!reference) return;
          book.editions.push({ id: reference.toLowerCase(), study, reference, page: 0, total: book.editions[0]?.total || 84, chapter: "Opening" });
          announce(`${reference} translation added.`);
        } else {
          const scope = data.get("scope");
          if (scope === "book") {
            allBooks = allBooks.filter(item => item !== book);
            if (currentId === book.id) currentId = allBooks[0]?.id;
          } else {
            book.editions = book.editions.filter(item => item.id !== scope);
          }
          announce("Removed from Library.");
        }
        updateOnClose = true;
        dialog.close();
      });
    }

    library.addEventListener("input", event => {
      if (!event.target.hasAttribute("data-search")) return;
      query = event.target.value;
      refresh();
    });
    library.addEventListener("change", event => {
      if (!event.target.hasAttribute("data-sort")) return;
      sort = event.target.value;
      refresh();
      library.querySelector("select[data-sort]")?.focus({ preventScroll: true });
    });
    library.addEventListener("click", event => {
      const target = event.target.closest("[data-view], [data-open], [data-editions], [data-actions]");
      if (!target) return;
      const data = target.dataset;
      if (data.view) {
        view = data.view;
        refresh();
        restoreFocus(target);
      } else if (data.open) {
        openBook(data.open, target);
      } else if (data.editions) {
        const book = find(data.editions);
        if (!book) return;
        showPanel(target, "Choose a translation", book.editions.map(item => `
          <button type="button" data-open="${book.id}:${item.id}">
            ${pair(item)}<span class="lib-choice-position">${position(item)}</span>
          </button>`).join(""));
      } else if (data.actions) {
        showPanel(target, "Book actions", [
          ["rename", "Rename book"], ["add", "Add translation"], ["remove", "Remove from Library"],
        ].map(([action, label]) => `<button type="button" data-action="${action}" data-work="${data.actions}">${label}</button>`).join(""));
      }
    });

    overlay.addEventListener("click", event => {
      const button = event.target.closest("button");
      if (!button) return;
      closePanel();
      if (button.dataset.open) openBook(button.dataset.open, menuTrigger);
      if (button.dataset.action) showBookAction(button.dataset.action, find(button.dataset.work), menuTrigger);
    });
    overlay.addEventListener("focusout", event => {
      if (event.relatedTarget && !overlay.contains(event.relatedTarget) && event.relatedTarget !== anchor) closePanel();
    });
    document.addEventListener("click", event => {
      if (anchor && !overlay.contains(event.target) && !anchor.contains(event.target)) closePanel();
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && anchor) {
        event.preventDefault();
        closePanel(true);
      }
    });
    dialog.addEventListener("click", event => {
      if (event.target.closest("[data-dismiss]")) dialog.close();
    });
    dialog.addEventListener("close", () => {
      if (updateOnClose) refresh();
      updateOnClose = false;
      restoreFocus(dialogTrigger);
    });
    window.addEventListener("resize", movePanel);
    window.addEventListener("scroll", movePanel, { passive: true });
    refresh();
  }

  return { mount };
})();
